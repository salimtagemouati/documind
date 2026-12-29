"""Audit events for private mode: metadata only, never content.

What happens when an event cannot be written:

- `record` runs in the caller's transaction and raises 503. Sign-in, registration, upload, deletion,
  retry, asking, returning an answer and opening a document therefore fail closed: the change is
  rolled back, or the content is withheld.
- `record_denied` and `record_login_failure` describe a request that is refused anyway. The refusal
  stands, and the lost event is reported as `audit_write_failed` at error level.
- `record_provider_change` runs at startup and stops the service if the log cannot be written.

Outside private mode nothing is written.
"""
import re
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import insert, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.internal_auth import correlation_id
from app.core.logging import get_logger
from app.db import database
from app.models.models import AuditEvent, Document

settings = get_settings()
logger = get_logger(__name__)

ACTIONS = frozenset({
    "auth.login", "auth.register", "document.upload", "document.delete", "document.open",
    "query.ask", "query.answer", "query.abstain", "access.denied", "provider.changed",
    "index.rebuild", "evaluation.run",
})
DETAIL_KEYS = frozenset({
    "permission", "view", "document_count", "file_type", "file_size_bytes", "answer_status",
    "embedding_provider", "embedding_model", "index_version", "dimensions", "chunk_count",
})
# Identifiers only. Anything with a space could be a sentence, a filename or a question.
_IDENTIFIER = re.compile(r"[A-Za-z0-9._:/@+-]{1,200}")


def _checked(name: str, value):
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, str) and _IDENTIFIER.fullmatch(value):
        return value
    raise ValueError(f"Audit field {name} must be a number, a boolean or an identifier")


def _values(action: str, outcome: str, actor: UUID | None, organization_id: UUID | None, resource_type: str | None,
            resource_id, provider: str | None, model: str | None, latency_ms: int | None,
            error_category: str | None, detail: dict) -> dict:
    if action not in ACTIONS:
        raise ValueError(f"Unknown audit action: {action}")
    unexpected = set(detail) - DETAIL_KEYS
    if unexpected:
        raise ValueError(f"Unexpected audit detail: {', '.join(sorted(unexpected))}")
    return {
        "action": action, "outcome": outcome, "actor_user_id": actor, "organization_id": organization_id,
        "resource_type": _checked("resource_type", resource_type),
        "resource_id": _checked("resource_id", None if resource_id is None else str(resource_id)),
        # Runtimes choose model names, so an unusual one is cleaned rather than refused.
        "provider": _checked("provider", provider), "model": model and re.sub(r"[^A-Za-z0-9._:/@+-]", "_", model)[:200],
        "latency_ms": latency_ms, "error_category": _checked("error_category", error_category),
        "correlation_id": correlation_id.get(),
        "detail": {key: _checked(key, value) for key, value in detail.items() if value is not None} or None,
    }


async def record(
    db: AsyncSession, action: str, *, actor: UUID | None, outcome: str = "success",
    organization_id: UUID | None = None, resource_type: str | None = None, resource_id=None,
    provider: str | None = None, model: str | None = None, latency_ms: int | None = None,
    error_category: str | None = None, **detail,
) -> None:
    """Add an event to the caller's transaction, which the caller commits."""
    values = _values(action, outcome, actor, organization_id, resource_type, resource_id,
                     provider, model, latency_ms, error_category, detail)
    if not settings.is_private:
        return
    try:
        await db.execute(insert(AuditEvent).values(**values))
    except SQLAlchemyError as exc:
        logger.error("audit_write_failed", action=action, error_type=type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The audit log is unavailable, so the request was not completed.",
        ) from None


async def record_denied(user_id: UUID | None, document_id: UUID, permission: str) -> None:
    """Record a refused document access in its own transaction; the caller's is rolled back."""
    if not settings.is_private:
        return
    try:
        async with database.system_session() as db:
            organization_id = await db.scalar(select(Document.organization_id).where(Document.id == document_id))
            await record(db, "access.denied", actor=user_id, outcome="denied", organization_id=organization_id,
                         resource_type="document", resource_id=document_id, permission=permission)
            await db.commit()
    except HTTPException:
        pass  # Already logged by record.
    except (SQLAlchemyError, OSError) as exc:
        logger.error("audit_write_failed", action="access.denied", error_type=type(exc).__name__)


async def record_login_failure(user_id: UUID | None, reason: str) -> None:
    """Record a failed sign-in. The attempted email address is not stored."""
    if not settings.is_private:
        return
    try:
        async with database.system_session() as db:
            await record(db, "auth.login", actor=user_id, outcome="denied", error_category=reason)
            await db.commit()
    except HTTPException:
        pass  # Already logged by record.
    except (SQLAlchemyError, OSError) as exc:
        logger.error("audit_write_failed", action="auth.login", error_type=type(exc).__name__)


async def record_provider_change() -> None:
    """Record the configured local providers at startup when they differ from the last recorded ones."""
    if not settings.is_private:
        return
    current = {
        "provider": settings.PRIVATE_LLM_PROVIDER, "model": settings.PRIVATE_LLM_MODEL or None,
        "embedding_provider": settings.PRIVATE_EMBEDDING_PROVIDER,
        "embedding_model": settings.PRIVATE_EMBEDDING_MODEL or None,
    }
    async with database.system_session() as db:
        last = (await db.execute(
            select(AuditEvent.provider, AuditEvent.model, AuditEvent.detail)
            .where(AuditEvent.action == "provider.changed").order_by(AuditEvent.occurred_at.desc()).limit(1)
        )).one_or_none()
        recorded = last and {
            "provider": last.provider, "model": last.model,
            "embedding_provider": (last.detail or {}).get("embedding_provider"),
            "embedding_model": (last.detail or {}).get("embedding_model"),
        }
        if recorded != current:
            await record(db, "provider.changed", actor=None, resource_type="provider", **current)
            await db.commit()
