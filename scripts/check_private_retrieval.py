"""Private-mode retrieval against a disposable PostgreSQL. Requires a local Docker daemon.

The embedding runtime is a stub on 127.0.0.1 that speaks LM Studio's HTTP API and returns
deterministic vectors, so this checks indexing, access and fusion, not the quality of a model.

    backend/.venv/bin/python scripts/check_private_retrieval.py
    backend/.venv/bin/python scripts/check_private_retrieval.py --export-dev DIR [--runtime URL --model NAME]

--export-dev instead writes pagegold runs of this pipeline on the v2 development split: keyword
search alone, and with --runtime (a real LM Studio address) also embeddings and their fusion.
"""
import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST, SECOND = "text-embedding-qwen3-embedding-0.6b", "text-embedding-other"
SIZES = {FIRST: 256, SECOND: 384}
CONCEPTS = [("rent", "loyer"), ("deposit", "depot", "dépôt", "garantie"), ("notice", "préavis", "preavis"),
            ("dog", "dogs", "chien", "chiens"), ("late", "retard"), ("month", "months", "mois"),
            ("tenant", "locataire"), ("monthly", "mensuel"), ("allowed", "autorisés", "autorises")]


class Runtime(ThreadingHTTPServer):
    """Stub of LM Studio. A word and its translation share a vector; each model has its own space."""
    hold_after = float("inf")  # Requests wait for `released` once this many texts were embedded.
    down = False
    unstable = False

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.texts = []  # (model, text) of every embedding request
        self.released = threading.Event()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def vector(self, model, text):
        size = SIZES[model]
        vector = [0.0] * size
        for word in re.findall(r"\w+", text.lower().split("query:")[-1]):
            word = next((group[0] for group in CONCEPTS if word in group), word)
            salt = secrets.token_hex(4) if self.unstable else ""
            digest = hashlib.sha256(f"{model}{salt}{word}".encode()).digest()
            vector[int.from_bytes(digest[4:8]) % size] += 1 if digest[1] % 2 else -1
            vector[int.from_bytes(digest[8:12]) % size] += 0.5
        return vector


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.server.down:
            return self.reply({}, 503)
        kinds = [{"id": name, "type": "embeddings"} for name in SIZES] + [{"id": "chat", "type": "llm"}]
        self.reply({"data": kinds if "v0" in self.path else [{"id": kind["id"]} for kind in kinds]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.server.down:
            return self.reply({}, 503)
        if len(self.server.texts) >= self.server.hold_after:
            self.server.released.wait()
        self.server.texts += [(body["model"], text) for text in body["input"]]
        self.reply({"model": body["model"], "data": [
            {"index": i, "embedding": self.server.vector(body["model"], text)}
            for i, text in enumerate(body["input"])]})


def passed(message):
    print("PASS:", message, flush=True)


async def bootstrap():
    """Schema and migrations as the private stack applies them. Returns whether the restricted role exists."""
    from app.db import database
    from sqlalchemy import text

    async with database.system_engine.begin() as conn:
        raw = (await conn.get_raw_connection()).driver_connection
        exists = "SELECT 1 FROM pg_roles WHERE rolname = "
        for role in ("anon", "authenticated"):
            if not await raw.fetchval(f"{exists}'{role}'"):
                await raw.execute(f"CREATE ROLE {role}")
        await raw.execute("CREATE SCHEMA IF NOT EXISTS auth; CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid "
                          "LANGUAGE sql STABLE AS $$SELECT nullif(current_setting('app.user_id', true), '')::uuid$$;")
        await raw.execute((ROOT / "scripts/001_init_schema.sql").read_text())
        for migration in sorted((ROOT / "backend/migrations").glob("*.sql")):
            await raw.execute(migration.read_text())
        restricted = bool(await conn.scalar(text(f"{exists}'documind_ai'")))
    return restricted


async def check(runtime, port, env):
    from app.cli import reindex
    from app.db import database
    from app.models.models import (
        ChunkEmbedding,
        Document,
        DocumentChunk,
        DocumentPermission,
        EmbeddingIndex,
        Organization,
        OrganizationMembership,
        User,
    )
    from app.services import embeddings, lexical_search
    from app.services import rag_service as rag
    from app.services.authorization import accessible_document_ids
    from app.services.embeddings import client, indexes
    from app.services.providers import base
    from sqlalchemy import func, literal, select, text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    settings = client.settings
    client.RECENT_SECONDS = 0
    base.RETRY_DELAY_SECONDS = 0.01
    admin = async_sessionmaker(database.system_engine, expire_on_commit=False)  # Fixtures only.
    engines = [database.engine, database.system_engine]
    if await bootstrap():
        password = secrets.token_hex(16)
        urls = {}
        async with database.system_engine.begin() as conn:
            for role in ("documind_ai", "documind_system"):
                await conn.execute(text(f"ALTER ROLE {role} LOGIN PASSWORD '{password}'"))
                urls[role] = f"postgresql+asyncpg://{role}:{password}@127.0.0.1:{port}/postgres"
                engines.append(create_async_engine(urls[role]))
        database.AsyncSessionLocal.configure(bind=engines[2])
        database._system_sessions.configure(bind=engines[3])
        env = {**env, "DATABASE_URL": urls["documind_ai"], "SYSTEM_DATABASE_URL": urls["documind_system"]}
        print("Questions run as documind_ai under row-level security, indexing as documind_system")
    else:
        print("NOTE: migration 009 is absent, so everything runs as the owner and only SQL filters are checked")

    async def add_user(name):
        async with admin() as db:
            user = User(email=f"{name}@example.com", hashed_password="unused")
            db.add(user)
            await db.commit()
            return user.id

    async def upload(owner, *passages, organization=None):
        chunks = [{"content": content, "chunk_index": i, "token_count": len(content.split()), "page_number": i + 1}
                  for i, content in enumerate(passages)]
        async with admin() as db:
            doc = Document(user_id=owner, organization_id=organization, filename="f", original_filename="f.pdf",
                           file_type="pdf", file_size_bytes=1, storage_path="unused", status="ready")
            db.add(doc)
            await db.commit()
        async with database.system_session() as db:
            await rag.build_document_index(db, doc.id, chunks)
            return doc.id

    async def ask(user, documents, question, **options):
        async with database.AsyncSessionLocal() as db:
            await database.bind_user(db, user)
            return await rag.retrieve_similar_chunks(db, documents, user, question, **options)

    async def all_indexes():
        async with database.system_session() as db:
            rows = (await db.execute(
                select(EmbeddingIndex.index_version, EmbeddingIndex.status, EmbeddingIndex.dimensions,
                       func.count(ChunkEmbedding.chunk_id))
                .outerjoin(ChunkEmbedding, ChunkEmbedding.index_id == EmbeddingIndex.id)
                .group_by(EmbeddingIndex.id).order_by(EmbeddingIndex.index_version))).all()
            return [tuple(row) for row in rows]

    def command(*arguments):
        # Not from backend/, where a developer's own .env would be read.
        return subprocess.Popen([sys.executable, "-m", "app.cli.reindex", *arguments],
                                env={**env, "PYTHONPATH": str(ROOT / "backend"), "PRIVATE_EMBEDDING_MODEL":
                                     settings.PRIVATE_EMBEDDING_MODEL},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    async def finish(process):
        output, _ = await asyncio.to_thread(process.communicate, timeout=60)
        return process.returncode, output

    # ── Normalization ────────────────────────────────────────────────────────
    async with database.system_session() as db:
        for source, expected in {
            "L'employé s’engage à payer 1 234 567,89 €": "employe engage a payer 1 234 1234 567 1234567.89",
            "12.03.2026, 12/03/2026 et 2026-03-12": "12 3 2026 12 3 2026 et 2026 3 12",
            "$1,200.00 = 1200 = 1.200": "1200 1200 1200",
            "non-con-\ncurrence, état d'accord n° HB-2027/014": "non concurrence etat accord n hb 2027 014",
            "4,5 % and 4.5%": "4.5 and 4.5",
            "œuvre, Tenant's clause 3.2.1.": "oeuvre tenant s clause 3.2.1",
        }.items():
            found = await db.scalar(select(lexical_search.normalized(literal(source))))
            assert " ".join(found.split()) == expected, (source, found)
    passed("accents, elisions, hyphenation, contract numbers, dates and amounts are normalized alike")

    # ── First index ──────────────────────────────────────────────────────────
    settings.PRIVATE_EMBEDDING_MODEL = FIRST
    assert (await embeddings.status())["detail"].startswith("No index yet")
    owner, outsider = await add_user("owner"), await add_user("outsider")
    lease = ("The monthly rent is $1,200.00 and falls due on 12 March 2026.",
             "The tenant pays a security deposit of 3 months.", "Either party may end contract HB-2027/014.")
    rules = ("Le loyer mensuel est de 1 200,00 € par mois.", "Les chiens ne sont pas autorisés dans l'immeuble.")
    english, french = await asyncio.gather(upload(owner, *lease), upload(owner, *rules))
    assert await all_indexes() == [(1, "active", SIZES[FIRST], 5)], await all_indexes()
    status = await embeddings.status()
    assert status["available"] and status["dimensions"] == SIZES[FIRST] and status["stale_documents"] == 0, status
    passed("two simultaneous first uploads created one active index with measured dimensions")

    # ── Languages ────────────────────────────────────────────────────────────
    for documents, question, page in (
        ([english], "Quel dépôt de garantie le locataire verse-t-il ?", 2), ([french], "Are dogs allowed?", 2),
        ([english], "Quand le loyer de 1 200 € est-il dû en mars ?", 1), ([french], "loyer de l’IMMEUBLE, 1200 €", 1),
        ([english], "hb-2027/014", 3), ([english, french], "chien", 2),
    ):
        rows = await ask(owner, documents, question)
        assert rows[0]["page_number"] == page and rows[0]["retrieval_mode"] == "hybrid", (question, rows)
        assert rows[0]["vector_rank"] is not None and rows[0]["retrieval_reason"] is None
    asked = [text_ for _, text_ in runtime.texts if text_.startswith("Instruct:")]
    assert len(asked) == 6 and all(text_.count("Query:") == 1 for text_ in asked)
    assert not any(text_.startswith("Instruct:") for text_ in (*lease, *rules))
    passed("French questions over English text and the reverse, amounts, months and contract numbers")

    # ── Access ───────────────────────────────────────────────────────────────
    reader = await add_user("reader")
    async with admin() as db:
        organization = Organization(name="Fictional Org")
        db.add(organization)
        await db.flush()
        db.add_all([OrganizationMembership(organization_id=organization.id, user_id=user, role=role)
                    for user, role in ((owner, "owner"), (reader, "member"), (outsider, "admin"))])
        await db.commit()
    shared = await upload(owner, "The secret deposit code is 4711.", organization=organization.id)
    hidden = await upload(owner, "The other secret deposit code is 4712.", organization=organization.id)

    async def candidates(user, documents):
        """Every row either candidate statement can produce, with limits that cut nothing."""
        original, rag.PRIVATE_CANDIDATES = rag.PRIVATE_CANDIDATES, 10_000
        try:
            rows = await ask(user, documents, "secret deposit code 4711 4712", top_k=10_000)
        finally:
            rag.PRIVATE_CANDIDATES = original
        async with database.AsyncSessionLocal() as db:
            await database.bind_user(db, user)
            permitted = accessible_document_ids(user, "query")
            statement = lexical_search.bm25("secret deposit code", documents, permitted, 10_000)
            ids = {str(row.id) for row in await db.execute(statement)}
        assert ids <= {row["chunk_id"] for row in rows}
        return {row["document_id"] for row in rows}

    everything = [english, french, shared, hidden]
    assert await candidates(owner, everything) == set(everything)
    for user in (outsider, reader):
        assert await candidates(user, everything) == set()
    async with admin() as db:
        db.add(DocumentPermission(document_id=shared, grantee_user_id=reader, permission="read"))
        await db.commit()
    assert await candidates(reader, everything) == set(), "read must not allow questions"
    async with admin() as db:
        db.add(DocumentPermission(document_id=shared, grantee_user_id=reader, permission="query"))
        await db.commit()
    assert await candidates(reader, everything) == {shared}
    alone, among = await ask(reader, [shared], "deposit code"), await ask(reader, everything, "deposit code")
    assert alone == among, "unauthorized passages must not influence scores"
    passed("unauthorized chunks are never candidates and do not change the ranking of permitted ones")

    # ── Idempotence ──────────────────────────────────────────────────────────
    before, count = await all_indexes(), len(runtime.texts)
    code, output = await finish(command())
    assert code == 0 and "active and complete" in output, output
    assert await all_indexes() == before and len(runtime.texts) == count + 1  # Only the dimension check.
    passed("reindexing an up-to-date index changes nothing")

    # ── Model change ─────────────────────────────────────────────────────────
    settings.PRIVATE_EMBEDDING_MODEL = SECOND
    count = len(runtime.texts)
    rows = await ask(owner, [english], "What is the security deposit?")
    assert rows[0]["page_number"] == 2 and {row["retrieval_mode"] for row in rows} == {"lexical"}, rows
    assert "was built with" in rows[0]["retrieval_reason"] and all(row["vector_rank"] is None for row in rows)
    assert len(runtime.texts) == count, "a mismatched model must not be asked for a question vector"
    status = await embeddings.status()
    assert not status["available"] and status["stale_documents"] == 4 and "keyword search only" in status["detail"]
    passed("a model change is reported as stale and uses keyword search alone")

    # ── Interruption and resume ──────────────────────────────────────────────
    filler = await upload(owner, *(f"Filler passage number {i} about storage rack {i * 7}." for i in range(200)))
    total = 207
    assert await all_indexes() == [(1, "active", SIZES[FIRST], total)], await all_indexes()
    # Hold the rebuild halfway, so it is still running when the second command starts, however slow the machine.
    runtime.hold_after = len(runtime.texts) + 64
    process = command()
    while not any(status == "building" and done >= 32 for _, status, _, done in await all_indexes()):
        assert process.poll() is None, process.communicate()[0]
        await asyncio.sleep(0.05)
    code, output = await finish(command())
    assert code == 1 and "Another reindex command is running" in output, output
    process.send_signal(signal.SIGKILL)
    process.communicate()
    runtime.hold_after = float("inf")
    runtime.released.set()
    interrupted = await all_indexes()
    partial = interrupted[1][3]
    assert interrupted[0][1] == "active" and interrupted[1][:3] == (2, "building", SIZES[SECOND]) and partial < total
    code, output = await finish(command("--status"))
    assert code == 0 and f"{partial}/{total} passages" in output, output
    settings.PRIVATE_EMBEDDING_MODEL = FIRST
    rows = await ask(owner, [english], "Quel dépôt ?")
    assert rows[0]["retrieval_mode"] == "hybrid" and rows[0]["page_number"] == 2, rows
    settings.PRIVATE_EMBEDDING_MODEL = SECOND
    passed(f"a killed rebuild left the old index serving and kept {partial}/{total} passages, readable with --status")

    during = await upload(owner, "Parking spaces cost 90 per month.")
    assert [row[3] for row in await all_indexes()] == [total + 1, partial + 1]
    passed("an upload during a rebuild is added to the active and the building index")

    runtime.texts.clear()
    code, output = await finish(command())
    assert code == 0 and "Continuing index 2" in output, output
    embedded = len(runtime.texts) - 1 - reindex.SAMPLE
    assert embedded == total - partial, (embedded, total, partial)
    assert await all_indexes() == [(1, "retired", SIZES[FIRST], total + 1), (2, "active", SIZES[SECOND], total + 1)]
    rows = await ask(owner, [english], "Quel dépôt ?")
    assert rows[0]["retrieval_mode"] == "hybrid" and rows[0]["page_number"] == 2, rows
    async with database.system_session() as db:
        mixed = await db.scalar(select(func.count()).select_from(ChunkEmbedding).join(EmbeddingIndex)
                                .where(func.vector_dims(ChunkEmbedding.embedding) != EmbeddingIndex.dimensions))
        events = await db.scalar(text("SELECT count(*) FROM audit_events WHERE action = 'index.rebuild'"))
    assert mixed == 0 and events == 1
    passed("the resumed rebuild embedded only the missing passages, was verified and replaced the old index")

    # ── A gap prevents activation; a bad model fails verification ────────────
    async with database.system_session() as db:
        third = await indexes.new_index(db, client.EmbeddingModel("lmstudio", FIRST), SIZES[FIRST], "building")
        await db.commit()
        assert await reindex._activate(db, third) is None
        await db.delete(third)
        await db.commit()
    runtime.unstable = True
    code, output = await finish(command("--rebuild"))
    runtime.unstable = False
    assert code == 1 and "does not find itself" in output, output
    assert [row[1] for row in await all_indexes()] == ["retired", "active", "failed"]
    passed("incomplete and unverifiable indexes are never activated")

    # ── Runtime stopped ──────────────────────────────────────────────────────
    runtime.down = True
    rows = await ask(owner, [english], "security deposit")
    assert rows[0]["page_number"] == 2 and rows[0]["retrieval_mode"] == "lexical", rows
    assert "503" in rows[0]["retrieval_reason"]
    try:
        await upload(owner, "Not indexed.")
        raise AssertionError("an upload must fail visibly when it cannot be embedded")
    except embeddings.EmbeddingUnavailable:
        pass
    assert not (await embeddings.status())["available"]
    runtime.down = False
    passed("with the runtime stopped, questions use keywords and uploads fail visibly")

    # ── Rollback and prune ───────────────────────────────────────────────────
    async with admin() as db:
        db.add(chunk := DocumentChunk(document_id=during, chunk_index=1, content="Added later.", token_count=2))
        await db.commit()
    code, output = await finish(command("--rollback"))
    assert code == 0 and "Index 1 is active again" in output and f"PRIVATE_EMBEDDING_MODEL={FIRST}" in output, output
    assert [row[1] for row in await all_indexes()] == ["active", "retired", "failed"]
    async with database.system_session() as db:
        assert await db.get(ChunkEmbedding, (await db.scalar(
            select(EmbeddingIndex.id).where(EmbeddingIndex.index_version == 1)), chunk.id)), "rollback must fill gaps"
    assert (await ask(owner, [english], "deposit"))[0]["retrieval_mode"] == "lexical"
    settings.PRIVATE_EMBEDDING_MODEL = FIRST
    assert (await ask(owner, [english], "Quel dépôt ?"))[0]["retrieval_mode"] == "hybrid"
    passed("rollback completed and reactivated the previous index")
    runtime.down = True
    code, output = await finish(command("--rollback"))
    assert code == 0 and "Index 2 is active again" in output and "1 passages are not in it" in output, output
    runtime.down = False
    code, output = await finish(command("--rollback"))
    assert code == 0 and "Index 1 is active again" in output, output
    passed("rollback also works while the runtime is stopped, and reports what the index lacks")
    code, output = await finish(command("--prune"))
    assert code == 0 and "Deleted 2 indexes: 2, 3" in output, output
    assert [row[:2] for row in await all_indexes()] == [(1, "active")]
    async with admin() as db:
        await db.delete(await db.get(Document, filler))
        await db.commit()
    assert (await all_indexes())[0][3] == 9
    passed("prune removed only indexes out of service; deleting a document removed its vectors")
    for engine in engines:
        await engine.dispose()


async def export_run(target, real, path, split):
    """The application's private pipeline on one split. ``main`` guards the held-out ones."""
    sys.path.insert(0, str(ROOT / "eval"))
    from app.db import database
    from app.models.models import Document, EmbeddingIndex, User
    from app.services import rag_service as rag
    from app.services.ai_service import _select_balanced_chunks
    from app.services.document_processor import chunk_text
    from pagegold.data import load_dataset
    from sqlalchemy import select

    await bootstrap()
    dataset = load_dataset(path)
    view = dataset.public_view(split)
    ids = {}
    async with database.system_session() as db:
        user = User(email="evaluation@example.com", hashed_password="unused")
        db.add(user)
        await db.flush()
        for source in view["documents"]:
            doc = Document(user_id=user.id, filename="f", original_filename=source["title"], file_type="pdf",
                           file_size_bytes=1, storage_path="unused", status="ready")
            db.add(doc)
            await db.flush()
            chunks = chunk_text("\f".join(page["text"] for page in source["pages"]))
            for chunk in chunks:
                chunk["page_number"] = chunk["page_number"] or 1
            await rag.build_document_index(db, doc.id, chunks)
            ids[source["id"]] = doc.id
        index = await db.scalar(select(EmbeddingIndex))
        names = {value: key for key, value in ids.items()}
        rankings, elapsed = {}, 0.0
        for query in view["queries"]:
            documents = [ids[key] for key in query["document_ids"]]
            started = time.perf_counter()
            rows = []
            for document in documents:  # As answer_multi_document_question does.
                rows += await rag.retrieve_similar_chunks(db, document, user.id, query["question"],
                                                          top_k=max(4, 16 // len(documents)))
            elapsed += time.perf_counter() - started
            if len(documents) > 1:
                rows = _select_balanced_chunks(rows, documents, top_k=8)
            assert all(row["retrieval_mode"] == ("hybrid" if real else "lexical") for row in rows)
            rankings[query["id"]] = [{"document_id": names[row["document_id"]], "page": row["page_number"]}
                                     for row in rows[:10]]
    name = "documind-private-hybrid" if real else "documind-private-bm25"
    run = {"dataset_sha256": dataset.sha256, "split": split, "scope": "selected", "run_metadata": {
        "name": name, "retriever": "scripts/check_private_retrieval.py --export-dev",
        "pipeline": "application chunk_text, PostgreSQL bilingual BM25" + (", dense index and RRF" if real else ""),
        "unit": "chunk mapped to its page",
        **({"model": index.model, "dimensions": index.dimensions} if real else {})}, "rankings": rankings}
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{name}.selected.json").write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {name}.selected.json; {elapsed / len(rankings) * 1000:.0f} ms per question")
    await database.engine.dispose()
    await database.system_engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export-dev", type=Path, metavar="DIR")
    parser.add_argument("--dataset", type=Path, default=ROOT / "eval/datasets/v2/dataset.json")
    parser.add_argument("--split", default="dev")
    parser.add_argument("--allow-heldout", action="store_true", help="score a frozen configuration once")
    parser.add_argument("--runtime", help="real LM Studio address, for example http://localhost:1234/v1")
    parser.add_argument("--model", default="")
    args = parser.parse_args()
    if args.split != "dev" and not args.allow_heldout:
        parser.error(f"split '{args.split}' is held out; pass --allow-heldout to score it once")
    dataset = args.dataset.resolve()
    target = args.export_dev and args.export_dev.resolve()
    name, password = "documind-retrieval-" + secrets.token_hex(4), secrets.token_hex(24)
    runtime, container = Runtime(), None
    try:
        container = subprocess.check_output(
            ["docker", "run", "--rm", "-d", "--name", name, "-e", "POSTGRES_PASSWORD=" + password,
             "-p", "127.0.0.1::5432", "pgvector/pgvector:pg16"], text=True).strip()
        port = subprocess.check_output(["docker", "port", name, "5432"], text=True).strip().rsplit(":", 1)[1]
        for _ in range(60):
            # The image restarts once while initializing; only the final server listens on TCP.
            if subprocess.run(["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        sys.path.insert(0, str(ROOT / "backend"))
        from app.core.signing_key import generate_private_key

        url = f"postgresql+asyncpg://postgres:{password}@127.0.0.1:{port}/postgres"
        env = {**{key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "LANG")},
               "DOCUMIND_MODE": "private", "ENVIRONMENT": "test", "JWT_PRIVATE_KEY": generate_private_key(),
               "INTERNAL_SERVICE_KEY": secrets.token_hex(32), "DATABASE_URL": url, "SYSTEM_DATABASE_URL": url,
               "STORAGE_BACKEND": "local", "REDIS_URL": "", "LITELLM_LOCAL_MODEL_COST_MAP": "True",
               "PRIVATE_LLM_PROVIDER": "extractive", "PRIVATE_EMBEDDING_PROVIDER": "lmstudio",
               "PRIVATE_EMBEDDING_MODEL": args.model,
               "LMSTUDIO_API_BASE": args.runtime or f"http://127.0.0.1:{runtime.server_port}/v1"}
        if target and not args.runtime:
            env["PRIVATE_EMBEDDING_PROVIDER"] = "none"
        with tempfile.TemporaryDirectory(prefix="documind-retrieval-") as tmp:
            os.chdir(tmp)
            os.environ.clear()
            os.environ.update(env)
            sys.path.insert(0, str(ROOT / "backend"))
            asyncio.run(export_run(target, bool(args.runtime), dataset, args.split) if target
                        else check(runtime, port, env))
    finally:
        runtime.shutdown()
        if container:
            subprocess.run(["docker", "stop", name], stdout=subprocess.DEVNULL, check=False)


if __name__ == "__main__":
    main()
