"""Shared behaviour of the local generation runtimes: errors, queueing, retries and timeouts."""
import asyncio
import json
import re
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.core.egress import private_client
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_ATTEMPTS = 3
GENERATION_ATTEMPTS = 2  # a runtime that ran out of memory should not be asked again and again
RETRY_DELAY_SECONDS = 0.25
PROBE_TIMEOUT_SECONDS = 5
_TRANSIENT_STATUS = {502, 503}


# ─── Errors ──────────────────────────────────────────────────────────────────
class ProviderError(RuntimeError):
    """Base of every local inference failure. `detail` is safe to show and to log."""

    code = "provider_error"
    status_code = 503
    reason = "other"  # what the interface keys its advice on: runtime, missing, several, stale or other

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class RuntimeUnavailable(ProviderError):
    code = "runtime_unavailable"
    reason = "runtime"


class ModelUnavailable(ProviderError):
    """No usable model, or several and none configured. `models` lists what the runtime reports."""

    code = "model_unavailable"

    def __init__(self, detail: str, models: list[str] | None = None):
        super().__init__(detail)
        self.models = models or []

    @property
    def reason(self) -> str:
        return "several" if len(self.models) > 1 and not get_settings().PRIVATE_LLM_MODEL else "missing"


class ContextOverflow(ProviderError):
    code = "context_overflow"


class GenerationFailed(ProviderError):
    code = "generation_failed"


class QueueFull(ProviderError):
    code = "queue_full"
    status_code = 429


class GenerationTimeout(ProviderError, TimeoutError):
    code = "generation_timeout"
    status_code = 504
    reason = "runtime"


class ClientGone(ProviderError):
    code = "client_gone"
    status_code = 499


# ─── Values ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class ModelInfo:
    identifier: str
    kind: str  # generation | embedding | other
    digest: str | None = None
    quantization: str | None = None
    context_tokens: int | None = None  # what a request can use now; None when unknown
    max_context_tokens: int | None = None
    loaded: bool | None = None
    thinking: bool | None = None  # whether it can think; None when the runtime does not say
    can_disable_thinking: bool | None = None


@dataclass(frozen=True)
class Generation:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    truncated: bool
    queue_ms: int
    latency_ms: int


# ─── Queue ───────────────────────────────────────────────────────────────────
class GenerationGate:
    """Bounds running and waiting generations for the whole process."""

    def __init__(self, concurrency: int, max_queue: int):
        self.max_queue = max_queue
        self.waiting = 0
        self._running = asyncio.Semaphore(concurrency)

    @asynccontextmanager
    async def slot(self):
        """Yield the milliseconds spent waiting. A cancelled waiter gives its place back."""
        started = time.monotonic()
        if self._running.locked():
            if self.waiting >= self.max_queue:
                raise QueueFull("The local model is busy and its queue is full. Try again in a moment.")
            self.waiting += 1
            try:
                await self._running.acquire()
            finally:
                self.waiting -= 1
        else:
            await self._running.acquire()
        try:
            yield int((time.monotonic() - started) * 1000)
        finally:
            self._running.release()


# ─── Text helpers ────────────────────────────────────────────────────────────
def strip_thinking(text: str) -> str:
    """Remove <think> blocks, including one whose opening tag was part of the prompt template."""
    text = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"^.*</think(?:ing)?>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<think(?:ing)?>.*$", "", text, flags=re.DOTALL | re.IGNORECASE)
    return text.strip()


def is_json_object(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except ValueError:
        return False


# ─── Provider ────────────────────────────────────────────────────────────────
class LocalProvider:
    """One local runtime. Subclasses translate requests; nothing here selects another provider."""

    name = ""
    label = ""
    start_hint = ""

    def __init__(self, base_url: str, gate: GenerationGate, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url
        self.gate = gate
        self._transport = transport

    # Implemented by each runtime
    async def list_models(self) -> list[ModelInfo]:
        raise NotImplementedError

    async def describe(self, model: ModelInfo) -> ModelInfo:
        """Add details that need a request per model."""
        return model

    async def _generate(self, model: ModelInfo, messages: list[dict], schema: dict | None,
                        max_tokens: int, timeout: float) -> tuple[str, int, int, bool]:
        raise NotImplementedError

    # Shared
    async def version(self) -> str | None:
        return None

    async def _request(self, method: str, path: str, *, timeout: float, body: dict | None = None,
                       attempts: int = MAX_ATTEMPTS) -> httpx.Response:
        """Send one request. Only failures that produced no answer are retried, never a timeout."""
        limits = httpx.Timeout(timeout, connect=min(timeout, PROBE_TIMEOUT_SECONDS))
        for attempt in range(1, attempts + 1):
            try:
                # The client closes with this block, so a cancelled task also closes the upstream
                # connection, which is how both runtimes learn to stop generating.
                async with asyncio.timeout(timeout):
                    async with private_client(self.base_url, limits, transport=self._transport) as client:
                        response = await client.request(method, path, json=body)
            except (TimeoutError, httpx.ReadTimeout, httpx.WriteTimeout) as exc:
                raise GenerationTimeout(f"{self.label} did not answer within {timeout:g} seconds.") from exc
            except httpx.TransportError as exc:  # includes a connection that could not be opened in time
                logger.warning("local_runtime_unreachable", provider=self.name, attempt=attempt,
                               error_type=type(exc).__name__)
                if attempt == attempts:
                    raise RuntimeUnavailable(f"{self.label} is not reachable. {self.start_hint}") from exc
            else:
                if response.status_code not in _TRANSIENT_STATUS or attempt == attempts:
                    return response
                logger.warning("local_runtime_retry", provider=self.name, attempt=attempt,
                               status=response.status_code)
            await asyncio.sleep(RETRY_DELAY_SECONDS * 2 ** (attempt - 1))
        raise AssertionError("unreachable")

    async def _json(self, method: str, path: str, *, timeout: float = PROBE_TIMEOUT_SECONDS,
                    body: dict | None = None, attempts: int = MAX_ATTEMPTS) -> dict:
        response = await self._request(method, path, timeout=timeout, body=body, attempts=attempts)
        self._check(response)
        return self._decode(response)

    def _decode(self, response: httpx.Response) -> dict:
        try:
            data = response.json()
        except ValueError as exc:
            raise GenerationFailed(f"{self.label} returned a response that is not JSON.") from exc
        if not isinstance(data, dict):
            raise GenerationFailed(f"{self.label} returned an unexpected response.")
        return data

    def _check(self, response: httpx.Response) -> None:
        """Runtime error bodies can repeat the prompt, so they are classified but never passed on."""
        if response.is_success:
            return
        body = response.text.lower()
        logger.warning("local_runtime_error", provider=self.name, status=response.status_code)
        if response.status_code in _TRANSIENT_STATUS:
            raise RuntimeUnavailable(f"{self.label} answered with status {response.status_code}.")
        if "context" in body and any(word in body for word in ("length", "exceed", "overflow", "window")):
            raise ContextOverflow(
                f"The request does not fit in the context {self.label} loaded the model with. "
                "Load the model with a larger context or lower LOCAL_LLM_CONTEXT_TOKENS."
            )
        raise GenerationFailed(f"{self.label} refused the request with status {response.status_code}.")

    async def resolve_model(self) -> ModelInfo:
        """The configured model, or the only installed generation model. Never a guess."""
        configured = get_settings().PRIVATE_LLM_MODEL
        models = await self.list_models()
        generation = [model for model in models if model.kind == "generation"]
        names = sorted(model.identifier for model in generation)
        listed = ", ".join(names) or "none"
        if configured:
            match = next((model for model in models if self._same_model(model.identifier, configured)), None)
            if match is None:
                raise ModelUnavailable(
                    f"{self.label} does not list the configured model {configured}. "
                    f"Generation models it lists: {listed}.", names)
            if match.kind != "generation":
                raise ModelUnavailable(
                    f"{configured} is not a generation model. Generation models listed: {listed}.", names)
            return await self.describe(match)
        if not generation:
            raise ModelUnavailable(f"{self.label} lists no generation model. Install one, then retry.", names)
        if len(generation) > 1:
            raise ModelUnavailable(
                f"{self.label} lists several generation models. Set PRIVATE_LLM_MODEL to one of: {listed}.", names)
        return await self.describe(generation[0])

    @staticmethod
    def _same_model(identifier: str, configured: str) -> bool:
        return identifier == configured

    async def generate(self, messages: list[dict], *, schema: dict | None = None, max_tokens: int | None = None,
                       model: ModelInfo | None = None) -> Generation:
        """Run one generation. Cancelling the caller leaves the queue or closes the upstream request."""
        settings = get_settings()
        async with self.gate.slot() as queue_ms:
            started = time.monotonic()
            model = model or await self.resolve_model()
            text, prompt_tokens, completion_tokens, truncated = await self._generate(
                model, messages, schema, max_tokens or settings.LOCAL_LLM_MAX_OUTPUT_TOKENS,
                settings.LOCAL_LLM_TIMEOUT_SECONDS,
            )
            latency_ms = int((time.monotonic() - started) * 1000)
        logger.info("local_generation", provider=self.name, model=model.identifier, queue_ms=queue_ms,
                    latency_ms=latency_ms, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                    truncated=truncated)
        return Generation(text=strip_thinking(text), model=model.identifier, prompt_tokens=prompt_tokens,
                          completion_tokens=completion_tokens, truncated=truncated, queue_ms=queue_ms,
                          latency_ms=latency_ms)
