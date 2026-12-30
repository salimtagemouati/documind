"""Internal tokens, audit writer, migrations and other private-mode boundaries, without PostgreSQL."""
import base64
import hmac
import json
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.websockets import WebSocketDisconnect

from app.core import internal_auth, tokens
from app.core.internal_auth import InternalAuthMiddleware, correlation_id
from app.core.limiter import exempt_non_demo_request
from app.core.security import create_access_token, create_refresh_token
from app.core.signing_key import generate_private_key, load_private_key, public_key_text
from app.db import database, migrate
from app.main import app as application
from app.models.models import AuditEvent
from app.services import audit

settings = internal_auth.settings
SIGNING_KEY = generate_private_key()
KEY = "internal-key-for-tests-only-" + "x" * 16
USER = str(uuid4())


@pytest.fixture
def private(monkeypatch):
    monkeypatch.setattr(settings, "DOCUMIND_MODE", "private")
    monkeypatch.setattr(settings, "INTERNAL_SERVICE_KEY", KEY)
    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY", SIGNING_KEY)


def internal(subject=USER, key=KEY, age=0, drop=(), **claims):
    now = int(time.time()) - age
    payload = {"iss": "documind-business-api", "aud": "documind-ai-service", "sub": subject, "cid": "request-0001",
               "iat": now, "exp": now + 60, **claims}
    return jwt.encode({k: v for k, v in payload.items() if k not in drop}, key, algorithm="HS256")


@pytest.fixture
def gateway():
    api = FastAPI()
    api.add_middleware(InternalAuthMiddleware)

    @api.get("/health")
    @api.get("/api/v1/documents/")
    @api.post("/api/v1/auth/login")
    async def show():
        return {"cid": correlation_id.get()}

    @api.websocket("/api/v1/ws/documents/x")
    async def socket(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({"cid": correlation_id.get()})
        await websocket.close()

    return TestClient(api)


def get(gateway, token, user=USER, path="/api/v1/documents/", **extra):
    headers = {**({"X-Internal-Token": token} if token else {}),
               **({"Authorization": f"Bearer {create_access_token(user)}"} if user else {}), **extra}
    return gateway.get(path, headers=headers)


# ─── Internal token ──────────────────────────────────────────────────────────
def test_outside_private_mode_the_middleware_does_nothing(gateway):
    response = get(gateway, "nonsense", **{"X-Correlation-ID": "browser-0001"})
    assert response.json() == {"cid": None} and "x-correlation-id" not in response.headers


def test_valid_token_is_accepted_and_carries_the_correlation_id(private, gateway):
    response = get(gateway, internal())
    assert response.json() == {"cid": "request-0001"} and response.headers["x-correlation-id"] == "request-0001"
    assert correlation_id.get() is None


@pytest.mark.parametrize("token", [
    None, "nonsense", internal(key="another-key-" + "x" * 32), internal(age=120), internal(age=-600),
    internal(exp=int(time.time()) + 3600), internal(iss="someone"), internal(aud="someone"), internal(cid="short"),
    internal(cid="line\nbreak-000"), internal(subject=str(uuid4())), internal(subject="anonymous"),
    *(internal(drop=(claim,)) for claim in ("iss", "aud", "sub", "cid", "iat", "exp")),
    jwt.encode({"sub": USER}, None, algorithm="none"),
])
def test_invalid_tokens_are_refused(private, gateway, token):
    response = get(gateway, token, **{"X-Correlation-ID": "browser-0001"})
    assert (response.status_code, response.json()) == (401, {"detail": "Unauthorized"})
    assert response.headers["x-correlation-id"] != "browser-0001"


def test_the_user_token_decides_who_the_internal_token_must_name(private, gateway):
    refresh = create_refresh_token(USER)
    expired = tokens.encode({"sub": USER, "type": "access", "exp": time.time() - 60})
    for token in (refresh, expired, "nonsense"):
        assert get(gateway, internal(), user=None, Authorization=f"Bearer {token}").status_code == 401
    assert get(gateway, internal(), user=None).status_code == 401
    # Without a user there is nobody to impersonate; the route itself then asks for a user token.
    assert get(gateway, internal("anonymous"), user=None).status_code == 200
    login = {"X-Internal-Token": internal("anonymous"), "Authorization": f"Bearer {create_access_token(USER)}"}
    assert gateway.post("/api/v1/auth/login", headers=login).status_code == 200


def user_claims(**changes):
    claims = {"sub": USER, "type": "access", "iat": int(time.time()), "exp": int(time.time()) + 600,
              "iss": tokens.ISSUER, "aud": tokens.AUDIENCE, **changes}
    return {name: value for name, value in claims.items() if value is not None}


def hs256(claims, key: bytes):
    """Signed by hand, because PyJWT refuses to use a public key as an HMAC secret."""
    def part(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=")

    head = part(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()) + b"." + part(json.dumps(claims).encode())
    return (head + b"." + part(hmac.new(key, head, "sha256").digest())).decode()


def test_private_user_tokens_need_the_private_key(private, gateway):
    public = load_private_key(SIGNING_KEY).public_key()
    pem = public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    der = public.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    signed = {name: jwt.encode(user_claims(**changes), load_private_key(key), algorithm="ES256") for name, changes, key in (
        ("valid", {}, SIGNING_KEY), ("another key", {}, generate_private_key()),
        ("no issuer", {"iss": None}, SIGNING_KEY), ("no audience", {"aud": None}, SIGNING_KEY),
        ("internal audience", {"aud": internal_auth.AUDIENCE}, SIGNING_KEY), ("no expiry", {"exp": None}, SIGNING_KEY))}
    assert get(gateway, internal(), user=None, Authorization=f"Bearer {signed.pop('valid')}").status_code == 200
    forged = {**signed, "public key text": hs256(user_claims(), public_key_text(SIGNING_KEY).encode()),
              "public key PEM": hs256(user_claims(), pem), "public key DER": hs256(user_claims(), der),
              "gateway key": hs256(user_claims(), KEY.encode()),
              "demo and cloud key": hs256(user_claims(), settings.SECRET_KEY.encode()),
              "unsigned": jwt.encode(user_claims(), None, algorithm="none")}
    for name, token in forged.items():
        with pytest.raises(jwt.InvalidTokenError):
            tokens.decode(token)
        assert get(gateway, internal(), user=None, Authorization=f"Bearer {token}").status_code == 401, name


def test_other_modes_keep_their_tokens(monkeypatch):
    token = create_access_token(USER, extra={"is_demo": True})
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    assert {"iss", "aud"}.isdisjoint(claims) and tokens.decode(token) == claims
    request = type("Request", (), {"headers": {"authorization": f"Bearer {token}"}})
    assert exempt_non_demo_request(request) is False
    monkeypatch.setattr(settings, "DOCUMIND_MODE", "private")
    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY", SIGNING_KEY)
    assert exempt_non_demo_request(request) is True


def test_repeated_headers_are_refused(private, gateway):
    bearer = ("Authorization", f"Bearer {create_access_token(USER)}")
    other = ("Authorization", f"Bearer {create_access_token(str(uuid4()))}")
    token = ("X-Internal-Token", internal())
    assert gateway.get("/api/v1/documents/", headers=[bearer, token]).status_code == 200
    assert gateway.get("/api/v1/documents/", headers=[bearer, other, token]).status_code == 401
    assert gateway.get("/api/v1/documents/", headers=[bearer, token, token]).status_code == 401


def test_only_exact_probe_paths_are_open(private, gateway):
    assert get(gateway, None, user=None, path="/health").status_code == 200
    for path in ("/health/", "//health", "/health/../api/v1/documents/", "/unknown", "/openapi.json", "/api/docs"):
        assert get(gateway, None, user=None, path=path).status_code == 401, path


def test_the_application_enforces_the_token_on_every_route(private):
    client = TestClient(application)  # Without entering it, so startup does not run.
    paths = set(application.openapi()["paths"]) - {"/health", "/ready"}
    assert len(paths) > 15
    for path in paths | {"/api/docs", "/openapi.json", "/missing"}:
        assert client.get(path, headers={"Authorization": f"Bearer {create_access_token(USER)}"}).status_code == 401


def test_websocket_needs_the_same_user_in_both_tokens(private, gateway):
    def connect(token, query):
        headers = {"X-Internal-Token": token} if token else {}
        with gateway.websocket_connect(f"/api/v1/ws/documents/x?{query}", headers=headers) as socket:
            return socket.receive_json()

    mine, other = (f"token={create_access_token(u)}" for u in (USER, str(uuid4())))
    assert connect(internal(), mine) == {"cid": "request-0001"}
    for token, query in ((None, mine), (internal(), other), (internal(), ""), (internal(age=120), mine),
                         (internal(), f"{mine}&{other}")):
        with pytest.raises(WebSocketDisconnect):
            connect(token, query)


# ─── Audit writer ────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_audit_refuses_content_and_unknown_keys(private, db_session):
    refused = [
        {"question": "x"}, {"filename": "x"}, {"view": "What is the salary?"}, {"view": "x" * 201}, {"view": ["file"]},
        {"error_category": "Could not read a.txt"}, {"resource_type": "a document"},
    ]
    for fields in refused:
        with pytest.raises(ValueError):
            await audit.record(db_session, "document.open", actor=None, **fields)
    with pytest.raises(ValueError):
        await audit.record(db_session, "document.renamed", actor=None)
    assert await db_session.scalar(select(func.count(AuditEvent.id))) == 0

    reset = correlation_id.set("request-0002")
    await audit.record(db_session, "document.open", actor=None, view="file", model="odd model name", permission=None)
    correlation_id.reset(reset)
    event = await db_session.scalar(select(AuditEvent))
    assert (event.detail, event.model, event.correlation_id) == ({"view": "file"}, "odd_model_name", "request-0002")


@pytest.mark.asyncio
async def test_audit_failure_is_reported_and_only_refusals_continue(private, monkeypatch):
    class Broken:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def execute(self, *_):
            raise OperationalError("INSERT", {}, Exception("down"))

        async def scalar(self, *_):
            return None

    lost = []
    monkeypatch.setattr(audit.logger, "error", lambda event, **fields: lost.append((event, fields["action"])))
    monkeypatch.setattr(database, "system_session", Broken)
    with pytest.raises(audit.HTTPException) as failure:
        await audit.record(Broken(), "document.open", actor=None)
    assert failure.value.status_code == 503
    await audit.record_denied(None, uuid4(), "read")
    await audit.record_login_failure(None, "invalid_credentials")
    assert lost == [("audit_write_failed", a) for a in ("document.open", "access.denied", "auth.login")]


# ─── Boundaries ──────────────────────────────────────────────────────────────
def test_supabase_client_is_never_built_in_private_mode(monkeypatch):
    # conftest replaces the module attributes, so the real functions come from the compiled module.
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("database_under_test", database.__file__)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "create_client", lambda *_: pytest.fail("client was constructed"))
    monkeypatch.setattr(settings, "DOCUMIND_MODE", "private")
    for build in (module.get_supabase, module.get_supabase_admin):
        with pytest.raises(RuntimeError, match="private mode"):
            build()


@pytest.mark.asyncio
async def test_database_file_from_before_organizations_is_upgraded(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'old.db'}"
    engine = create_async_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY, user_id VARCHAR(36))"))
        for _ in range(2):
            assert await database.init_db(db_engine=engine, database_url=url)
        async with engine.connect() as connection:
            await connection.execute(text("SELECT organization_id FROM documents"))
    finally:
        await engine.dispose()


def test_migrations_are_ordered_and_complete(tmp_path):
    names = [file.name for file in migrate.migration_files()]
    assert [name[:3] for name in names] == [f"{number:03}" for number in range(len(names))]
    (tmp_path / "002_again.sql").write_text("SELECT 1;")
    with pytest.raises(migrate.MigrationError, match="001_init_schema"):
        migrate.migration_files([tmp_path])
    copy = tmp_path / "001_init_schema.sql"
    copy.write_text("SELECT 1;")
    assert [f.name for f in migrate.migration_files([tmp_path])] == ["001_init_schema.sql", "002_again.sql"]
    with pytest.raises(migrate.MigrationError, match="same name"):
        migrate.migration_files([tmp_path, copy])


def test_migration_runner_needs_an_explicit_database(monkeypatch, capsys):
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    assert migrate.main() == 2
    assert "MIGRATION_DATABASE_URL" in capsys.readouterr().err
