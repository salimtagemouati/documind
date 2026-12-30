"""Versioned embedding indexes. One row of `embedding_indexes` is one vector space.

Vectors are only ever compared inside one index, and a question is only sent to the active index
when the configured model is the one that built it. Otherwise retrieval is lexical and says so.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import exists, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db import database
from app.models.models import ChunkEmbedding, DocumentChunk, EmbeddingIndex
from app.services.embeddings import client
from app.services.embeddings.client import EmbeddingError, EmbeddingModel, EmbeddingUnavailable

settings = get_settings()
logger = get_logger(__name__)

NORMALIZATION = "l2"
# Ingestion holds this lock shared while it publishes a document; activation holds it exclusively.
# So the set of chunks cannot change between counting an index as complete and switching to it.
_PUBLISH_LOCK = 0x646F63756D01


async def lock_publishing(db: AsyncSession, *, exclusive: bool) -> None:
    name = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    await db.execute(text(f"SELECT {name}(:key)"), {"key": _PUBLISH_LOCK})


async def get_index(db: AsyncSession, status: str) -> EmbeddingIndex | None:
    return await db.scalar(select(EmbeddingIndex).where(EmbeddingIndex.status == status)
                           .order_by(EmbeddingIndex.index_version.desc()).limit(1)
                           .execution_options(populate_existing=True))


def same_vectors(index: EmbeddingIndex, model: EmbeddingModel) -> bool:
    """True when passages embedded by this model belong in the index."""
    return (index.provider == model.provider and index.model == model.name and index.normalization == NORMALIZATION
            and (index.model_digest is None or model.digest is None or index.model_digest == model.digest))


def mismatch(index: EmbeddingIndex, model: EmbeddingModel) -> str | None:
    """Why the configured model must not be used to question this index, or None."""
    if not same_vectors(index, model):
        same_name = index.provider == model.provider and index.model == model.name
        built = "another build of the same model" if same_name else f"{index.provider} {index.model}"
        return f"Index {index.index_version} was built with {built}, not {model.provider} {model.name}"
    if index.query_instruction != model.query_instruction:
        return f"Index {index.index_version} was built for a different query instruction"
    return None


async def new_index(db: AsyncSession, model: EmbeddingModel, dimensions: int, status: str) -> EmbeddingIndex:
    version = (await db.scalar(select(func.max(EmbeddingIndex.index_version))) or 0) + 1
    index = EmbeddingIndex(
        provider=model.provider, model=model.name, model_digest=model.digest, dimensions=dimensions,
        normalization=NORMALIZATION, query_instruction=model.query_instruction, index_version=version, status=status,
        activated_at=datetime.now(timezone.utc) if status == "active" else None,
    )
    db.add(index)
    await db.flush()
    return index


# ─── Ingestion ───────────────────────────────────────────────────────────────
@dataclass
class PreparedVectors:
    """Vectors computed before the publishing transaction, by the model that produced them."""
    configured: EmbeddingModel
    by_model: dict[EmbeddingModel, np.ndarray] = field(default_factory=dict)


async def prepare_vectors(db: AsyncSession, texts: list[str]) -> PreparedVectors | None:
    """Embed for the configured model and, if it differs, for the models of the indexes in service."""
    if settings.PRIVATE_EMBEDDING_PROVIDER == "none" or not texts:
        return None
    model = await client.resolve_model()
    prepared = PreparedVectors(model, {model: await client.embed_passages(model, texts)})
    for status in ("active", "building"):
        index = await get_index(db, status)
        if index is None or any(same_vectors(index, known) for known in prepared.by_model):
            continue
        # A different model built this index. Keep it complete for a rollback if that model is still
        # installed; questions do not use it while the configuration differs.
        try:
            installed = [m for m, _ in await client.installed_models(index.provider) if same_vectors(index, m)]
            if not installed:
                raise EmbeddingUnavailable("The model of this index is not installed")
            prepared.by_model[installed[0]] = await client.embed_passages(installed[0], texts, index.dimensions)
        except EmbeddingError as exc:
            logger.warning("embedding_index_not_extended", index_version=index.index_version, reason=str(exc))
    return prepared


async def store_vectors(db: AsyncSession, chunks: list[DocumentChunk], prepared: PreparedVectors) -> None:
    """Add flushed chunks to the active and building indexes, creating the first index if there is none."""
    first = await get_index(db, "active") is None
    await lock_publishing(db, exclusive=first)
    targets = [index for status in ("active", "building") if (index := await get_index(db, status))]
    if not targets:
        dimensions = prepared.by_model[prepared.configured].shape[1]
        targets = [await new_index(db, prepared.configured, dimensions, "active")]
    for index in targets:
        vectors = next((v for m, v in prepared.by_model.items() if same_vectors(index, m)), None)
        if vectors is None:
            continue
        if vectors.shape != (len(chunks), index.dimensions):
            raise EmbeddingError(f"The embedding model no longer returns {index.dimensions} dimensions")
        db.add_all(ChunkEmbedding(index_id=index.id, chunk_id=chunk.id, embedding=vector.tolist())
                   for chunk, vector in zip(chunks, vectors))
    await db.flush()


# ─── Questions ───────────────────────────────────────────────────────────────
async def question_vector(db: AsyncSession, question: str) -> tuple[EmbeddingIndex, np.ndarray]:
    """The active index and the question in its vector space. Raises EmbeddingError with the reason if unusable."""
    model = await client.resolve_recent_model()
    index = await get_index(db, "active")
    if index is None:
        raise EmbeddingUnavailable("No embedding index exists yet")
    reason = mismatch(index, model)
    if reason:
        raise EmbeddingUnavailable(reason)
    return index, await client.embed_question(model, question, index.query_instruction, index.dimensions)


# ─── Status ──────────────────────────────────────────────────────────────────
def missing_from(index: EmbeddingIndex):
    """Condition: the chunk has no vector in this index."""
    return ~exists().where(ChunkEmbedding.index_id == index.id, ChunkEmbedding.chunk_id == DocumentChunk.id)


def _status_outside_private_mode() -> dict:
    """Reports the configuration only; it never calls a provider."""
    result = {"provider": "none", "model": None, "available": False, "dimensions": None, "index_version": None,
              "detail": "This database is searched by keywords only.", "stale_documents": 0}
    if not settings.DATABASE_URL.startswith("sqlite"):
        provider, _, model = settings.EMBEDDING_MODEL.partition("/")
        result.update(provider=provider, model=model, dimensions=settings.EMBEDDING_DIM, detail=None,
                      available=bool(settings.GOOGLE_API_KEY or settings.OPENAI_API_KEY))
    return result


async def status() -> dict:
    """The `embeddings` part of GET /system/status. `available` means questions can use embeddings now."""
    if not settings.is_private:
        return _status_outside_private_mode()
    result = {"provider": settings.PRIVATE_EMBEDDING_PROVIDER, "model": settings.PRIVATE_EMBEDDING_MODEL or None,
              "available": False, "reason": None, "detail": None, "dimensions": None, "index_version": None, "stale_documents": 0}
    model = index = None
    try:
        model = await client.resolve_model()
        result["model"] = model.name
    except EmbeddingError as exc:
        result.update(detail=str(exc), reason=exc.reason)
    try:
        async with database.system_session() as db:
            index = await get_index(db, "active")
            # With an unreachable runtime the index cannot be checked against the model, only for gaps.
            reason = mismatch(index, model) if index and model else None
            stale = select(func.count(func.distinct(DocumentChunk.document_id)))
            if index and not reason:
                stale = stale.where(missing_from(index))
            result["stale_documents"] = await db.scalar(stale)
    except (SQLAlchemyError, OSError):
        result.update(detail="The embedding index could not be read", reason="other")
        return result
    if index:
        result.update(dimensions=index.dimensions, index_version=index.index_version)
    if model is None:
        return result
    result["available"] = reason is None
    if reason:
        result["reason"] = "stale"
        result["detail"] = f"{reason}. Questions use keyword search only until the documents are reindexed."
    elif result["stale_documents"]:
        result["detail"] = "Some documents are not in the embedding index. Run the reindex command to add them."
    elif index is None:
        result["detail"] = "No index yet. The first processed document creates it."
    return result
