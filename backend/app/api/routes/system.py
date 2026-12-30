"""Runtime status and the committed evaluation summary."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import get_current_user
from app.schemas.schemas import EmbeddingStatus, GenerationStatus, SystemStatus
from app.services.providers import generation_status

router = APIRouter(tags=["System"])
logger = get_logger(__name__)
settings = get_settings()

# The repository keeps eval/ beside backend/. The container image needs it at /app/eval.
_EVAL_DIRS = [parent / "eval" for parent in Path(__file__).resolve().parents[3:5]]
_EVALUATION_FILES = {"retrieval": "results/v2/dev/summary.json", "answers": "answers/results/latest.json"}
_CLOUD_KEYS = {"gemini": "GOOGLE_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
               "groq": "GROQ_API_KEY"}


def _cloud(model: str) -> dict:
    """Cloud status comes from configuration; asking the provider would cost a request."""
    provider = model.split("/")[0] if "/" in model else settings.LLM_PROVIDER
    key = _CLOUD_KEYS.get(provider)
    configured = key is None or bool(getattr(settings, key))
    return {"provider": provider, "model": model, "available": configured,
            "detail": "Configured, not checked" if configured else "The provider key is not set"}


async def _generation() -> GenerationStatus:
    if settings.mode == "demo" or (settings.is_private and settings.PRIVATE_LLM_PROVIDER == "extractive"):
        return GenerationStatus(provider="extractive", model="local/excerpts", available=True,
                                detail="Answers quote matching passages")
    if settings.is_private:
        return GenerationStatus(**await generation_status())
    return GenerationStatus(**_cloud(settings.GROQ_GPT_OSS_MODEL if settings.ENABLE_GROQ_GPT_OSS
                                     else settings.LLM_MODEL))


async def _embeddings() -> EmbeddingStatus:
    if not settings.is_private:
        if settings.DATABASE_URL.startswith("sqlite"):
            return EmbeddingStatus(provider="none", available=False, detail="Keyword search only")
        return EmbeddingStatus(**_cloud(settings.EMBEDDING_MODEL), dimensions=settings.EMBEDDING_DIM)
    if settings.PRIVATE_EMBEDDING_PROVIDER == "none":
        return EmbeddingStatus(provider="none", available=False, detail="Keyword search only")
    try:
        from app.services import embeddings

        return EmbeddingStatus(**await embeddings.status())
    except Exception as exc:  # one broken part must not hide the rest of the status
        logger.warning("embedding_status_failed", error_type=type(exc).__name__)
        return EmbeddingStatus(provider=settings.PRIVATE_EMBEDDING_PROVIDER, available=False, detail="unavailable")


@router.get("/system/status", response_model=SystemStatus)
async def system_status(_user: dict = Depends(get_current_user)):
    """What is in force now. Never includes addresses, keys or paths."""
    return SystemStatus(
        mode=settings.mode,
        external_processing=settings.external_processing,
        generation=await _generation(),
        embeddings=await _embeddings(),
        database="sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
        storage=_storage(),
    )


def _storage() -> str:
    if settings.STORAGE_BACKEND != "auto":
        return settings.STORAGE_BACKEND
    return "local" if settings.DATABASE_URL.startswith("sqlite") else "supabase"


@router.get("/evaluations/latest")
async def latest_evaluation(_user: dict = Depends(get_current_user)):
    """The committed evaluation files that exist: page retrieval and answer grading, kept apart."""
    report = {}
    for name, relative in _EVALUATION_FILES.items():
        for directory in _EVAL_DIRS:
            try:
                data = json.loads((directory / relative).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            report[name] = {"label_status": "unreviewed", **data}
            break
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No evaluation has been published")
    return report
