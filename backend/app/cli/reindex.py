"""Build, switch and roll back local embedding indexes.

    python -m app.cli.reindex              bring the index up to date with the configured model
    python -m app.cli.reindex --rebuild    build a new version even if the model has not changed
    python -m app.cli.reindex --status     list indexes and their progress
    python -m app.cli.reindex --rollback   return to the index that was active before
    python -m app.cli.reindex --prune      delete the indexes that are not in service

A new index is built beside the active one, which keeps answering until the new one is complete and
verified. Every batch is committed, so an interrupted run continues where it stopped.
"""
import argparse
import asyncio
import sys
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import Text, cast, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db import database
from app.models.models import ChunkEmbedding, DocumentChunk, EmbeddingIndex
from app.services import audit
from app.services.embeddings import client, indexes
from app.services.embeddings.client import EmbeddingError, EmbeddingModel

settings = get_settings()
_RUN_LOCK = 0x646F63756D02
SAMPLE = 20
# Batching changes the last digits of a vector, so a passage is compared with a tolerance.
SELF_SIMILARITY = 0.99
TIE = 1e-3


class ReindexError(RuntimeError):
    """The message is shown to the operator."""


def say(message: str) -> None:
    print(message, flush=True)


async def _counts(db, index: EmbeddingIndex) -> tuple[int, int]:
    """(chunks embedded, chunks in total)."""
    done = await db.scalar(select(func.count()).where(ChunkEmbedding.index_id == index.id))
    return done, await db.scalar(select(func.count()).select_from(DocumentChunk))


async def _measure(model: EmbeddingModel) -> int:
    return (await client.embed_passages(model, ["Dimension check"])).shape[1]


async def _choose_target(db, model: EmbeddingModel, dimensions: int, rebuild: bool) -> EmbeddingIndex:
    """The active index if it only has gaps, an unfinished index of the same kind, or a new one."""
    def fits(index):
        return index is not None and indexes.mismatch(index, model) is None and index.dimensions == dimensions

    # Exclusive: an upload must not create the first index at the same moment.
    await indexes.lock_publishing(db, exclusive=True)
    unfinished = None
    for status in ("ready", "building"):
        index = await indexes.get_index(db, status)
        if fits(index):
            unfinished = unfinished or index
    active = await indexes.get_index(db, "active")
    if unfinished is None and fits(active) and not rebuild:
        await db.commit()
        return active
    # Uploads fill one building index, so any other unfinished one is given up.
    abandoned = update(EmbeddingIndex).where(EmbeddingIndex.status.in_(["building", "ready"]))
    if unfinished is not None:
        abandoned = abandoned.where(EmbeddingIndex.id != unfinished.id)
    await db.execute(abandoned.values(status="failed"))
    if unfinished is None:
        unfinished = await indexes.new_index(db, model, dimensions, "building")
        say(f"Building index {unfinished.index_version}: {model.provider} {model.name}, {dimensions} dimensions")
    else:
        unfinished.status = "building"
        say(f"Continuing index {unfinished.index_version}")
    await db.commit()
    return unfinished


async def _fill(db, index: EmbeddingIndex, model: EmbeddingModel) -> None:
    """Embed every chunk the index lacks, one committed batch at a time."""
    size = max(1, settings.LOCAL_EMBEDDING_BATCH_SIZE)
    started, last = time.monotonic(), 0.0
    while True:
        batch = (await db.execute(
            select(DocumentChunk.id, DocumentChunk.content).where(indexes.missing_from(index))
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index).limit(size)
        )).all()
        await db.commit()  # No transaction stays open while the model works.
        if not batch:
            break
        vectors = await client.embed_passages(model, [row.content for row in batch], index.dimensions)
        # A document can be deleted or replaced meanwhile; hold the remaining rows until the commit.
        alive = set(await db.scalars(select(DocumentChunk.id).where(DocumentChunk.id.in_([row.id for row in batch]))
                                     .with_for_update(read=True, key_share=True)))
        values = [{"index_id": index.id, "chunk_id": row.id, "embedding": vector.tolist()}
                  for row, vector in zip(batch, vectors) if row.id in alive]
        if values:
            await db.execute(insert(ChunkEmbedding).on_conflict_do_nothing(), values)
        await db.commit()
        if time.monotonic() - last >= 2:
            last = time.monotonic()
            done, total = await _counts(db, index)
            await db.commit()
            say(f"  {done}/{total} passages, {last - started:.0f} s")


async def _verify(db, index: EmbeddingIndex, model: EmbeddingModel) -> None:
    """Check stored sizes, then that sampled passages find themselves."""
    wrong = await db.scalar(select(func.count()).where(
        ChunkEmbedding.index_id == index.id, func.vector_dims(ChunkEmbedding.embedding) != index.dimensions))
    if wrong:
        raise ReindexError(f"{wrong} vectors do not have {index.dimensions} dimensions")
    sample = (await db.execute(
        select(DocumentChunk.id, DocumentChunk.content).join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id)
        .where(ChunkEmbedding.index_id == index.id).order_by(func.md5(cast(DocumentChunk.id, Text))).limit(SAMPLE)
    )).all()
    await db.commit()
    if not sample:
        return
    vectors = await client.embed_passages(model, [row.content for row in sample], index.dimensions)
    for row, vector in zip(sample, vectors):
        similarity = 1 - ChunkEmbedding.embedding.cosine_distance(vector.tolist())
        own, best = (await db.execute(
            select(func.max(similarity).filter(ChunkEmbedding.chunk_id == row.id), func.max(similarity))
            .where(ChunkEmbedding.index_id == index.id))).one()
        # A passage deleted meanwhile has no vector any more. Copies of a passage may tie with it.
        if own is not None and (own < SELF_SIMILARITY or best - own > TIE):
            raise ReindexError(f"A sampled passage does not find itself (similarity {own:.3f}, best {best:.3f})")
    await db.commit()
    say(f"Verified {len(sample)} sampled passages")


async def _activate(db, index: EmbeddingIndex, *, allow_gaps: bool = False) -> int | None:
    """Switch atomically. Returns None if uploads left gaps, so that the caller can fill them first."""
    await indexes.lock_publishing(db, exclusive=True)
    missing = await db.scalar(select(func.count()).select_from(DocumentChunk).where(indexes.missing_from(index)))
    if missing and not allow_gaps:
        await db.commit()
        return None
    await db.execute(update(EmbeddingIndex).where(EmbeddingIndex.status == "active", EmbeddingIndex.id != index.id)
                     .values(status="retired"))
    await db.execute(update(EmbeddingIndex).where(EmbeddingIndex.id == index.id)
                     .values(status="active", activated_at=datetime.now(timezone.utc)))
    done, _ = await _counts(db, index)
    await audit.record(db, "index.rebuild", actor=None, resource_type="embedding_index", resource_id=index.id,
                       provider=index.provider, model=index.model, index_version=index.index_version,
                       dimensions=index.dimensions, chunk_count=done)
    await db.commit()
    return missing


async def rebuild(db, *, force: bool = False) -> EmbeddingIndex:
    model = await client.resolve_model()
    dimensions = await _measure(model)
    index = await _choose_target(db, model, dimensions, force)
    was_active = index.status == "active"
    before, total = await _counts(db, index)
    if was_active and before == total:
        say(f"Index {index.index_version} is active and complete ({total} passages)")
        return index
    try:
        while True:
            await _fill(db, index, model)
            await _verify(db, index, model)
            if was_active:
                break
            await db.execute(update(EmbeddingIndex).where(EmbeddingIndex.id == index.id).values(status="ready"))
            if await _activate(db, index) is not None:
                break
    except ReindexError:
        await db.rollback()
        await db.refresh(index)  # A rollback expires loaded rows.
        if not was_active:
            await db.execute(update(EmbeddingIndex).where(EmbeddingIndex.id == index.id).values(status="failed"))
            await db.commit()
        raise
    await db.refresh(index)
    done, total = await _counts(db, index)
    say(f"Index {index.index_version} is active: {done}/{total} passages, {index.dimensions} dimensions")
    return index


async def rollback(db) -> EmbeddingIndex:
    index = await db.scalar(select(EmbeddingIndex).where(EmbeddingIndex.status == "retired")
                            .order_by(EmbeddingIndex.activated_at.desc()).limit(1))
    if index is None:
        raise ReindexError("There is no earlier index to return to")
    # Uploads made since the switch may be missing. Add them if that model is still installed.
    try:
        installed = [m for m, _ in await client.installed_models(index.provider) if indexes.same_vectors(index, m)]
        if installed:
            await _fill(db, index, installed[0])
    except EmbeddingError as exc:
        await db.rollback()
        await db.refresh(index)
        say(f"Could not add recent documents: {exc}")
    missing = await _activate(db, index, allow_gaps=True)
    await db.refresh(index)
    say(f"Index {index.index_version} is active again ({index.provider} {index.model})")
    if missing:
        say(f"{missing} passages are not in it and are found by keyword search only")
    try:
        reason = indexes.mismatch(index, await client.resolve_model())
    except EmbeddingError as exc:
        reason = str(exc)
    if reason:
        say(f"{reason}. Set PRIVATE_EMBEDDING_PROVIDER={index.provider} and PRIVATE_EMBEDDING_MODEL={index.model}; "
            "until then questions use keyword search only")
    return index


async def prune(db) -> int:
    versions = list(await db.scalars(
        delete(EmbeddingIndex).where(EmbeddingIndex.status.in_(["retired", "failed"]))
        .returning(EmbeddingIndex.index_version)))
    await db.commit()
    say(f"Deleted {len(versions)} indexes: {', '.join(map(str, sorted(versions)))}" if versions else "Nothing to delete")
    return len(versions)


async def show_status(db) -> None:
    rows = list(await db.scalars(select(EmbeddingIndex).order_by(EmbeddingIndex.index_version)))
    for index in rows:
        done, total = await _counts(db, index)
        say(f"{index.index_version:>4}  {index.status:<8}  {done}/{total} passages  {index.dimensions} dimensions  "
            f"{index.provider} {index.model}")
    if not rows:
        say("No index yet")


async def run(args) -> None:
    async with database.system_session() as db:
        if args.status:
            await show_status(db)
            return
        # Held by a second connection for the whole run and released even if the process is killed.
        async with database.system_session() as guard:
            if not await guard.scalar(select(func.pg_try_advisory_xact_lock(literal(_RUN_LOCK)))):
                raise ReindexError("Another reindex command is running")
            if args.rollback:
                await rollback(db)
            elif args.prune:
                await prune(db)
            else:
                await rebuild(db, force=args.rebuild)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--rebuild", action="store_true", help="build a new version even if the model is unchanged")
    action.add_argument("--status", action="store_true", help="list indexes and their progress")
    action.add_argument("--rollback", action="store_true", help="return to the previously active index")
    action.add_argument("--prune", action="store_true", help="delete retired and failed indexes")
    args = parser.parse_args(argv)
    if not settings.is_private:
        print("Reindexing applies to private mode only", file=sys.stderr)
        return 2
    try:
        asyncio.run(run(args))
    except (EmbeddingError, ReindexError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except HTTPException as exc:  # The audit event could not be written, so nothing was switched.
        print(f"Error: {exc.detail}", file=sys.stderr)
        return 1
    except (SQLAlchemyError, OSError) as exc:
        print(f"Error: the database could not be used ({type(exc).__name__})", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. Run the command again to continue.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
