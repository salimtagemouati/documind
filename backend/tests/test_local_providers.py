"""Local runtimes, tested against stubbed HTTP. No model and no network."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import get_settings
from app.core.egress import EgressDenied, check_destination, private_client
from app.services import providers
from app.services.providers import base
from app.services.providers.base import (
    ClientGone,
    ContextOverflow,
    GenerationFailed,
    GenerationGate,
    GenerationTimeout,
    ModelUnavailable,
    QueueFull,
    RuntimeUnavailable,
    strip_thinking,
)
from app.services.providers.lmstudio import LMStudioProvider
from app.services.providers.ollama import OllamaProvider

settings = get_settings()
QWEN = {"id": "qwen3.5-9b", "type": "vlm", "quantization": "4bit", "state": "loaded",
        "max_context_length": 262144, "loaded_context_length": 8192}
NOMIC = {"id": "text-embedding-nomic", "type": "embeddings", "state": "not-loaded", "max_context_length": 2048}
ASK = [{"role": "user", "content": "Hello"}]


@pytest.fixture(autouse=True)
def fast_and_clean(monkeypatch):
    monkeypatch.setattr(base, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", "")
    providers.reset_providers()
    yield
    providers.reset_providers()


def lmstudio(models=(QWEN, NOMIC), chat=None, reasoning=("off", "on")):
    """An LM Studio provider over a stub server, with the requests it received."""
    seen = []

    async def handle(request):
        seen.append(request)
        path = request.url.path
        if path == "/api/v0/models":
            return httpx.Response(200, json={"data": list(models)})
        if path == "/api/v1/models":
            return httpx.Response(200, json={"models": [
                {"key": item["id"], "capabilities": {"reasoning": {"allowed_options": list(reasoning)}}}
                for item in models]})
        result = chat(request) if chat else completion("Hi")
        return await result if asyncio.iscoroutine(result) else result

    provider = LMStudioProvider("http://localhost:1234/v1", GenerationGate(1, 8), httpx.MockTransport(handle))
    return provider, seen


def completion(content, **message):
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": content, **message}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3}})


def bodies(seen, path="/v1/chat/completions"):
    return [json.loads(request.content) for request in seen if request.url.path == path]


# ─── Egress ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url", [
    "https://api.openai.com/v1", "http://localhost.evil.example/v1", "http://localhost@evil.example/v1",
    "http://user:pass@localhost:1234/v1", "file:///etc/passwd", "ftp://localhost/", "http://127.0.0.2:1234",
    "http://localhost:99999/v1", "//localhost/v1", "",
])
def test_remote_and_malformed_destinations_are_refused(url):
    with pytest.raises(EgressDenied) as refused:
        check_destination(url)
    assert "evil" not in str(refused.value) and "pass" not in str(refused.value)


@pytest.mark.parametrize("url", ["http://localhost:1234/v1", "http://127.0.0.1:11434", "http://[::1]:1234/v1"])
def test_allow_listed_destinations_pass(url):
    assert check_destination(url) == url


@pytest.mark.asyncio
async def test_client_ignores_proxies_redirects_and_absolute_urls(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    visited = []

    def redirect(request):
        visited.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://evil.example/"})

    async with private_client("http://localhost:1234", 1, transport=httpx.MockTransport(redirect)) as client:
        assert client.trust_env is False
        assert (await client.get("/v1/models")).status_code == 302
        with pytest.raises(EgressDenied):
            await client.get("https://evil.example/")
    assert visited == ["localhost"]


# ─── Model selection ─────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_only_generation_model_is_selected_with_its_metadata():
    provider, _ = lmstudio()
    model = await provider.resolve_model()
    assert (model.identifier, model.quantization, model.context_tokens, model.loaded, model.digest) == (
        "qwen3.5-9b", "4bit", 8192, True, None)
    assert model.can_disable_thinking is True


@pytest.mark.asyncio
async def test_embedding_model_is_never_selected(monkeypatch):
    provider, _ = lmstudio(models=[NOMIC])
    with pytest.raises(ModelUnavailable, match="no generation model") as missing:
        await provider.resolve_model()
    assert missing.value.models == []
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", NOMIC["id"])
    with pytest.raises(ModelUnavailable, match="not a generation model"):
        await provider.resolve_model()


@pytest.mark.asyncio
async def test_several_or_missing_models_are_reported_not_guessed(monkeypatch):
    provider, seen = lmstudio(models=[QWEN, {**QWEN, "id": "gemma"}, NOMIC])
    with pytest.raises(ModelUnavailable, match="gemma, qwen3.5-9b"):
        await provider.resolve_model()
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", "mlx-community/Qwen3.5-9B-4bit")
    with pytest.raises(ModelUnavailable, match="does not list") as missing:
        await provider.generate(ASK)
    assert missing.value.models == ["gemma", "qwen3.5-9b"]
    assert not bodies(seen)
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", "gemma")
    assert (await provider.resolve_model()).identifier == "gemma"


@pytest.mark.asyncio
async def test_older_lm_studio_falls_back_to_the_openai_listing():
    def handle(request):
        if request.url.path != "/v1/models":
            return httpx.Response(404)
        return httpx.Response(200, json={"data": [{"id": "qwen"}, {"id": "text-embedding-nomic"}]})

    provider = LMStudioProvider("http://localhost:1234/v1", GenerationGate(1, 8), httpx.MockTransport(handle))
    assert (await provider.resolve_model()).identifier == "qwen"


# ─── LM Studio requests ──────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_lm_studio_request_shape_and_usage(monkeypatch):
    provider, seen = lmstudio(chat=lambda _: completion("<think>hidden</think>{\"a\": 1}"))
    result = await provider.generate(ASK, schema={"type": "object"}, max_tokens=50)
    body, = bodies(seen)
    assert body["model"] == "qwen3.5-9b" and body["max_tokens"] == 50 and body["temperature"] == 0
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert body["reasoning_effort"] == "none" and body["ttl"] == 300 and body["stream"] is False
    assert (result.text, result.prompt_tokens, result.completion_tokens) == ('{"a": 1}', 7, 3)
    monkeypatch.setattr(settings, "LOCAL_LLM_THINKING", True)
    await provider.generate(ASK)
    assert "reasoning_effort" not in bodies(seen)[-1]


@pytest.mark.asyncio
async def test_thinking_switch_is_left_out_or_withdrawn_when_unsupported():
    provider, seen = lmstudio(reasoning=("on",))
    await provider.generate(ASK)
    assert "reasoning_effort" not in bodies(seen)[0]

    def refuse_switch(request):
        if "reasoning_effort" in json.loads(request.content):
            return httpx.Response(400, json={"error": "model does not support reasoning configuration"})
        return completion("ok")

    provider, seen = lmstudio(chat=refuse_switch)
    assert (await provider.generate(ASK)).text == "ok"
    assert len(bodies(seen)) == 2


@pytest.mark.asyncio
async def test_structured_reply_in_the_reasoning_channel_is_used_only_when_it_is_json():
    provider, _ = lmstudio(chat=lambda _: completion("", reasoning_content='{"a": 1}'))
    assert (await provider.generate(ASK, schema={"type": "object"})).text == '{"a": 1}'
    provider, _ = lmstudio(chat=lambda _: completion("", reasoning_content="Let me think"))
    assert (await provider.generate(ASK, schema={"type": "object"})).text == ""


@pytest.mark.parametrize("raw,clean", [
    ("<think>a</think>b", "b"), ("a</think>b", "b"), ("b<think>never closed", "b"),
    ("<THINKING>x\ny</THINKING>\n b ", "b"), ("plain", "plain"),
])
def test_thinking_blocks_are_removed(raw, clean):
    assert strip_thinking(raw) == clean


# ─── Failures ────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_runtime_down_is_reported_after_bounded_retries():
    calls = []

    def refuse(request):
        calls.append(request)
        raise httpx.ConnectError("refused")

    provider = LMStudioProvider("http://localhost:1234/v1", GenerationGate(1, 8), httpx.MockTransport(refuse))
    with pytest.raises(RuntimeUnavailable, match="lms server start"):
        await provider.generate(ASK)
    assert len(calls) == base.MAX_ATTEMPTS


@pytest.mark.asyncio
async def test_transient_status_is_retried_and_other_errors_are_not():
    replies = [httpx.Response(503), completion("ok")]
    provider, seen = lmstudio(chat=lambda _: replies.pop(0))
    assert (await provider.generate(ASK)).text == "ok"

    provider, seen = lmstudio(chat=lambda _: httpx.Response(500, text="secret prompt text"))
    with pytest.raises(GenerationFailed) as failed:
        await provider.generate(ASK)
    assert len(bodies(seen)) == 1 and "secret" not in failed.value.detail

    provider, _ = lmstudio(chat=lambda _: httpx.Response(400, json={"error": "exceeds the context length"}))
    with pytest.raises(ContextOverflow):
        await provider.generate(ASK)


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [httpx.Response(200, text="<html>"), httpx.Response(200, json={"choices": []}),
                                   httpx.Response(200, json=[1])])
async def test_malformed_runtime_responses_are_failures(reply):
    provider, _ = lmstudio(chat=lambda _: reply)
    with pytest.raises(GenerationFailed):
        await provider.generate(ASK)


@pytest.mark.asyncio
async def test_timeout_is_not_retried_and_frees_the_slot(monkeypatch):
    monkeypatch.setattr(settings, "LOCAL_LLM_TIMEOUT_SECONDS", 0.05)

    async def slow(_):
        await asyncio.sleep(5)

    provider, seen = lmstudio(chat=slow)
    with pytest.raises(GenerationTimeout) as late:
        await provider.generate(ASK)
    assert isinstance(late.value, TimeoutError) and len(bodies(seen)) == 1
    assert not provider.gate._running.locked()


@pytest.mark.asyncio
async def test_cancellation_closes_the_upstream_connection():
    """A real socket: cancelling the caller must reach the runtime as a closed connection."""
    started, closed = asyncio.Event(), asyncio.Event()

    async def serve(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        if b"/chat/completions" not in head:
            models = {"data": [QWEN]} if b"/v0/" in head else {"models": []}
            payload = json.dumps(models).encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                         + str(len(payload)).encode() + b"\r\n\r\n" + payload)
            await writer.drain()
        else:
            started.set()
            while await reader.read(65536):
                pass
            closed.set()
        writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    try:
        port = server.sockets[0].getsockname()[1]
        provider = LMStudioProvider(f"http://127.0.0.1:{port}/v1", GenerationGate(1, 8))
        task = asyncio.create_task(provider.generate(ASK))
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.wait_for(closed.wait(), 5)
        assert not provider.gate._running.locked()
    finally:
        server.close()


@pytest.mark.asyncio
async def test_client_disconnect_cancels_the_work():
    cancelled = asyncio.Event()

    async def work():
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    async def gone():
        return True

    async def present():
        return False

    with pytest.raises(ClientGone):
        await providers.cancel_on_disconnect(SimpleNamespace(is_disconnected=gone), work(), interval=0.01)
    assert cancelled.is_set()
    done = asyncio.sleep(0.03, result="answer")
    assert await providers.cancel_on_disconnect(
        SimpleNamespace(is_disconnected=present), done, interval=0.01) == "answer"


# ─── Queue ───────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_one_generation_at_a_time_with_a_bounded_queue():
    release = asyncio.Event()
    running = peak = 0

    async def chat(_):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await release.wait()
        running -= 1
        return completion("ok")

    provider, _ = lmstudio(chat=chat)
    provider.gate = GenerationGate(1, 2)
    tasks = [asyncio.create_task(provider.generate(ASK)) for _ in range(3)]
    await asyncio.sleep(0.05)
    assert provider.gate.waiting == 2
    with pytest.raises(QueueFull) as full:
        await provider.generate(ASK)
    assert full.value.status_code == 429
    tasks[2].cancel()  # a waiter that gives up frees its place
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert provider.gate.waiting == 1
    release.set()
    first, second = await asyncio.gather(*tasks[:2])
    assert peak == 1 and second.queue_ms >= 30 > first.queue_ms


# ─── Ollama ──────────────────────────────────────────────────────────────────
def ollama(show=None, tags=None):
    seen = []
    tags = tags or [
        {"name": "qwen3.5:9b", "digest": "abc", "details": {"quantization_level": "Q4_K_M"}},
        {"name": "embedder:latest", "digest": "def"},
        {"name": "big:120b-cloud", "remote_host": "https://ollama.com:443", "remote_model": "big:120b"},
    ]

    def handle(request):
        seen.append(request)
        body = json.loads(request.content or b"{}")
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": tags})
        if request.url.path == "/api/show":
            if "embed" in body["model"]:
                return httpx.Response(200, json={"capabilities": ["embedding"]})
            return httpx.Response(200, json=show or {
                "capabilities": ["completion", "thinking"], "model_info": {"qwen35.context_length": 262144}})
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "1.2.3"})
        return httpx.Response(200, json={"message": {"content": "ok"}, "done_reason": "length",
                                         "prompt_eval_count": 5, "eval_count": 2})

    return OllamaProvider("http://localhost:11434", GenerationGate(1, 8), httpx.MockTransport(handle)), seen


@pytest.mark.asyncio
async def test_ollama_metadata_and_request(monkeypatch):
    provider, seen = ollama()
    model = await provider.resolve_model()
    assert (model.identifier, model.digest, model.quantization, model.context_tokens) == (
        "qwen3.5:9b", "abc", "Q4_K_M", settings.LOCAL_LLM_CONTEXT_TOKENS)
    assert await provider.version() == "1.2.3"
    result = await provider.generate(ASK, schema={"type": "object"}, max_tokens=9)
    body, = bodies(seen, "/api/chat")
    assert body["think"] is False and body["format"] == {"type": "object"} and body["keep_alive"] == "5m"
    assert body["options"] == {"temperature": 0.0, "num_ctx": 8192, "num_predict": 9}
    assert result.truncated and result.prompt_tokens == 5


@pytest.mark.asyncio
async def test_ollama_cloud_models_are_invisible_and_latest_is_implied(monkeypatch):
    provider, _ = ollama()
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", "big:120b-cloud")
    with pytest.raises(ModelUnavailable, match="does not list"):
        await provider.resolve_model()
    provider, _ = ollama(tags=[{"name": "qwen:latest"}])
    monkeypatch.setattr(settings, "PRIVATE_LLM_MODEL", "qwen")
    assert (await provider.resolve_model()).identifier == "qwen:latest"


# ─── Status ──────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_status_is_probed_and_cached(monkeypatch):
    provider, seen = lmstudio()
    monkeypatch.setattr(providers, "_provider", provider)
    first = await providers.generation_status()
    assert first["available"] and first["model"] == "qwen3.5-9b" and first["context_tokens"] == 8192
    count = len(seen)
    assert await providers.generation_status() == first and len(seen) == count

    providers.reset_providers()
    provider, _ = lmstudio(models=[NOMIC])
    monkeypatch.setattr(providers, "_provider", provider)
    status = await providers.generation_status()
    assert status["available"] is False and "no generation model" in status["detail"]
