"""Local embedding clients and index identity, with a stub transport. PostgreSQL behaviour is covered by
scripts/check_private_retrieval.py."""
import json
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from app.core import egress
from app.services import document_processor
from app.services.embeddings import client, indexes
from app.services.embeddings.client import EmbeddingError, EmbeddingModel, EmbeddingUnavailable
from app.services.providers import base

QWEN = "text-embedding-qwen3-embedding-0.6b"


class Runtime:
    """Answers like LM Studio and Ollama. `replies` replaces the next embedding responses."""

    def __init__(self):
        self.models = {QWEN: "embeddings", "qwen3.5-9b": "llm"}
        self.digest = "sha256:one"
        self.remote = {}  # extra fields of /api/tags entries
        self.shown = {}  # extra fields of /api/show answers
        self.replies = []
        self.requests = []

    def __call__(self, request):
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.url.path, body))
        if request.url.path == "/api/v0/models":
            return httpx.Response(200, json={"data": [{"id": n, "type": t} for n, t in self.models.items()]})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": n, "digest": self.digest, **self.remote.get(n, {})} for n in self.models]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={
                "capabilities": ["embedding" if "embed" in body["model"] else "completion"],
                **self.shown.get(body["model"], {})})
        if self.replies:
            reply = self.replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply
        vectors = [[3.0, 4.0, 0.0] for _ in body["input"]]
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"model": body["model"], "embeddings": vectors})
        data = [{"index": i, "embedding": v} for i, v in enumerate(vectors)]
        return httpx.Response(200, json={"model": body["model"], "data": data[::-1]})

    def embedded(self):
        return [body["input"] for path, body in self.requests if path in ("/v1/embeddings", "/api/embed")]


@pytest.fixture
def runtime(monkeypatch):
    stub = Runtime()
    monkeypatch.setattr(client, "_transport", httpx.MockTransport(stub))
    monkeypatch.setattr(base, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_PROVIDER", "lmstudio")
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_MODEL", "")
    monkeypatch.setattr(client.settings, "LMSTUDIO_API_BASE", "http://localhost:1234/v1")
    monkeypatch.setattr(client.settings, "OLLAMA_API_BASE", "http://localhost:11434")
    client._recent.clear()
    yield stub
    client._recent.clear()


def vectors_reply(*vectors, **extra):
    return httpx.Response(200, json={"data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)], **extra})


@pytest.mark.asyncio
async def test_only_installed_embedding_model_is_used(runtime):
    assert await client.resolve_model() == EmbeddingModel("lmstudio", QWEN)


@pytest.mark.asyncio
async def test_embedding_type_comes_from_the_runtime_not_only_the_name(runtime):
    runtime.models = {"bge-m3": "embeddings", "qwen3.5-9b": "llm"}
    assert (await client.resolve_model()).name == "bge-m3"


@pytest.mark.asyncio
async def test_several_or_no_models_give_a_diagnostic(runtime):
    runtime.models["text-embedding-nomic"] = "embeddings"
    with pytest.raises(EmbeddingUnavailable, match=f"PRIVATE_EMBEDDING_MODEL.*text-embedding-nomic, {QWEN}"):
        await client.resolve_model()
    runtime.models = {"qwen3.5-9b": "llm"}
    with pytest.raises(EmbeddingUnavailable, match="No embedding model"):
        await client.resolve_model()


@pytest.mark.asyncio
async def test_configured_model_must_be_installed(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_MODEL", "missing-model")
    with pytest.raises(EmbeddingUnavailable, match=f"'missing-model' is not installed.*{QWEN}"):
        await client.resolve_model()


@pytest.mark.asyncio
async def test_provider_none_never_calls_a_runtime(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_PROVIDER", "none")
    with pytest.raises(EmbeddingUnavailable, match="turned off"):
        await client.resolve_model()
    assert runtime.requests == []


@pytest.mark.asyncio
async def test_ollama_reports_a_digest_and_accepts_the_untagged_name(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_PROVIDER", "ollama")
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_MODEL", "qwen3-embedding")
    runtime.models = {"qwen3-embedding:latest": "", "llama3:latest": ""}
    model = await client.resolve_model()
    assert model == EmbeddingModel("ollama", "qwen3-embedding:latest", "sha256:one")
    assert (await client.embed_passages(model, ["a", "b"])).shape == (2, 3)
    path, body = runtime.requests[-1]
    assert path == "/api/embed" and body["truncate"] is False


@pytest.mark.asyncio
async def test_ollama_cloud_models_are_hidden_and_refused(runtime, monkeypatch):
    """Ollama forwards them to ollama.com although the request goes to an allow-listed host."""
    monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_PROVIDER", "ollama")
    runtime.models = dict.fromkeys(["big-embed:cloud", "renamed-embed:latest", "late-embed:latest"], "")
    runtime.remote = {"renamed-embed:latest": {"remote_host": "https://ollama.com:443", "remote_model": "big-embed"}}
    runtime.shown = {"late-embed:latest": {"remote_model": "big-embed"}}
    assert await client.installed_models("ollama") == []
    with pytest.raises(EmbeddingUnavailable, match="No embedding model"):
        await client.resolve_model()
    for name in runtime.models:
        monkeypatch.setattr(client.settings, "PRIVATE_EMBEDDING_MODEL", name)
        with pytest.raises(EmbeddingUnavailable, match="not installed. Embedding models found: none"):
            await client.resolve_model()
    with pytest.raises(EmbeddingUnavailable, match="ollama.com"):
        await client.embed_passages(EmbeddingModel("ollama", "big-embed:cloud"), ["private text"])
    assert runtime.embedded() == []


@pytest.mark.asyncio
async def test_vectors_are_normalized_batched_and_kept_in_order(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "LOCAL_EMBEDDING_BATCH_SIZE", 2)
    vectors = await client.embed_passages(EmbeddingModel("lmstudio", QWEN), ["a", "b", "c"])
    assert vectors.shape == (3, 3)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert runtime.embedded() == [["a", "b"], ["c"]]
    # LM Studio may return items out of order; the index field decides.
    runtime.replies = [httpx.Response(200, json={"data": [
        {"index": 1, "embedding": [0, 2]}, {"index": 0, "embedding": [2, 0]}]})]
    assert (await client.embed_passages(EmbeddingModel("lmstudio", QWEN), ["a", "b"])).tolist() == [[1, 0], [0, 1]]


@pytest.mark.asyncio
@pytest.mark.parametrize("reply, message", [
    (vectors_reply([0.0, 0.0, 0.0]), "zero or non-finite"),
    (httpx.Response(200, content=b'{"data": [{"index": 0, "embedding": [NaN, 1.0, 1.0]}]}'), "zero or non-finite"),
    (vectors_reply([1.0, 0.0]), "2 dimensions, expected 3"),
    (vectors_reply([1.0, 0.0, 0.0], [1.0, 0.0, 0.0]), "wrong number"),
    (vectors_reply(), "wrong number"),
    (vectors_reply([1.0, 0.0, 0.0], model="other-model"), "different embedding model"),
])
async def test_invalid_vectors_are_rejected_without_a_retry(runtime, reply, message):
    runtime.replies = [reply]
    with pytest.raises(EmbeddingError, match=message):
        await client.embed_passages(EmbeddingModel("lmstudio", QWEN), ["a"], 3)
    assert len(runtime.embedded()) == 1


@pytest.mark.asyncio
async def test_a_dimension_change_between_batches_is_rejected(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "LOCAL_EMBEDDING_BATCH_SIZE", 1)
    runtime.replies = [vectors_reply([1.0, 0.0]), vectors_reply([1.0, 0.0, 0.0])]
    with pytest.raises(EmbeddingError, match="3 dimensions, expected 2"):
        await client.embed_passages(EmbeddingModel("lmstudio", QWEN), ["a", "b"])


@pytest.mark.asyncio
async def test_only_transient_failures_are_retried(runtime):
    model = EmbeddingModel("lmstudio", QWEN)
    runtime.replies = [httpx.Response(503), httpx.ConnectError("refused")]
    assert (await client.embed_passages(model, ["a"])).shape == (1, 3)
    assert len(runtime.embedded()) == 3
    runtime.requests.clear()
    runtime.replies = [httpx.Response(400, json={"error": "secret passage text"})]
    with pytest.raises(EmbeddingUnavailable) as error:
        await client.embed_passages(model, ["secret passage text"])
    assert len(runtime.embedded()) == 1
    assert "secret" not in str(error.value)
    runtime.requests.clear()
    runtime.replies = [httpx.ReadTimeout("slow")] * 5
    with pytest.raises(EmbeddingUnavailable, match="did not answer"):
        await client.embed_passages(model, ["a"])
    assert len(runtime.embedded()) == 1, "a timeout is not retried"


@pytest.mark.asyncio
async def test_disallowed_host_is_refused(runtime, monkeypatch):
    monkeypatch.setattr(client.settings, "LMSTUDIO_API_BASE", "https://api.openai.com/v1")
    with pytest.raises(egress.EgressDenied):
        await client.embed_passages(EmbeddingModel("lmstudio", QWEN), ["a"])
    assert runtime.requests == []


@pytest.mark.asyncio
async def test_question_carries_the_instruction_and_passages_do_not(runtime):
    model = EmbeddingModel("lmstudio", QWEN)
    await client.embed_passages(model, ["Rent is due monthly."])
    await client.embed_question(model, "When is rent due?", model.query_instruction, 3)
    assert runtime.embedded() == [["Rent is due monthly."], [
        "Instruct: Given a web search query, retrieve relevant passages that answer the query\n"
        "Query:When is rent due?"]]
    assert EmbeddingModel("lmstudio", "text-embedding-nomic-embed-text-v1.5").query_instruction == ""


@pytest.mark.asyncio
async def test_a_stopped_runtime_is_not_asked_again_for_every_document(runtime, monkeypatch):
    attempts = []

    async def fail():
        attempts.append(1)
        raise EmbeddingUnavailable("stopped")
    monkeypatch.setattr(client, "resolve_model", fail)
    for _ in range(3):
        with pytest.raises(EmbeddingUnavailable, match="stopped"):
            await client.resolve_recent_model()
    assert len(attempts) == 1


def test_index_identity_separates_models_builds_and_instructions():
    model = EmbeddingModel("ollama", "qwen3-embedding:0.6b", "sha256:one")
    index = SimpleNamespace(provider="ollama", model=model.name, model_digest="sha256:one", normalization="l2",
                            query_instruction=model.query_instruction, index_version=4)
    assert indexes.mismatch(index, model) is None
    assert "another build" in indexes.mismatch(index, EmbeddingModel("ollama", model.name, "sha256:two"))
    assert "was built with ollama" in indexes.mismatch(index, EmbeddingModel("lmstudio", model.name))
    assert "was built with" in indexes.mismatch(index, EmbeddingModel("ollama", "nomic-embed-text:latest", "x"))
    index.query_instruction = "Instruct: something else\nQuery:"
    assert "query instruction" in indexes.mismatch(index, model)


@pytest.mark.asyncio
async def test_status_outside_private_mode_never_calls_a_runtime(runtime):
    status = await indexes.status()
    assert set(status) == {"provider", "model", "available", "detail", "dimensions", "index_version", "stale_documents"}
    assert status["provider"] == "none" and runtime.requests == []


@pytest.fixture
def offline_tokens(monkeypatch):
    monkeypatch.setattr(document_processor, "_tokenizer", None)


def test_offline_chunks_are_bounded_source_spans_on_their_own_page(offline_tokens):
    pages = ["Première page. " + "Le locataire paie le loyer chaque mois. " * 40, "", "Page three. " + "Late fees. " * 60]
    text = "\f".join(pages)
    chunks = document_processor.chunk_text(text, chunk_size=50, chunk_overlap=10)
    assert {chunk["page_number"] for chunk in chunks} == {1, 3}
    for chunk in chunks:
        assert chunk["content"] == text[chunk["char_start"]:chunk["char_end"]]
        assert chunk["content"] in pages[chunk["page_number"] - 1]
        assert chunk["token_count"] == document_processor.count_tokens(chunk["content"]) <= 50


def test_offline_estimate_is_close_to_the_real_tokenizer(monkeypatch):
    texts = ["The tenant shall pay a monthly rent of $4,200, due on the first business day of each month.",
             "Le loyer mensuel est payable d'avance ; tout retard entraîne une pénalité de 4 %."]
    real = [document_processor.count_tokens(text) for text in texts]
    monkeypatch.setattr(document_processor, "_tokenizer", None)
    for text, expected in zip(texts, real):
        assert 0.9 * expected <= document_processor.count_tokens(text) <= 1.6 * expected
