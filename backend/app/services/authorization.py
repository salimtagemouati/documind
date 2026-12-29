"""Document access rules as SQLAlchemy expressions.

`has_document_permission` in migration 007 is the definition; this is the same rule for code that
must also run on SQLite. scripts/check_access_control.py asserts that the two agree.
"""
from collections.abc import Iterable, Sequence
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import Select, and_, exists, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.models import (
    DOCUMENT_PERMISSIONS,
    Document,
    DocumentPermission,
    Group,
    GroupMembership,
    OrganizationMembership,
)
from app.services import audit


def _granting(permission: str) -> tuple[str, ...]:
    """Stored permissions that satisfy a request for `permission`."""
    if permission == "read":
        return DOCUMENT_PERMISSIONS
    return ("query", "manage") if permission == "query" else (permission,)


def accessible_document_ids(user_id: UUID, permission: str) -> Select:
    """IDs of every document on which the user holds the permission, for `Document.id.in_(...)`."""
    if permission not in DOCUMENT_PERMISSIONS:
        raise ValueError(f"Unknown document permission: {permission}")
    if user_id is None:
        # `column == None` compiles to IS NULL, which would match group grants.
        return select(Document.id).where(false())
    # An alias, because the result is usually nested in a statement that also selects from documents.
    doc = aliased(Document)
    member = exists().where(
        OrganizationMembership.organization_id == doc.organization_id,
        OrganizationMembership.user_id == user_id,
    ).correlate(doc)
    through_group = exists().where(
        Group.id == DocumentPermission.grantee_group_id,
        Group.organization_id == doc.organization_id,
        GroupMembership.group_id == Group.id,
        GroupMembership.user_id == user_id,
    ).correlate(doc, DocumentPermission)
    granted = exists().where(
        DocumentPermission.document_id == doc.id,
        DocumentPermission.permission.in_(_granting(permission)),
        or_(DocumentPermission.grantee_user_id == user_id, through_group),
    ).correlate(doc)
    return select(doc.id).where(or_(
        and_(doc.organization_id.is_(None), doc.user_id == user_id),
        and_(doc.organization_id.is_not(None), member, or_(doc.user_id == user_id, granted)),
    ))


async def permissions_on(db: AsyncSession, user_id: UUID, document_ids: Iterable[UUID]) -> dict[UUID, list[str]]:
    """The permissions the user holds on each of these documents."""
    rows = await db.execute(
        select(Document.id, *(Document.id.in_(accessible_document_ids(user_id, p)) for p in DOCUMENT_PERMISSIONS))
        .where(Document.id.in_(list(document_ids)))
    )
    return {row[0]: [p for p, held in zip(DOCUMENT_PERMISSIONS, row[1:]) if held] for row in rows}


async def require_documents(
    db: AsyncSession, user_id: UUID, document_ids: Sequence[UUID], permission: str
) -> list[Document]:
    """Return the documents in the order given, or raise if the permission is missing on any of them.

    404 when one is not readable, so that its existence stays hidden; 403 when all are readable.
    """
    found = {doc.id: doc for doc in await db.scalars(
        select(Document)
        .where(Document.id.in_(document_ids), Document.id.in_(accessible_document_ids(user_id, permission)))
        .execution_options(populate_existing=True)
    )}
    missing = [document_id for document_id in document_ids if document_id not in found]
    if not missing:
        return [found[document_id] for document_id in document_ids]

    readable = set(await db.scalars(
        select(Document.id).where(Document.id.in_(missing), Document.id.in_(accessible_document_ids(user_id, "read")))
    ))
    for document_id in missing:
        await audit.record_denied(user_id, document_id, permission)
    hidden = [str(document_id) for document_id in missing if document_id not in readable]
    if hidden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found" if len(document_ids) == 1
            else f"One or more documents not found or unauthorized: {', '.join(hidden)}",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to do this with this document",
    )


async def require_document(db: AsyncSession, user_id: UUID, document_id: UUID, permission: str) -> Document:
    """Return the document, or raise 404 when it is not readable and 403 when only this permission is missing."""
    return (await require_documents(db, user_id, [document_id], permission))[0]
