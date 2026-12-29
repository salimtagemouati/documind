"""Document permissions, history, caching and deletion on SQLite. PostgreSQL: scripts/check_access_control.py."""
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from starlette.websockets import WebSocketDisconnect

from app.api.routes import documents as document_routes
from app.api.routes import query as query_routes
from app.core.security import create_access_token
from app.models.models import (
    DOCUMENT_PERMISSIONS,
    AuditEvent,
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentStatus,
    Group,
    GroupMembership,
    Organization,
    OrganizationMembership,
    QueryHistory,
    User,
)
from app.schemas.schemas import QueryResponse, SourceChunk
from app.services.authorization import accessible_document_ids, permissions_on, require_document, require_documents
from app.services.embeddings import EmbeddingUnavailable
from app.services.providers import QueueFull, RuntimeUnavailable
from tests.access_matrix import World

FACT = "The Quellmar warranty lasts 31 months."


class Office:
    """One organization: an owner of a document, a colleague without access, and helpers to change that."""

    def __init__(self, db, client):
        self.db, self.client = db, client

    async def add(self, *rows):
        self.db.add_all(rows)
        await self.db.commit()
        return rows[0]

    async def person(self, name, role="member"):
        user = await self.add(User(id=uuid4(), email=f"{name}@quellmar.example.com", hashed_password="unused"))
        if role:
            await self.add(OrganizationMembership(organization_id=self.org.id, user_id=user.id, role=role))
        return user.id

    async def document(self, owner, org=True, name="terms.txt"):
        document = await self.add(Document(
            id=uuid4(), user_id=owner, organization_id=self.org.id if org else None, filename=name,
            original_filename=name, file_type="txt", file_size_bytes=len(FACT), status=DocumentStatus.ready,
            storage_path=f"{owner}/{uuid4()}/original", summary="S",
        ))
        await self.add(DocumentChunk(document_id=document.id, chunk_index=0, content=FACT, token_count=9, page_number=1))
        path = document_routes._local_storage_path(document.storage_path)
        document_routes._write_local_original(path, FACT.encode())
        return document.id

    async def grant(self, document, permission, user=None, group=None):
        await self.add(DocumentPermission(document_id=document, permission=permission, grantee_user_id=user,
                                          grantee_group_id=group))

    async def revoke(self, document):
        await self.db.execute(delete(DocumentPermission).where(DocumentPermission.document_id == document))
        await self.db.commit()

    async def call(self, user, method, path, **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(str(user))}"}
        return await self.client.request(method, "/api/v1" + path, headers=headers, **kwargs)

    async def ask(self, user, document, question="How long is the warranty?"):
        return await self.call(user, "POST", "/query/", json={"document_id": str(document), "question": question})

    async def history(self, user):
        return (await self.call(user, "GET", "/query/history")).json()["items"]


def answer(question, query_id, **kwargs):
    return QueryResponse(
        question=question, answer=FACT, model_used=query_routes.get_settings().LLM_MODEL, tokens_used=1, latency_ms=1,
        sources=[SourceChunk(content=FACT, chunk_index=0, page_number=1, similarity_score=1)], from_cache=False,
        query_id=query_id,
    )


@pytest_asyncio.fixture
async def office(async_client, db_session, monkeypatch):
    from app.services import cache_service

    monkeypatch.setattr(document_routes.settings, "STORAGE_BACKEND", "local")
    monkeypatch.setattr(cache_service, "_memory_cache", {})

    async def generate(**kwargs):
        return answer(**kwargs)

    monkeypatch.setattr(query_routes, "answer_question", generate)
    world = Office(db_session, async_client)
    world.org = await world.add(Organization(id=uuid4(), name="Quellmar"))
    world.owner = await world.person("owner")
    world.colleague = await world.person("colleague")
    return world


# ─── The rule ────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
@pytest.mark.parametrize("seed", [1, 2, 3])
async def test_expression_matches_an_independent_implementation(db_session, seed):
    world = World(seed)
    for layer in world.layers():
        db_session.add_all(layer)
        await db_session.flush()
    for user in world.users:
        expected = {p: world.allowed(user.id, p) for p in DOCUMENT_PERMISSIONS}
        for permission in DOCUMENT_PERMISSIONS:
            found = set(await db_session.scalars(accessible_document_ids(user.id, permission)))
            assert found == expected[permission], permission
        held = await permissions_on(db_session, user.id, [d.id for d in world.documents])
        assert held == {d.id: [p for p in DOCUMENT_PERMISSIONS if d.id in expected[p]] for d in world.documents}


@pytest.mark.asyncio
async def test_nobody_and_unknown_permissions_get_nothing(office):
    document = await office.document(office.owner)
    group = await office.add(Group(id=uuid4(), organization_id=office.org.id, name="G"))
    await office.grant(document, "read", group=group.id)
    assert list(await office.db.scalars(accessible_document_ids(None, "read"))) == []
    with pytest.raises(ValueError):
        accessible_document_ids(office.owner, "admin")


@pytest.mark.asyncio
async def test_unreadable_is_404_and_readable_without_permission_is_403(office):
    mine, theirs = await office.document(office.colleague), await office.document(office.owner)
    codes = []
    for permission in (None, "read"):
        if permission:
            await office.grant(theirs, permission, user=office.colleague)
        with pytest.raises(HTTPException) as refused:
            await require_document(office.db, office.colleague, theirs, "query")
        codes.append(refused.value.status_code)
        with pytest.raises(HTTPException) as refused:
            await require_documents(office.db, office.colleague, [mine, theirs], "query")
        codes.append(refused.value.status_code)
    assert codes == [404, 404, 403, 403]
    assert [d.id for d in await require_documents(office.db, office.colleague, [theirs, mine], "read")] == [theirs, mine]


# ─── Documents ───────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_each_route_checks_its_own_permission(office):
    document = await office.document(office.owner)
    await office.db.execute(update(Document).where(Document.id == document).values(status=DocumentStatus.failed))
    await office.db.commit()
    routes = {("GET", ""): "read", ("GET", "/file"): "read", ("POST", "/retry"): "manage", ("DELETE", ""): "delete"}
    for (method, suffix), needed in routes.items():
        assert (await office.call(office.colleague, method, f"/documents/{document}{suffix}")).status_code == 404
    await office.grant(document, "read", user=office.colleague)
    for (method, suffix), needed in routes.items():
        code = (await office.call(office.colleague, method, f"/documents/{document}{suffix}")).status_code
        assert code == (200 if needed == "read" else 403), (method, suffix)
    assert (await office.ask(office.colleague, document)).status_code == 403


@pytest.mark.asyncio
async def test_list_holds_readable_documents_and_the_callers_permissions(office):
    personal = await office.document(office.owner, org=False)
    shared = await office.document(office.owner)
    assert (await office.call(office.colleague, "GET", "/documents/")).json()["total"] == 0
    await office.grant(shared, "manage", user=office.colleague)
    listed = (await office.call(office.colleague, "GET", "/documents/")).json()
    assert [(d["id"], d["permissions"], d["owner_user_id"], d["organization_id"]) for d in listed["items"]] == [
        (str(shared), ["read", "query", "manage"], str(office.owner), str(office.org.id))]
    mine = (await office.call(office.owner, "GET", "/documents/")).json()["items"]
    assert {d["id"]: d["organization_id"] for d in mine} == {str(personal): None, str(shared): str(office.org.id)}
    assert all(d["permissions"] == list(DOCUMENT_PERMISSIONS) for d in mine)


@pytest.mark.asyncio
async def test_original_is_served_as_a_safe_download(office):
    name = 'été "x"\r\nSet-Cookie: a=b; é.txt'
    document = await office.document(office.owner, org=False, name=name)
    response = await office.call(office.owner, "GET", f"/documents/{document}/file")
    assert response.content == FACT.encode()
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    assert "set-cookie" not in response.headers
    disposition = response.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="_t_ _x___Set-Cookie_ a_b_ _.txt"; filename*=UTF-8\'\'%C3%A9t')
    assert disposition.count('"') == 2

    document_routes._local_storage_path(
        await office.db.scalar(select(Document.storage_path).where(Document.id == document))).unlink()
    assert (await office.call(office.owner, "GET", f"/documents/{document}/file")).status_code == 404


@pytest.mark.asyncio
async def test_upload_to_an_organization_needs_an_uploading_role(office):
    async def upload(user, organization_id):
        response = await office.call(user, "POST", "/documents/upload", data={"organization_id": str(organization_id)},
                                     files={"file": ("a.txt", b"A short text.", "text/plain")})
        return response.status_code, response.json()

    assert (await upload(await office.person("auditor", "auditor"), office.org.id))[0] == 403
    assert (await upload(await office.person("stranger", None), office.org.id))[0] == 404
    code, created = await upload(office.colleague, office.org.id)
    assert code == 202
    stored = await office.db.scalar(select(Document.organization_id).where(Document.filename == "a.txt"))
    assert stored == office.org.id
    assert (await office.call(office.owner, "GET", f"/documents/{created['id']}")).status_code == 404


@pytest.mark.asyncio
async def test_deletion_removes_other_peoples_answers_that_quote_the_document(office):
    document, other = await office.document(office.owner), await office.document(office.owner)
    for target in (document, other):
        await office.grant(target, "query", user=office.colleague)
    entry = dict(user_id=office.colleague, question="Q", answer=FACT)
    await office.add(
        QueryHistory(**entry, document_id=document),
        QueryHistory(**entry, document_id=other, document_ids=[str(other), str(document)]),
        QueryHistory(**entry, document_id=other),
    )
    assert (await office.call(office.owner, "DELETE", f"/documents/{document}")).status_code == 200
    assert [item["document_id"] for item in await office.history(office.colleague)] == [str(other)]
    counts = [await office.db.scalar(select(func.count()).select_from(t).where(t.document_id == document))
              for t in (DocumentChunk, DocumentPermission, QueryHistory)]
    assert counts == [0, 0, 0]


# ─── Questions, history and cache ────────────────────────────────────────────
@pytest.mark.asyncio
async def test_history_follows_access_to_every_document(office):
    first, second = await office.document(office.owner), await office.document(office.owner)
    for target in (first, second):
        await office.grant(target, "query", user=office.colleague)
    await office.add(QueryHistory(user_id=office.colleague, question="Both?", answer=FACT, sources=[{"content": FACT}],
                                  document_id=first, document_ids=[str(first), str(second)]))
    item, = await office.history(office.colleague)
    assert (item["answer"], item["sources"], item["access_revoked"]) == (FACT, [{"content": FACT}], False)

    await office.revoke(second)
    await office.grant(second, "read", user=office.colleague)  # Reading is not enough to see an answer.
    item, = await office.history(office.colleague)
    assert (item["question"], item["answer"], item["sources"], item["access_revoked"]) == ("Both?", "", [], True)

    await office.grant(second, "query", user=office.colleague)
    assert (await office.history(office.colleague))[0]["answer"] == FACT


@pytest.mark.asyncio
async def test_cached_answer_is_per_user_and_checked_against_access(office):
    document = await office.document(office.owner)
    await office.grant(document, "query", user=office.colleague)
    assert [(await office.ask(office.colleague, document)).json()["from_cache"] for _ in range(2)] == [False, True]
    assert (await office.ask(office.owner, document)).json()["from_cache"] is False
    await office.revoke(document)
    response = await office.ask(office.colleague, document)
    assert response.status_code == 404 and FACT not in response.text


@pytest.mark.asyncio
async def test_private_mode_caches_no_answers(monkeypatch):
    from app.services import cache_service

    monkeypatch.setattr(cache_service, "_memory_cache", {})
    monkeypatch.setattr(cache_service.settings, "DOCUMIND_MODE", "private")
    await cache_service.set_cached_answer("d", "q", {"answer": FACT})
    await cache_service.set_cached_analysis("d", "summary", {"answer": FACT})
    assert cache_service._memory_cache == {}
    assert await cache_service.get_cached_answer("d", "q") is None


@pytest.mark.asyncio
async def test_access_revoked_during_generation_discards_the_answer(office, monkeypatch):
    from app.services import cache_service

    document = await office.document(office.owner)
    group = await office.add(Group(id=uuid4(), organization_id=office.org.id, name="Contracts"))
    await office.add(GroupMembership(group_id=group.id, user_id=office.colleague))
    await office.grant(document, "query", group=group.id)

    async def slow(**kwargs):
        await office.db.execute(delete(GroupMembership))
        return answer(**kwargs)

    monkeypatch.setattr(query_routes, "answer_question", slow)
    response = await office.ask(office.colleague, document)
    assert response.status_code == 404 and FACT not in response.text
    assert await office.history(office.colleague) == []
    assert cache_service._memory_cache == {}
    user = await office.db.scalar(select(User).where(User.id == office.colleague).execution_options(populate_existing=True))
    assert (user.daily_queries_count, user.queries_made) == (0, 0)


@pytest.mark.asyncio
async def test_local_runtime_errors_become_clean_responses(office, monkeypatch):
    document = await office.document(office.owner)

    async def busy(**kwargs):
        await kwargs["db"].scalar(select(func.count(Document.id)))  # The failure then rolls back a transaction.
        raise QueueFull("The queue is full.")

    monkeypatch.setattr(query_routes, "answer_question", busy)
    response = await office.ask(office.owner, document)
    assert (response.status_code, response.json()) == (429, {"detail": "The queue is full."})


@pytest.mark.asyncio
async def test_zero_means_no_limit(office, monkeypatch):
    settings = query_routes.get_settings()
    document = await office.document(office.owner, org=False)
    for name in ("MAX_DOCUMENTS_PER_USER", "MAX_QUERIES_PER_DAY"):
        monkeypatch.setattr(settings, name, 1)
    upload = dict(files={"file": ("a.txt", b"A short text.", "text/plain")})
    assert (await office.ask(office.owner, document, "First question?")).status_code == 200
    assert (await office.ask(office.owner, document, "Second question?")).status_code == 429
    assert (await office.call(office.owner, "POST", "/documents/upload", **upload)).status_code == 429
    for name in ("MAX_DOCUMENTS_PER_USER", "MAX_QUERIES_PER_DAY"):
        monkeypatch.setattr(settings, name, 0)
    assert (await office.ask(office.owner, document, "Second question?")).status_code == 200
    assert (await office.call(office.owner, "POST", "/documents/upload", **upload)).status_code == 202
    usage = (await office.call(office.owner, "GET", "/analytics/me")).json()
    assert (usage["document_limit"], usage["daily_query_limit"], usage["queries_today"]) == (0, 0, 2)


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [
    EmbeddingUnavailable("LM Studio is not running."), RuntimeUnavailable("LM Studio lists no generation model."),
])
async def test_failed_upload_says_what_is_wrong_with_the_local_runtime(office, monkeypatch, error):
    async def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr(document_routes, "prepare_index", unavailable)
    created = await office.call(office.owner, "POST", "/documents/upload",
                                files={"file": ("a.txt", b"A short text.", "text/plain")})
    document = (await office.call(office.owner, "GET", f"/documents/{created.json()['id']}")).json()
    assert (document["status"], document["error_message"]) == ("failed", str(error))


# ─── WebSocket ───────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_progress_socket_does_not_reveal_other_peoples_documents(office, test_app):
    document = await office.document(office.owner)
    client = TestClient(test_app)  # Not entered: the recovery loop would share the single SQLite connection.

    def first_message(user, target):
        with client.websocket_connect(f"/api/v1/ws/documents/{target}?token={create_access_token(str(user))}") as ws:
            return ws.receive_json()

    assert first_message(office.owner, document)["stage"] == "complete"
    hidden, missing = first_message(office.colleague, document), first_message(office.colleague, uuid4())
    assert hidden == missing == {"stage": "error", "progress": 0, "message": "Document not found"}
    await office.grant(document, "read", user=office.colleague)
    assert first_message(office.colleague, document)["stage"] == "complete"
    with pytest.raises(WebSocketDisconnect):
        first_message(uuid4(), document)


@pytest.mark.asyncio
async def test_nothing_is_audited_outside_private_mode(office):
    document = await office.document(office.owner)
    await office.call(office.owner, "GET", f"/documents/{document}/file")
    await office.call(office.colleague, "GET", f"/documents/{document}")
    assert await office.db.scalar(select(func.count(AuditEvent.id))) == 0
