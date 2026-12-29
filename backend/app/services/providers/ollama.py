"""Ollama through its native API."""
from dataclasses import replace

from app.core.config import get_settings
from app.services.providers.base import GENERATION_ATTEMPTS, GenerationFailed, LocalProvider, ModelInfo


def is_cloud_model(item: dict) -> bool:
    """Ollama forwards these to ollama.com although the request goes to localhost."""
    name = str(item.get("name") or item.get("model") or "")
    return bool(item.get("remote_host") or item.get("remote_model")) or name.endswith(("-cloud", ":cloud"))


class OllamaProvider(LocalProvider):
    name = "ollama"
    label = "Ollama"
    start_hint = "Start it with `ollama serve`."

    @staticmethod
    def _same_model(identifier: str, configured: str) -> bool:
        return identifier == configured or identifier == f"{configured}:latest"

    async def version(self) -> str | None:
        return (await self._json("GET", "api/version")).get("version")

    async def list_models(self) -> list[ModelInfo]:
        data = await self._json("GET", "api/tags")
        models = []
        for item in data.get("models") or []:
            identifier = item.get("name") or item.get("model")
            if not identifier or is_cloud_model(item):
                continue
            models.append(await self._show(ModelInfo(
                identifier=identifier, kind="other", digest=item.get("digest"),
                quantization=(item.get("details") or {}).get("quantization_level"),
            )))
        return [model for model in models if model]

    async def _show(self, model: ModelInfo) -> ModelInfo | None:
        data = await self._json("POST", "api/show", body={"model": model.identifier})
        if is_cloud_model(data):
            return None
        capabilities = data.get("capabilities")
        if capabilities is None:  # older servers
            kind = "embedding" if "embed" in model.identifier.lower() else "generation"
        elif "embedding" in capabilities:
            kind = "embedding"
        else:
            kind = "generation" if "completion" in capabilities else "other"
        info = data.get("model_info") or {}
        maximum = next((value for key, value in info.items() if key.endswith(".context_length")), None)
        values = (data.get("thinking") or {}).get("values")
        thinking = None if capabilities is None else "thinking" in capabilities
        return replace(
            model, kind=kind, max_context_tokens=maximum, thinking=thinking,
            can_disable_thinking=False in values if values is not None else thinking,
            # Ollama loads the model with the num_ctx each request asks for.
            context_tokens=min(maximum, get_settings().LOCAL_LLM_CONTEXT_TOKENS) if maximum else None,
        )

    async def _generate(self, model, messages, schema, max_tokens, timeout):
        settings = get_settings()
        body = {
            "model": model.identifier,
            "messages": messages,
            "stream": False,
            "keep_alive": settings.LOCAL_LLM_KEEP_ALIVE,
            "options": {
                "temperature": settings.LOCAL_LLM_TEMPERATURE,
                "num_ctx": model.context_tokens or settings.LOCAL_LLM_CONTEXT_TOKENS,
                "num_predict": max_tokens,
            },
        }
        if schema:
            body["format"] = schema
        if model.thinking:
            body["think"] = settings.LOCAL_LLM_THINKING
        data = await self._json("POST", "api/chat", timeout=timeout, body=body, attempts=GENERATION_ATTEMPTS)
        message = data.get("message")
        if not isinstance(message, dict):
            raise GenerationFailed("Ollama returned no message.")
        return (message.get("content") or "", data.get("prompt_eval_count") or 0, data.get("eval_count") or 0,
                data.get("done_reason") == "length")
