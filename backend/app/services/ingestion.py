"""One outstanding job per document. A lease token fences late workers."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.models import Document, DocumentStatus, IngestionJob

MAX_ATTEMPTS = 3


def available():
    return or_(IngestionJob.lease_until.is_(None), IngestionJob.lease_until <= datetime.now(timezone.utc))


async def pending_jobs(db: AsyncSession):
    return list(await db.scalars(
        select(IngestionJob.document_id).where(available()).order_by(IngestionJob.lease_until).limit(10)
    ))


async def claim(db: AsyncSession, document_id: UUID):
    lease = uuid4()
    duration = timedelta(seconds=get_settings().DOCUMENT_PROCESSING_TIMEOUT_SECONDS + 30)
    attempts = await db.scalar(
        update(IngestionJob)
        .where(IngestionJob.document_id == document_id, available())
        .values(lease_id=lease, lease_until=datetime.now(timezone.utc) + duration, attempts=IngestionJob.attempts + 1)
        .returning(IngestionJob.attempts)
        .execution_options(synchronize_session=False)
    )
    if attempts is None:
        return None
    doc = await db.scalar(
        update(Document)
        .where(Document.id == document_id, Document.status.in_([DocumentStatus.pending, DocumentStatus.processing]))
        .values(status=DocumentStatus.processing)
        .returning(Document)
    )
    if doc is None or attempts > MAX_ATTEMPTS:
        await finish(db, document_id, lease)
        if doc is not None:
            doc.status = DocumentStatus.failed
            doc.error_message = "Processing repeatedly interrupted. Retry to use the stored original."
        await db.commit()
        return None
    await db.commit()
    return doc, lease


async def finish(db: AsyncSession, document_id: UUID, lease: UUID) -> bool:
    """Commit output only if this transaction consumes the same lease it claimed."""
    consumed = await db.scalar(
        delete(IngestionJob)
        .where(IngestionJob.document_id == document_id, IngestionJob.lease_id == lease,
               IngestionJob.lease_until > datetime.now(timezone.utc))
        .returning(IngestionJob.document_id)
    )
    return consumed is not None
