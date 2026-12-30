"""Local embedding runtimes: LM Studio (default) and Ollama.

Requests go through the runtime clients of `app.services.providers`, so text only reaches an
allow-listed host. Model identifiers come from the runtime and dimensions from a real response;
neither is assumed.
"""
import time
from dataclasses import dataclass

import httpx
import numpy as np

from app.core.config import get_settings
from app.services.providers import GenerationGate, LocalProvider, ProviderError
from app.services.providers.lmstudio import LMStudioProvider
from app.services.providers.ollama import OllamaProvider, is_cloud_model

settings = get_settings()

RECENT_SECONDS = 5
_transport: httpx.AsyncBaseTransport | None = None  # Replaced by tests.
# `prompts.query` in config_sentence_transformers.json of Qwen/Qwen3-Embedding-0.6B. The question
# follows without a space. Passages take no instruction.
QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"
)


class EmbeddingError(RuntimeError):
    """The message is safe to show: it never contains text, addresses or credentials."""

    def __init__(self, message: str, reason: str = "other"):
        super().__init__(message)
        self.reason = reason


class EmbeddingUnavailable(EmbeddingError):
    """No usable runtime or model right now. Lexical retrieval still works."""


@dataclass(frozen=True)
class EmbeddingModel:
    provider: str
    name: str
    digest: str | None = None

    @property
    def query_instruction(self) -> str:
        return QWEN3_QUERY_INSTRUCTION if "qwen3-embedding" in self.name.lower() else ""


def _runtime(provider: str) -> LocalProvider:
    """The generation clients already know how to reach, list and classify models. Nothing is generated here."""
    if provider == "ollama":
        return OllamaProvider(settings.OLLAMA_API_BASE, GenerationGate(1, 0), _transport)
    return LMStudioProvider(settings.LMSTUDIO_API_BASE, GenerationGate(1, 0), _transport)


async def installed_models(provider: str) -> list[tuple[EmbeddingModel, bool]]:
    """Every local model, with whether it embeds. The provider leaves out Ollama cloud models."""
    try:
        models = await _runtime(provider).list_models()
    except ProviderError as exc:
        raise EmbeddingUnavailable(exc.detail, exc.reason) from exc
    return sorted(((EmbeddingModel(provider, model.identifier, model.digest), model.kind == "embedding" or "embed" in model.identifier.lower())
                   for model in models), key=lambda item: item[0].name)


_recent: dict[tuple, tuple[float, EmbeddingModel | EmbeddingError]] = {}


async def resolve_recent_model() -> EmbeddingModel:
    """`resolve_model` for questions. One question over several documents asks several times, and must
    not wait for a stopped runtime each time."""
    key = (settings.PRIVATE_EMBEDDING_PROVIDER, settings.PRIVATE_EMBEDDING_MODEL)
    expires, result = _recent.get(key, (0.0, None))
    if time.monotonic() >= expires:
        try:
            result = await resolve_model()
        except EmbeddingError as exc:
            result = exc
        _recent[key] = (time.monotonic() + RECENT_SECONDS, result)
    if isinstance(result, EmbeddingError):
        raise type(result)(str(result))
    return result


async def resolve_model() -> EmbeddingModel:
    """The configured model, or the only installed one. Never a guess between several."""
    provider = settings.PRIVATE_EMBEDDING_PROVIDER
    if provider == "none":
        raise EmbeddingUnavailable("Embeddings are turned off (PRIVATE_EMBEDDING_PROVIDER=none)")
    installed = await installed_models(provider)
    models = [model for model, is_embedding in installed if is_embedding]
    wanted = settings.PRIVATE_EMBEDDING_MODEL
    names = ", ".join(model.name for model in models) or "none"
    if wanted:
        accepted = {wanted, f"{wanted}:latest"} if provider == "ollama" else {wanted}
        match = next((model for model, _ in installed if model.name in accepted), None)
        if match is None:
            raise EmbeddingUnavailable(
                f"PRIVATE_EMBEDDING_MODEL '{wanted}' is not installed. Embedding models found: {names}",
                "missing")
        return match
    if len(models) != 1:
        raise EmbeddingUnavailable(
            "No embedding model is installed" if not models
            else f"Several embedding models are installed; set PRIVATE_EMBEDDING_MODEL to one of: {names}",
            "several" if models else "missing")
    return models[0]


def _unit_vectors(raw: list, count: int, dimensions: int | None) -> np.ndarray:
    try:
        vectors = np.array(raw, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise EmbeddingError("The embedding model returned vectors of different sizes") from exc
    if vectors.ndim != 2 or vectors.shape[0] != count or vectors.shape[1] == 0:
        raise EmbeddingError("The embedding model returned the wrong number of vectors")
    if dimensions is not None and vectors.shape[1] != dimensions:
        raise EmbeddingError(f"The embedding model returned {vectors.shape[1]} dimensions, expected {dimensions}")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(vectors).all() or not np.isfinite(norms).all() or (norms == 0).any():
        raise EmbeddingError("The embedding model returned a zero or non-finite vector")
    return vectors / norms


async def _embed(model: EmbeddingModel, texts: list[str], dimensions: int | None) -> np.ndarray:
    if model.provider == "ollama" and is_cloud_model({"name": model.name}):
        raise EmbeddingUnavailable("Ollama cloud models send text to ollama.com and are refused in private mode")
    parts = []
    size = max(1, settings.LOCAL_EMBEDDING_BATCH_SIZE)
    for start in range(0, len(texts), size):
        batch = texts[start:start + size]
        if model.provider == "ollama":
            # truncate=False: an over-long passage must fail visibly, not be indexed in part.
            path, body = "api/embed", {"model": model.name, "input": batch, "truncate": False,
                                       "keep_alive": settings.LOCAL_LLM_KEEP_ALIVE}
        else:
            path, body = "v1/embeddings", {"model": model.name, "input": batch, "encoding_format": "float"}
        try:
            data = await _runtime(model.provider)._json(
                "POST", path, body=body, timeout=settings.LOCAL_EMBEDDING_TIMEOUT_SECONDS)
        except ProviderError as exc:
            raise EmbeddingUnavailable(exc.detail, exc.reason) from exc
        if data.get("model") and data["model"] != model.name:
            raise EmbeddingError("The runtime answered with a different embedding model than requested")
        raw = data.get("embeddings") or [
            item["embedding"] for item in sorted(data.get("data") or [], key=lambda item: item.get("index", 0))]
        vectors = _unit_vectors(raw, len(batch), dimensions)
        dimensions = vectors.shape[1]
        parts.append(vectors)
    return np.concatenate(parts)


async def embed_passages(model: EmbeddingModel, texts: list[str], dimensions: int | None = None) -> np.ndarray:
    """L2-normalized vectors, one row per text."""
    if not texts:
        return np.empty((0, dimensions or 0), dtype=np.float32)
    return await _embed(model, texts, dimensions)


async def embed_question(model: EmbeddingModel, question: str, instruction: str, dimensions: int) -> np.ndarray:
    """`instruction` comes from the index, so a query always matches how that index is meant to be asked."""
    return (await _embed(model, [instruction + question], dimensions))[0]

