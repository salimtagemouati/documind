"""LM Studio: OpenAI-compatible generation plus its native model listing."""
import re
from urllib.parse import urlsplit, urlunsplit

from app.core.config import get_settings
from app.services.providers.base import (
    GENERATION_ATTEMPTS,
    PROBE_TIMEOUT_SECONDS,
    GenerationFailed,
    LocalProvider,
    ModelInfo,
    ProviderError,
    RuntimeUnavailable,
    is_json_object,
    strip_thinking,
)

_KINDS = {"llm": "generation", "vlm": "generation", "embeddings": "embedding"}


def _seconds(duration: str) -> int | None:
    """Read an Ollama-style duration such as 5m. LM Studio's ttl takes whole seconds."""
    match = re.fullmatch(r"(\d+)([smh]?)", duration.strip())
    return int(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600}[match[2]] if match else None


class LMStudioProvider(LocalProvider):
    name = "lmstudio"
    label = "LM Studio"
    start_hint = "Start its server from the Developer tab or with `lms server start`."

    def __init__(self, base_url, gate, transport=None):
        parts = urlsplit(base_url)
        # LMSTUDIO_API_BASE ends in /v1, while the native API lives beside it under /api.
        prefix = parts.path.rstrip("/").removesuffix("/v1")
        super().__init__(urlunsplit((parts.scheme, parts.netloc, prefix + "/", "", "")), gate, transport)

    async def list_models(self) -> list[ModelInfo]:
        response = await self._request("GET", "api/v0/models", timeout=PROBE_TIMEOUT_SECONDS)
        if response.status_code == 404:
            return await self._list_openai_models()
        self._check(response)
        return [
            ModelInfo(
                identifier=item["id"],
                kind=_KINDS.get(item.get("type"), "other"),
                quantization=item.get("quantization"),
                context_tokens=item.get("loaded_context_length"),
                max_context_tokens=item.get("max_context_length"),
                loaded=item.get("state") == "loaded",
            )
            for item in self._decode(response).get("data", []) if item.get("id")
        ]

    async def _list_openai_models(self) -> list[ModelInfo]:
        """Older servers give identifiers only, so the name is the sole sign of an embedding model."""
        data = await self._json("GET", "v1/models")
        return [ModelInfo(identifier=item["id"], kind="embedding" if "embed" in item["id"].lower() else "generation")
                for item in data.get("data", []) if item.get("id")]

    async def describe(self, model: ModelInfo) -> ModelInfo:
        """The v1 listing says whether thinking can be switched off. Missing data is not an error."""
        try:
            data = await self._json("GET", "api/v1/models")
        except RuntimeUnavailable:
            raise
        except ProviderError:
            return model
        for item in data.get("models", []):
            names = {item.get("key"), item.get("selected_variant"),
                     *(instance.get("id") for instance in item.get("loaded_instances") or [])}
            if model.identifier in names:
                options = ((item.get("capabilities") or {}).get("reasoning") or {}).get("allowed_options")
                if options is None:
                    return model
                return ModelInfo(**{**model.__dict__, "thinking": any(option != "off" for option in options),
                                    "can_disable_thinking": "off" in options})
        return model

    async def _generate(self, model, messages, schema, max_tokens, timeout):
        settings = get_settings()
        body = {
            "model": model.identifier,
            "messages": messages,
            "temperature": settings.LOCAL_LLM_TEMPERATURE,
            "max_tokens": max_tokens,
            "stream": False,
        }
        ttl = _seconds(settings.LOCAL_LLM_KEEP_ALIVE)
        if ttl:
            body["ttl"] = ttl  # applies only when LM Studio loads the model for this request
        if schema:
            body["response_format"] = {
                "type": "json_schema", "json_schema": {"name": "response", "strict": True, "schema": schema},
            }
        if not settings.LOCAL_LLM_THINKING and model.can_disable_thinking is not False:
            # Undocumented for this endpoint. chat_template_kwargs and "off" are reported to be ignored.
            body["reasoning_effort"] = "none"
        send = {"timeout": timeout, "body": body, "attempts": GENERATION_ATTEMPTS}
        response = await self._request("POST", "v1/chat/completions", **send)
        if response.status_code == 400 and "reasoning" in response.text.lower() and "reasoning_effort" in body:
            del body["reasoning_effort"]
            response = await self._request("POST", "v1/chat/completions", **send)
        self._check(response)
        data = self._decode(response)
        try:
            choice = data["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise GenerationFailed("LM Studio returned no completion.") from exc
        text = message.get("content") or ""
        reasoning = message.get("reasoning_content") or ""
        # With some Qwen 3.5 builds the schema constrains the reasoning channel and content stays empty.
        if schema and not strip_thinking(text) and is_json_object(reasoning):
            text = reasoning
        usage = data.get("usage") or {}
        return (text, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0,
                choice.get("finish_reason") == "length")
