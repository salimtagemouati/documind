"""Access control on a disposable PostgreSQL, through the real application roles. Requires Docker.

    cd backend && .venv/bin/python ../scripts/check_access_control.py

FastAPI runs in private mode in this process, connected as documind_ai and documind_system. Grants
and revocations are made as documind_api, as the business API makes them. The model is a stub that
records every prompt; no runtime or provider is called. All people and documents are invented.
"""

import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WARRANTY = "The Quellmar warranty lasts 31 months from delivery."
SALARY = "The Quellmar salary budget grows by 4.7 percent."
FILENAME = "quellmar-private-terms.txt"
passed = 0


def check(name: str, ok: object, note: object = "") -> None:
    global passed
    if not ok:
        raise AssertionError(f"{name}: {note}")
    passed += 1
    print(f"PASS  {name}", flush=True)


def run_migrations(url: str, sources: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "app.db.migrate"], cwd=ROOT / "backend", capture_output=True, text=True, timeout=120,
        env={"PATH": os.environ["PATH"], "MIGRATION_DATABASE_URL": url, "MIGRATIONS_DIR": sources},
    )


async def check_migrations(owner_url: str, tmp: str) -> None:
    import asyncpg

    first, second = await asyncio.gather(*(asyncio.to_thread(run_migrations, owner_url) for _ in range(2)))
    outputs = sorted([first.stdout, second.stdout])
    check("two concurrent runners apply each migration once",
          first.returncode == second.returncode == 0 and outputs[0].startswith("Applied 10 ")
          and outputs[1].startswith("Database is up to date"), [first, second])
    check("applying the migrations again changes nothing", "up to date" in run_migrations(owner_url).stdout)

    copies = Path(tmp) / "migrations"
    shutil.copytree(ROOT / "backend/migrations", copies)
    shutil.copy(ROOT / "scripts/001_init_schema.sql", copies)
    with (copies / "007_access_control.sql").open("a") as changed:
        changed.write("\n-- edited\n")
    result = run_migrations(owner_url, str(copies))
    check("an edited migration is refused", result.returncode == 1 and "changed after it was applied" in result.stderr)

    owner = await asyncpg.connect(owner_url)
    for name in ("000_private_bootstrap", "007_access_control", "008_embedding_indexes", "009_private_roles"):
        await owner.execute((ROOT / f"backend/migrations/{name}.sql").read_text())
    check("the private SQL files are idempotent on their own", True)
    await owner.close()


async def check_application(owner_url: str, passwords: dict) -> None:
    import asyncpg
    import httpx
    import jwt
    import uvicorn
    from app.core.config import get_settings
    from app.core.limiter import limiter
    from app.core.security import create_access_token
    from app.core.signing_key import public_key_text
    from app.db import database
    from app.main import app
    from app.models.models import DOCUMENT_PERMISSIONS, Document, DocumentChunk, User
    from app.services import audit, providers
    from app.services.authorization import accessible_document_ids
    from app.services.rag_service import document_texts
    from sqlalchemy import func, select, text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from tests.access_matrix import World

    settings = get_settings()
    limiter.enabled = False
    owner = await asyncpg.connect(owner_url)
    connections = {role: await asyncpg.connect(re.sub(r"//.*?@", f"//{role}:{password}@", owner_url))
                   for role, password in passwords.items()}
    api = connections["documind_api"]

    # ── A model that records what it is shown ───────────────────────────────
    prompts: list[str] = []
    gate = {"entered": asyncio.Event(), "release": asyncio.Event()}
    gate["release"].set()

    class StubProvider(providers.LocalProvider):
        name = label = "stub"

        async def resolve_model(self):
            return providers.ModelInfo("stub/model", "generation", context_tokens=8192, loaded=True)

        async def _generate(self, model, messages, schema, max_tokens, timeout):
            prompt = json.dumps(messages, ensure_ascii=False).replace('\\"', '"')
            if "same_subject" in json.dumps(schema):
                verdict = {"asked_about": "", "quoted_about": "", "same_subject": True, "answers_question": True}
                return json.dumps(verdict), 1, 1, False
            if "evidence_id" not in json.dumps(schema):
                return "{}", 1, 1, False  # Document analysis falls back to literal extracts.
            prompts.append(prompt)
            gate["entered"].set()
            await gate["release"].wait()
            for fact in (WARRANTY, SALARY):
                if fact in prompt and "Norvane" not in prompt:
                    number = re.findall(r'"id": "E(\d+)"', prompt[:prompt.rindex(fact)])[-1]
                    reply = {"status": "answered", "answer": f"{fact} [E{number}]",
                             "citations": [{"evidence_id": f"E{number}", "quote": fact}]}
                    return json.dumps(reply), 1, 1, False
            return json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []}), 1, 1, False

    providers._provider = StubProvider("http://127.0.0.1:9", providers.GenerationGate(2, 4))

    # ── Callers ─────────────────────────────────────────────────────────────
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://ai-service")

    def internal(subject, key=settings.INTERNAL_SERVICE_KEY, age=0, **claims):
        now = int(time.time()) - age
        return jwt.encode({"iss": "documind-business-api", "aud": "documind-ai-service", "sub": str(subject),
                           "cid": "check-0001", "iat": now, "exp": now + 60, **claims}, key, algorithm="HS256")

    def headers_for(user):
        return {"Authorization": f"Bearer {create_access_token(str(user))}", "X-Internal-Token": internal(user)}

    async def call(user, method, path, **kwargs):
        return await client.request(method, "/api/v1" + path, headers=headers_for(user), **kwargs)

    async def as_api(user, sql, *args):
        """One statement as the business API acting for a user."""
        async with api.transaction():
            await api.execute("SELECT set_config('app.user_id', $1, true)", str(user))
            return await api.fetch(sql, *args)

    async def refused(awaitable):
        try:
            await awaitable
        except asyncpg.InsufficientPrivilegeError:
            return True
        return False

    async def grant(granter, document, permission, user=None, group=None):
        await as_api(granter, "INSERT INTO document_permissions (id, document_id, grantee_user_id, grantee_group_id, "
                     "permission, granted_by) VALUES (gen_random_uuid(), $1, $2, $3, $4, $5)",
                     document, user, group, permission, granter)

    async def revoke(granter, document, permission):
        rows = await as_api(granter, "DELETE FROM document_permissions WHERE document_id = $1 AND permission = $2 "
                            "RETURNING id", document, permission)
        assert rows, "Nothing was revoked"

    async def person(name):
        return await owner.fetchval("INSERT INTO users (email, hashed_password) VALUES ($1, 'unused') RETURNING id",
                                    f"{name}@quellmar.example.com")

    async def organization(creator, name):
        new = await owner.fetchval("SELECT gen_random_uuid()")
        await as_api(creator, "INSERT INTO organizations (id, name) VALUES ($1, $2)", new, name)
        await as_api(creator, "INSERT INTO organization_memberships VALUES ($1, $2, 'owner')", new, creator)
        return new

    async def member(manager, org, user, role):
        await as_api(manager, "INSERT INTO organization_memberships VALUES ($1, $2, $3)", org, user, role)

    async def leave(manager, org, user):
        return await as_api(manager, "DELETE FROM organization_memberships WHERE organization_id = $1 "
                            "AND user_id = $2 RETURNING role", org, user)

    async def upload(user, content, org=None):
        data = {"organization_id": str(org)} if org else None
        response = await call(user, "POST", "/documents/upload", data=data,
                              files={"file": (FILENAME, content.encode(), "text/plain")})
        assert response.status_code == 202, response.text
        return response.json()["id"]

    async def status_of(user, document, suffix="", method="GET"):
        return (await call(user, method, f"/documents/{document}{suffix}")).status_code

    async def ask(user, document, question="What does the Quellmar document state?"):
        return await call(user, "POST", "/query/", json={"document_id": str(document), "question": question})

    async def last_answer(user):
        return (await call(user, "GET", "/query/history")).json()["items"][0]

    async def events(action=None):
        return await owner.fetch("SELECT * FROM audit_events WHERE $1::text IS NULL OR action = $1 "
                                 "ORDER BY occurred_at", action)

    # ── Internal token ──────────────────────────────────────────────────────
    anna, boris, chloe, dario, erin, outsider = [
        await person(name) for name in ("anna", "boris", "chloe", "dario", "erin", "outsider")]
    bearer = {"Authorization": f"Bearer {create_access_token(str(anna))}"}
    bad = {
        "missing": None,
        "forged": internal(anna, key="k" * 40),
        "signed with the user key": internal(anna, key=public_key_text(settings.JWT_PRIVATE_KEY)),
        "expired": internal(anna, age=120),
        "long-lived": internal(anna, exp=int(time.time()) + 3600),
        "for another user": internal(boris),
        "anonymous with a user token": internal("anonymous"),
        "for another audience": internal(anna, aud="other"),
        "from another issuer": internal(anna, iss="other"),
    }
    for name, token in bad.items():
        extra = {"X-Internal-Token": token} if token else {}
        response = await client.get("/api/v1/documents/", headers={**bearer, **extra})
        check(f"internal token {name} is refused", response.status_code == 401, response.text)
    check("health needs no internal token", (await client.get("/health")).status_code == 200)
    anonymous = {"X-Internal-Token": internal("anonymous")}
    check("a valid internal token alone grants nothing",
          (await client.get("/api/v1/documents/", headers=anonymous)).status_code in (401, 403))
    response = await call(anna, "GET", "/documents/")
    check("matching tokens are accepted and the correlation ID comes back",
          response.status_code == 200 and response.headers["x-correlation-id"] == "check-0001", response.text)

    # ── Sign-in through the system role ─────────────────────────────────────
    account = {"email": "greta@quellmar.example.com", "password": "Fictional-" + secrets.token_hex(8) + "1"}
    for path, body, code in (("register", account, 201), ("login", account, 200),
                             ("login", {**account, "password": "Wrong-password-1"}, 401)):
        response = await client.post(f"/api/v1/auth/{path}", json=body, headers=anonymous)
        check(f"{path} answers {code}", response.status_code == code, response.text)
    check("sign-ins are recorded with their outcome",
          [e["outcome"] for e in await events("auth.login")] == ["success", "denied"]
          and len(await events("auth.register")) == 1)
    check("the public demo account does not exist in private mode",
          (await client.post("/api/v1/auth/demo", headers=anonymous)).status_code == 404)
    check("the profile is readable without the password hash",
          (await call(anna, "GET", "/auth/me")).json()["email"] == "anna@quellmar.example.com")

    # ── Identity on pooled connections ──────────────────────────────────────
    who = text("SELECT pg_backend_pid(), auth.uid()::text")
    await database.engine.dispose()
    async with database.AsyncSessionLocal() as db:
        await database.bind_user(db, anna)
        pid, first = (await db.execute(who)).one()
        await db.commit()
        _, after_commit = (await db.execute(who)).one()
        await db.rollback()
        _, after_rollback = (await db.execute(who)).one()
    check("identity is applied again after a commit and a rollback",
          {first, after_commit, after_rollback} == {str(anna)})
    async with database.AsyncSessionLocal() as db:
        check("a pooled connection does not carry the identity to another request",
              tuple((await db.execute(who)).one()) == (pid, None))
    async with database.AsyncSessionLocal() as db:
        await database.bind_user(db, boris)
        check("the next request on that connection gets its own identity",
              tuple((await db.execute(who)).one()) == (pid, str(boris)))

    # ── Organizations: anna owns, boris administers, chloe, dario and erin follow ───
    org = await organization(anna, "Quellmar")
    for user, role in ((boris, "admin"), (chloe, "member"), (dario, "member"), (erin, "auditor")):
        await member(anna, org, user, role)
    other = await organization(outsider, "Elsewhere")
    personal = await upload(chloe, WARRANTY)
    shared = await upload(chloe, WARRANTY, org)
    secret = await upload(anna, SALARY, org)
    for document, user in ((personal, chloe), (shared, chloe), (secret, anna)):
        response = await call(user, "GET", f"/documents/{document}")
        assert response.json()["status"] == "ready", response.text
    check("the owner reads personal and organization documents, with every permission",
          response.json()["permissions"] == list(DOCUMENT_PERMISSIONS))
    check("a personal document is hidden from the organization's owner and admin",
          [await status_of(u, personal) for u in (anna, boris, outsider)] == [404, 404, 404])
    check("an organization document is hidden without a grant, also from owner, admin and auditor",
          [await status_of(u, shared) for u in (anna, boris, dario, erin, outsider)] == [404] * 5)
    check("the admin cannot open the original, the analysis or ask",
          [await status_of(boris, shared, "/file"), await status_of(boris, shared, "/analysis"),
           (await ask(boris, shared)).status_code] == [404] * 3)
    for user, code in ((erin, 403), (outsider, 404)):
        response = await call(user, "POST", "/documents/upload", data={"organization_id": str(org)},
                              files={"file": (FILENAME, b"text", "text/plain")})
        check(f"upload by {'an auditor' if code == 403 else 'a stranger'} is refused with {code}",
              response.status_code == code, response.text)

    # ── Direct and group grants ─────────────────────────────────────────────
    await grant(chloe, shared, "read", user=dario)
    check("read opens metadata, analysis and original",
          [await status_of(dario, shared, s) for s in ("", "/analysis", "/file")] == [200] * 3)
    check("read allows no question, retry or deletion",
          [(await ask(dario, shared)).status_code, await status_of(dario, shared, "/retry", "POST"),
           await status_of(dario, shared, "", "DELETE")] == [403] * 3)
    response = await call(dario, "GET", f"/documents/{shared}/file")
    check("the original is a download that is not sniffed",
          response.text == WARRANTY and response.headers["x-content-type-options"] == "nosniff"
          and response.headers["content-disposition"].startswith("attachment;"))
    await revoke(chloe, shared, "read")
    check("revoking the grant closes the document", await status_of(dario, shared) == 404)

    group = await owner.fetchval("SELECT gen_random_uuid()")
    await as_api(boris, "INSERT INTO groups (id, organization_id, name) VALUES ($1, $2, 'Contracts')", group, org)
    await as_api(boris, "INSERT INTO group_memberships VALUES ($1, $2)", group, dario)
    await grant(chloe, shared, "query", group=group)
    response = await ask(dario, shared)
    check("a group grant answers a question", WARRANTY in response.json().get("answer", ""), response.text)
    history = await last_answer(dario)
    check("history returns the answer while access lasts",
          WARRANTY in history["answer"] and history["sources"] and not history["access_revoked"])
    await as_api(boris, "DELETE FROM group_memberships WHERE user_id = $1", dario)
    history = await last_answer(dario)
    check("leaving the group closes the document and empties the history entry",
          await status_of(dario, shared) == 404 and history["access_revoked"] and history["answer"] == ""
          and history["sources"] == [] and history["question"].startswith("What does"))
    check("the same question is refused instead of answered from a cache",
          (await ask(dario, shared)).status_code == 404)
    await as_api(boris, "INSERT INTO group_memberships VALUES ($1, $2)", group, dario)
    check("restoring access restores the history entry", WARRANTY in (await last_answer(dario))["answer"])
    await leave(boris, org, dario)
    check("removal from the organization closes everything, despite the group", await status_of(dario, shared) == 404)
    await member(boris, org, dario, "member")
    await leave(anna, org, chloe)
    check("a removed uploader loses the organization document and keeps the personal one",
          [await status_of(chloe, shared), await status_of(chloe, personal)] == [404, 200])
    async with database.AsyncSessionLocal() as db:
        await database.bind_user(db, chloe)
        check("row-level security agrees about the removed uploader without any filter",
              [str(i) for i in await db.scalars(select(Document.id))] == [personal])
    await member(anna, org, chloe, "member")

    # ── What reaches the model ──────────────────────────────────────────────
    prompts.clear()
    response = await call(dario, "POST", "/query/multi",
                          json={"document_ids": [shared, secret], "question": "Compare Quellmar"})
    check("a question that includes an unreadable document never reaches the model",
          response.status_code == 404 and (await ask(dario, secret)).status_code == 404 and prompts == [])
    await ask(dario, shared, "What is the Quellmar salary budget and warranty?")
    check("the prompt holds the permitted document only",
          len(prompts) == 1 and WARRANTY in prompts[0] and SALARY not in prompts[0], len(prompts))
    async with database.AsyncSessionLocal() as db:
        await database.bind_user(db, dario)
        seen = await document_texts(db, dario, [shared, secret, personal])
        check("the text used to identify a document is limited to documents the user may query",
              [str(key) for key in seen] == [str(shared)] and SALARY not in str(seen), list(seen))
    declined = await ask(dario, shared, "What salary does Norvane pay?")
    check("declining a question does not reveal that another document exists",
          declined.json()["status"] == "insufficient_evidence" and FILENAME not in declined.json()["answer"]
          and str(secret) not in declined.text and "Norvane" not in declined.json()["answer"], declined.text)

    # ── Revocation while the model is writing ───────────────────────────────
    async def stored():
        return tuple(await owner.fetchrow("SELECT (SELECT count(*) FROM query_history WHERE user_id = $1), "
                                          "(SELECT daily_queries_count FROM users WHERE id = $1)", dario))

    before, answers = await stored(), len(await events("query.answer"))
    gate["entered"].clear()
    gate["release"].clear()
    running = asyncio.create_task(ask(dario, shared))
    await asyncio.wait_for(gate["entered"].wait(), 20)
    await revoke(chloe, shared, "query")
    await asyncio.sleep(1.1)  # Long enough for the route to look twice whether the client is still there.
    gate["release"].set()
    response = await running
    check("access revoked during generation discards the answer",
          response.status_code == 404 and WARRANTY not in response.text, response.text)
    check("nothing is stored, counted or recorded as answered",
          await stored() == before and len(await events("query.answer")) == answers)

    # ── The person closes the page while the model is writing ───────────────
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="warning"))
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    address = "http://127.0.0.1:%d" % server.servers[0].sockets[0].getsockname()[1]
    gate["entered"].clear()
    gate["release"].clear()
    async with httpx.AsyncClient(timeout=1, trust_env=False) as browser:
        try:
            await browser.post(address + "/api/v1/query/", headers=headers_for(chloe),
                               json={"document_id": personal, "question": "How long is the Quellmar warranty?"})
        except httpx.ReadTimeout:
            pass
    for _ in range(50):
        failures = [e for e in await events("query.answer") if e["outcome"] == "failure"]
        if failures:
            break
        await asyncio.sleep(0.1)
    gate["release"].set()
    check("a closed connection stops the generation, refunds the question and is recorded",
          gate["entered"].is_set() and [e["error_category"] for e in failures] == ["client_gone"]
          and await owner.fetchval("SELECT daily_queries_count FROM users WHERE id = $1", chloe) == 0, failures)
    server.should_exit = True
    await serving

    abstained = len(await events("query.abstain"))
    response = await ask(chloe, personal, "Who directs the Norvane laboratory?")
    check("an abstention is recorded as such", response.json()["status"] == "insufficient_evidence"
          and len(await events("query.abstain")) == abstained + 1, response.text)

    # ── Forgotten filters ───────────────────────────────────────────────────
    async with database.AsyncSessionLocal() as db:
        check("without an identity a request role sees nothing",
              [await db.scalar(select(func.count(t.id))) for t in (Document, DocumentChunk, User)] == [0, 0, 0])
    async with database.AsyncSessionLocal() as db:
        await database.bind_user(db, dario)
        check("row-level security hides rows from a query without a filter",
              [await db.scalar(select(func.count(t.id))) for t in (Document, DocumentChunk)] == [0, 0]
              and list(await db.scalars(select(User.id))) == [dario])
    check("the business API role is limited the same way", await as_api(dario, "SELECT id FROM documents") == [])
    check("another organization's people, groups and names are hidden",
          [await as_api(outsider, f"SELECT * FROM {table} WHERE {column} = $1", org) for table, column in (
              ("organizations", "id"), ("organization_memberships", "organization_id"), ("groups", "organization_id"))]
          == [[], [], []])

    # ── What the business API role may change ───────────────────────────────
    await grant(chloe, shared, "share", user=dario)
    check("a sharer cannot grant a permission they do not hold",
          await refused(grant(dario, shared, "manage", user=erin)))
    await grant(dario, shared, "read", user=erin)
    check("a sharer can pass on read, and the auditor then reads", await status_of(erin, shared) == 200)
    check("nothing is granted outside the organization or on a personal document",
          await refused(grant(chloe, shared, "read", user=outsider))
          and await refused(grant(chloe, personal, "read", user=dario)))
    check("a grant cannot be made in another person's name", await refused(as_api(
        chloe, "INSERT INTO document_permissions (id, document_id, grantee_user_id, permission, granted_by) "
        "VALUES (gen_random_uuid(), $1, $2, 'query', $3)", shared, erin, anna)))
    check("an admin cannot create or remove owners, a member cannot manage people",
          await refused(member(boris, org, outsider, "owner")) and await refused(member(chloe, org, outsider, "member"))
          and await leave(boris, org, anna) == [])
    check("nobody joins an existing organization as its owner", await refused(member(outsider, org, outsider, "owner")))

    await owner.execute("UPDATE documents SET status = 'failed' WHERE id = $1", shared)
    await grant(chloe, shared, "manage", user=erin)
    response = await call(erin, "POST", f"/documents/{shared}/retry")
    check("a manager who is not the owner can reprocess a document, and it is recorded",
          response.status_code == 202 and (await call(erin, "GET", f"/documents/{shared}")).json()["status"] == "ready"
          and [str(e["actor_user_id"]) for e in await events("index.rebuild")] == [str(erin)], response.text)

    # ── Column grants ───────────────────────────────────────────────────────
    forbidden = {
        "documind_api": ("raw_text FROM documents", "summary FROM documents", "original_filename FROM documents",
                         "content FROM document_chunks", "answer FROM query_history", "hashed_password FROM users",
                         "token_digest FROM refresh_sessions", "* FROM users"),
        "documind_ai": ("hashed_password FROM users", "token_digest FROM refresh_sessions", "id FROM audit_events"),
        "documind_system": ("checksum FROM schema_migrations",),
    }
    for role, columns in forbidden.items():
        check(f"{role} cannot make {len(columns)} protected reads",
              all([await refused(connections[role].fetch(f"SELECT {column}")) for column in columns]))

    # ── Audit ───────────────────────────────────────────────────────────────
    for role, connection in connections.items():
        check(f"{role} cannot change or remove audit events", all([
            await refused(connection.execute(sql)) for sql in (
                "UPDATE audit_events SET outcome = 'success'", "DELETE FROM audit_events", "TRUNCATE audit_events",
                "ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY")]))
    check("an event cannot be written in another person's name", await refused(as_api(
        chloe, "INSERT INTO audit_events (action, outcome, actor_user_id) VALUES ('access.denied', 'denied', $1)",
        anna)))
    visible = [len(await as_api(u, "SELECT id FROM audit_events WHERE organization_id = $1", org))
               for u in (anna, boris, erin, chloe, outsider)]
    check("owner, admin and auditor see the organization's events, others none",
          visible[0] == visible[1] == visible[2] > 0 and visible[3:] == [0, 0], visible)
    recorded = {e["action"] for e in await events()}
    expected = {"auth.login", "auth.register", "document.upload", "document.open", "query.ask", "query.answer",
                "query.abstain", "index.rebuild", "access.denied", "provider.changed"}
    check("the events FastAPI is responsible for are recorded", expected <= recorded, expected - recorded)
    await audit.record_provider_change()
    check("an unchanged provider is recorded once", len(await events("provider.changed")) == 1)
    dump = str([dict(e) for e in await events()])
    check("events hold no text, question, file name or address",
          not any(part in dump for part in ("warranty", "salary", "Quellmar", FILENAME, "@quellmar", "What does")))
    check("events carry the correlation ID", {e["correlation_id"] for e in await events("query.ask")} == {"check-0001"})

    await grant(chloe, shared, "query", user=dario)
    await owner.execute("REVOKE INSERT ON audit_events FROM documind_ai")
    prompts.clear()
    codes = [await status_of(dario, shared, "/file"), (await ask(dario, shared)).status_code]
    check("opening and asking fail closed when the audit log is unavailable",
          codes == [503, 503] and prompts == [], codes)
    originals = Path(settings.LOCAL_UPLOAD_DIR)
    files = len(list(originals.rglob(FILENAME)))
    response = await call(chloe, "POST", "/documents/upload", files={"file": (FILENAME, b"text", "text/plain")})
    check("a failed upload leaves no original behind",
          response.status_code == 503 and len(list(originals.rglob(FILENAME))) == files, response.text)
    await owner.execute("GRANT INSERT ON audit_events TO documind_ai")

    # ── WebSocket progress ──────────────────────────────────────────────────
    async def progress(user, document, token):
        sent, incoming = [], [{"type": "websocket.connect"}]

        async def receive():
            if incoming:
                return incoming.pop()
            await asyncio.sleep(60)

        async def send(message):
            sent.append(message)

        await app({"type": "websocket", "path": f"/api/v1/ws/documents/{document}", "raw_path": b"", "root_path": "",
                   "scheme": "ws", "query_string": f"token={create_access_token(str(user))}".encode(),
                   "headers": [(b"x-internal-token", token.encode())], "client": ("127.0.0.1", 1),
                   "server": ("ai-service", 80), "subprotocols": []}, receive, send)
        return sent

    check("progress is sent to a reader", "complete" in str(await progress(dario, shared, internal(dario))))
    check("progress of an unreadable document looks missing",
          "Document not found" in str(await progress(boris, shared, internal(boris))))
    check("a WebSocket with another person's internal token is closed before it opens",
          [m["type"] for m in await progress(dario, shared, internal(boris))] == ["websocket.close"])

    # ── Deletion ────────────────────────────────────────────────────────────
    response = await ask(dario, shared)
    check("an answer exists before the deletion", response.status_code == 200, response.text)
    await grant(chloe, shared, "delete", user=erin)
    response = await call(erin, "DELETE", f"/documents/{shared}")
    left = await owner.fetchval("SELECT count(*) FROM query_history WHERE user_id = $1 AND answer LIKE '%31 months%'",
                                dario)
    check("a delegate can delete, and other people's answers quoting the document go with it",
          response.status_code == 200 and left == 0 and await status_of(chloe, shared) == 404, (response.text, left))
    check("the deletion is recorded", len(await events("document.delete")) == 1)

    # ── Removing a member ───────────────────────────────────────────────────
    revoke_grants = "SELECT revoke_member_grants($1, $2) AS removed"
    handover = await upload(chloe, WARRANTY, org)
    await member(outsider, other, dario, "member")
    foreign = await upload(outsider, SALARY, other)
    await grant(outsider, foreign, "read", user=dario)
    for user in (dario, erin, anna):
        await grant(chloe, handover, "read", user=user)
    await grant(chloe, handover, "query", user=dario)
    held = "SELECT count(*) FROM document_permissions WHERE document_id = $1 AND grantee_user_id = $2"

    async def removed_by(caller, target):
        return (await as_api(caller, revoke_grants, org, target))[0]["removed"]

    check("a member, a stranger and a caller without identity remove no grants",
          [await removed_by(chloe, dario), await removed_by(outsider, dario),
           await api.fetchval(revoke_grants, org, dario)] == [0, 0, 0])
    check("an admin cannot strip an owner's grants",
          await removed_by(boris, anna) == 0 and await owner.fetchval(held, handover, anna) == 1)
    await leave(boris, org, dario)
    count = await removed_by(boris, dario)
    check("an admin's call removes only that person's grants in that organization",
          count == 2 and [await owner.fetchval(held, *pair) for pair in (
              (handover, dario), (handover, erin), (handover, anna), (foreign, dario))] == [0, 1, 1, 1], count)
    await member(boris, org, dario, "member")
    check("adding the person again restores no access",
          [await status_of(dario, handover), await status_of(dario, foreign)] == [404, 200])
    check("the gateway learns the organization of a document its user cannot read",
          (await as_api(outsider, "SELECT document_organization($1) AS id", handover))[0]["id"] == org)
    check("documind_ai cannot call the functions of the business API",
          all([await refused(connections["documind_ai"].fetch(sql, *args)) for sql, args in (
              (revoke_grants, (org, dario)), ("SELECT document_organization($1)", (handover,)))]))

    # ── SQL function and SQLAlchemy expression ──────────────────────────────
    world = World()
    owner_engine = create_async_engine(owner_url.replace("postgresql://", "postgresql+asyncpg://"))
    async with AsyncSession(owner_engine, expire_on_commit=False) as db:
        for layer in world.layers():
            db.add_all(layer)
            await db.flush()
        await db.commit()
    await owner_engine.dispose()
    ids = [d.id for d in world.documents]
    decisions = granted = 0
    for user in (u.id for u in world.users):
        for permission in DOCUMENT_PERMISSIONS:
            wanted = world.allowed(user, permission)
            function = {r["id"] for r in await owner.fetch(
                "SELECT id FROM unnest($1::uuid[]) id WHERE has_document_permission($2, id, $3)",
                ids, user, permission)}
            async with database.system_session() as db:
                expression = set(await db.scalars(accessible_document_ids(user, permission)))
            async with database.AsyncSessionLocal() as db:
                await database.bind_user(db, user)
                under_rls = set(await db.scalars(accessible_document_ids(user, permission)))
            assert wanted == function == expression == under_rls, (user, permission)
            decisions += len(ids)
            granted += len(wanted)
    check(f"SQL function, SQLAlchemy expression, RLS and plain Python agree on {decisions} decisions "
          f"({granted} allowed)", 0 < granted < decisions)

    for connection in (owner, *connections.values()):
        await connection.close()
    await client.aclose()


async def main(owner_url: str, tmp: str) -> None:
    import asyncpg

    await check_migrations(owner_url, tmp)
    passwords = {role: secrets.token_hex(24) for role in ("documind_ai", "documind_system", "documind_api")}
    owner = await asyncpg.connect(owner_url)
    for role, password in passwords.items():
        await owner.execute(f"ALTER ROLE {role} PASSWORD '{password}'")
    await owner.close()

    from app.core.signing_key import generate_private_key

    base = owner_url.replace("postgresql://", "postgresql+asyncpg://")
    os.environ.update({
        "DOCUMIND_MODE": "private",
        "JWT_PRIVATE_KEY": generate_private_key(),
        "INTERNAL_SERVICE_KEY": secrets.token_hex(32),
        "DATABASE_URL": re.sub(r"//.*?@", f"//documind_ai:{passwords['documind_ai']}@", base),
        "SYSTEM_DATABASE_URL": re.sub(r"//.*?@", f"//documind_system:{passwords['documind_system']}@", base),
        "STORAGE_BACKEND": "local",
        "LOCAL_UPLOAD_DIR": str(Path(tmp) / "uploads"),
        "REDIS_URL": "",
        "ENVIRONMENT": "test",
        "PRIVATE_EMBEDDING_PROVIDER": "none",
        "MAX_DOCUMENTS_PER_USER": "0",
        "MAX_QUERIES_PER_DAY": "0",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    })
    from app.main import app

    async with app.router.lifespan_context(app):
        await check_application(owner_url, passwords)


if __name__ == "__main__":
    name = "documind-access-" + secrets.token_hex(4)
    password = secrets.token_hex(24)
    container = None
    started = time.monotonic()
    # A developer's shell may export cloud settings, which private mode refuses.
    for variable in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "SENTRY_DSN",
                     "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY"):
        os.environ[variable] = ""
    try:
        container = subprocess.check_output(
            ["docker", "run", "--rm", "-d", "--name", name, "-e", "POSTGRES_USER=documind_owner", "-e",
             "POSTGRES_PASSWORD=" + password, "-e", "POSTGRES_DB=documind", "-p", "127.0.0.1::5432",
             "pgvector/pgvector:pg16"], text=True).strip()
        port = subprocess.check_output(["docker", "port", name, "5432"], text=True).strip().rsplit(":", 1)[1]
        for _ in range(120):
            # Over TCP, because the image restarts once after its socket-only initialization.
            if subprocess.run(["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "documind_owner"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        with tempfile.TemporaryDirectory(prefix="documind-access-") as tmp:
            os.chdir(tmp)
            sys.path.insert(0, str(ROOT / "backend"))
            asyncio.run(main(f"postgresql://documind_owner:{password}@127.0.0.1:{port}/documind", tmp))
        print(f"\n{passed} checks passed in {time.monotonic() - started:.0f} s")
    finally:
        if container:
            subprocess.run(["docker", "stop", name], stdout=subprocess.DEVNULL, check=False)
