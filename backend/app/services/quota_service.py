"""Per-account limits: retained documents and daily questions. A limit of 0 means unlimited."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import and_, case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.models import Document, User

settings = get_settings()


class QueryLimitReached(Exception):
    """The daily question allowance is exhausted."""


async def _document_count(user_id: UUID, db: AsyncSession) -> int:
    return await db.scalar(select(func.count(Document.id)).where(Document.user_id == user_id)) or 0


async def get_usage(user: User, db: AsyncSession) -> dict:
    """Current use against each limit. Yesterday's questions do not count today."""
    today = datetime.now(timezone.utc).date()
    asked = user.daily_queries_date and user.daily_queries_date.date() == today
    return {
        "documents_stored": await _document_count(user.id, db),
        "document_limit": settings.MAX_DOCUMENTS_PER_USER,
        "queries_today": (user.daily_queries_count or 0) if asked else 0,
        "daily_query_limit": settings.MAX_QUERIES_PER_DAY,
    }


async def check_document_limit(user_id: str, db: AsyncSession) -> None:
    """Raise ValueError when the account has no free document slot.

    Slots are used by the documents a person uploaded, not by documents shared with them.
    """
    if not settings.MAX_DOCUMENTS_PER_USER:
        return
    # Serialize concurrent uploads per owner until the new pending document is
    # committed. Pending/failed documents also occupy storage slots.
    owner_id = await db.scalar(select(User.id).where(User.id == UUID(user_id)).with_for_update())
    if not owner_id:
        raise ValueError("User not found")
    if await _document_count(owner_id, db) >= settings.MAX_DOCUMENTS_PER_USER:
        raise ValueError(
            f"Document limit reached: {settings.MAX_DOCUMENTS_PER_USER} documents. Delete a document to free a slot."
        )


@asynccontextmanager
async def query_slot(user_id: UUID, db: AsyncSession):
    """Reserve before generation without holding a row lock during provider I/O."""
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today = and_(User.daily_queries_date >= start, User.daily_queries_date < start + timedelta(days=1))
    used = case((today, func.coalesce(User.daily_queries_count, 0)), else_=0)
    has_slot = [used < settings.MAX_QUERIES_PER_DAY] if settings.MAX_QUERIES_PER_DAY else []
    result = await db.execute(
        update(User)
        .where(User.id == user_id, *has_slot)
        .values(daily_queries_count=used + 1, daily_queries_date=now)
        .returning(User.id)
        .execution_options(synchronize_session=False)
    )
    if result.scalar_one_or_none() is None:
        await db.rollback()
        raise QueryLimitReached(
            f"Daily question limit reached: {settings.MAX_QUERIES_PER_DAY} per day. It resets at midnight UTC."
        )
    await db.commit()
    try:
        yield
    except BaseException:
        # Include request cancellation. Never refund yesterday's query against today.
        await db.rollback()
        await db.execute(
            update(User)
            .where(User.id == user_id, today, User.daily_queries_count > 0)
            .values(daily_queries_count=User.daily_queries_count - 1)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        raise
