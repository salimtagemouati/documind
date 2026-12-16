"""Crash and replay the real SQLite pipeline using a private, disposable database."""
import asyncio
import os
import secrets
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.routes import documents
from app.models.models import Base, Document, DocumentChunk, DocumentStatus, IngestionJob, User
from app.services import ingestion


@pytest.mark.asyncio
async def test_kill_during_index_then_restart(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path}/worker.db"
    engine = create_async_engine(url)
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    monkeypatch.setattr(documents.settings, "LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(documents.settings, "STORAGE_BACKEND", "local")
    monkeypatch.setattr(documents.settings, "LLM_MODEL", "local/excerpts")
    original = tmp_path / "terms.txt"
    original.write_text("The fictional warranty lasts 24 months. " * 300)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as db:
            user = User(email="worker@example.com", hashed_password="unused")
            db.add(user)
            await db.flush()
            doc = Document(user_id=user.id, filename=original.name, original_filename=original.name,
                           storage_path=original.name, file_size_bytes=original.stat().st_size, file_type="txt")
            db.add(doc)
            await db.flush()
            db.add(IngestionJob(document_id=doc.id))
            await db.commit()

        # Kill after SQL inserts but before commit. No finally blocks can run.
        program = """
import asyncio, os, signal
from app.api.routes import documents
from app.db.database import AsyncSessionLocal
replace = documents.replace_index
async def kill(*args):
    await replace(*args)
    os.kill(os.getpid(), signal.SIGKILL)
documents.replace_index = kill
asyncio.run(documents.recover_jobs(AsyncSessionLocal))
"""
        env = dict(PATH=os.environ["PATH"], HOME=os.environ["HOME"], PYTHONPATH=str(Path(__file__).parents[1]),
                   DATABASE_URL=url, LOCAL_UPLOAD_DIR=str(tmp_path), STORAGE_BACKEND="local",
                   SECRET_KEY=secrets.token_hex(32), ENVIRONMENT="test", LLM_MODEL="local/excerpts",
                   LITELLM_LOCAL_MODEL_COST_MAP="True", SUPABASE_URL="https://unused.invalid",
                   SUPABASE_ANON_KEY="", SUPABASE_SERVICE_KEY="", REDIS_URL="")
        result = await asyncio.to_thread(subprocess.run, [sys.executable, "-c", program], cwd=tmp_path, env=env, timeout=60)
        assert result.returncode == -9
        async with sessions() as db:
            active = await db.get(IngestionJob, doc.id)
            assert active.attempts == 1 and active.lease_id
            assert not await ingestion.pending_jobs(db)
            assert not (await db.scalars(select(DocumentChunk))).all()
            active.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.commit()

        await asyncio.gather(documents.recover_jobs(sessions), documents.recover_jobs(sessions))
        await documents.recover_jobs(sessions)
        async with sessions() as db:
            completed = await db.get(Document, doc.id)
            assert completed.status == DocumentStatus.ready
            assert completed.chunk_count > 1
            indexes = await db.scalars(select(DocumentChunk.chunk_index).order_by(DocumentChunk.chunk_index))
            assert list(indexes) == list(range(completed.chunk_count))
            assert (await db.get(User, user.id)).documents_processed == 1
            assert await db.get(IngestionJob, doc.id) is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_old_worker_cannot_finalize_a_reclaimed_job(db_session):
    user = User(email="lease@example.com", hashed_password="unused")
    db_session.add(user)
    await db_session.flush()
    doc = Document(user_id=user.id, filename="x.txt", original_filename="x.txt",
                   storage_path="x.txt", file_size_bytes=4, file_type="txt")
    db_session.add(doc)
    await db_session.flush()
    db_session.add(IngestionJob(document_id=doc.id))
    await db_session.commit()
    _, stale = await ingestion.claim(db_session, doc.id)
    await db_session.execute(update(IngestionJob).values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    _, current = await ingestion.claim(db_session, doc.id)
    assert not await ingestion.finish(db_session, doc.id, stale)
    assert await ingestion.finish(db_session, doc.id, current)
