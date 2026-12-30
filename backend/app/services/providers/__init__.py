"""Local generation providers for private mode. The configured one is used, or nothing."""
import asyncio
import time
from collections.abc import Awaitable
from typing import Any

from app.core.config import get_settings
from app.core.egress import EgressDenied
from app.services.providers.base import (
    ClientGone,
    ContextOverflow,
    Generation,
    GenerationFailed,
    GenerationGate,
    GenerationTimeout,
    LocalProvider,
    ModelInfo,
    ModelUnavailable,
    ProviderError,
    QueueFull,
    RuntimeUnavailable,
)
from app.services.providers.lmstudio import LMStudioProvider
from app.services.providers.ollama import OllamaProvider

__all__ = [
    "ClientGone", "ContextOverflow", "EgressDenied", "Generation", "GenerationFailed", "GenerationGate",
    "GenerationTimeout", "LocalProvider", "ModelInfo", "ModelUnavailable", "ProviderError", "QueueFull", "RuntimeUnavailable",
    "cancel_on_disconnect", "generation_status", "get_provider", "reset_providers",
]

STATUS_TTL_SECONDS = 5
_provider: LocalProvider | None = None
_status: tuple[float, dict] | None = None


def get_provider() -> LocalProvider:
    """The process-wide provider, so that every request shares one queue."""
    global _provider
    if _provider is None:
        settings = get_settings()
        gate = GenerationGate(settings.LOCAL_LLM_MAX_CONCURRENCY, settings.LOCAL_LLM_MAX_QUEUE)
        if settings.PRIVATE_LLM_PROVIDER == "lmstudio":
            _provider = LMStudioProvider(settings.LMSTUDIO_API_BASE, gate)
        elif settings.PRIVATE_LLM_PROVIDER == "ollama":
            _provider = OllamaProvider(settings.OLLAMA_API_BASE, gate)
        else:
            raise RuntimeError("PRIVATE_LLM_PROVIDER=extractive does not use a model")
    return _provider


def reset_providers() -> None:
    """Forget the provider and cached status, for tests and changed settings."""
    global _provider, _status
    _provider = _status = None


async def generation_status() -> dict:
    """Probe the configured runtime. A result is reused for a few seconds."""
    global _status
    if _status and time.monotonic() - _status[0] < STATUS_TTL_SECONDS:
        return _status[1]
    settings = get_settings()
    status = {"provider": settings.PRIVATE_LLM_PROVIDER, "model": settings.PRIVATE_LLM_MODEL or None,
              "available": False, "reason": None, "detail": None, "digest": None, "quantization": None, "context_tokens": None}
    try:
        model = await get_provider().resolve_model()
        limit = settings.LOCAL_LLM_CONTEXT_TOKENS
        status.update(
            model=model.identifier, available=True, digest=model.digest, quantization=model.quantization,
            context_tokens=min(limit, model.context_tokens or model.max_context_tokens or limit),
            detail="Loaded" if model.loaded else "Installed; loads on the first request" if model.loaded is False
            else "Installed",
        )
    except ProviderError as exc:
        status.update(detail=exc.detail, reason=exc.reason)
    except EgressDenied as exc:
        status.update(detail=str(exc), reason="other")
    _status = (time.monotonic(), status)
    return status


async def cancel_on_disconnect(request: Any, work: Awaitable, interval: float = 0.5) -> Any:
    """Await `work`, cancelling it when the HTTP client goes away. FastAPI does not do this itself."""
    task = asyncio.ensure_future(work)
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=interval)
            if not task.done() and await request.is_disconnected():
                raise ClientGone("The client closed the request.")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task})
