"""Async database lifecycle, availability state, and Supabase clients."""
import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from supabase import Client

settings = get_settings()
logger = get_logger(__name__)


def create_client(*args, **kwargs) -> "Client":
    """Imported here because only hosted storage needs the Supabase packages."""
    from supabase import create_client as create
    return create(*args, **kwargs)


def validate_database_url(database_url: str) -> None:
    """Reject obvious template hosts before DNS resolution or connection attempts."""
    try:
        parsed = make_url(database_url)
    except Exception as exc:
        raise ValueError(
            "DATABASE_URL is not configured; see docs/LOCAL_DEV.md"
        ) from exc

    if parsed.drivername.startswith("sqlite"):
        return

    host = (parsed.host or "").lower()
    placeholder_parts = ("your-project", "replace_me", "replace-me", "example")
    if not host or host == "host" or host.endswith(".invalid") or any(
        part in host for part in placeholder_parts
    ):
        raise ValueError("DATABASE_URL is not configured; see docs/LOCAL_DEV.md")


def _engine_kwargs(database_url: str) -> dict:
    parsed = make_url(database_url)
    kwargs: dict = {
        "pool_recycle": 1800,
        "pool_pre_ping": True,
        "echo": settings.DEBUG,
    }
    if not parsed.drivername.startswith("sqlite"):
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        if parsed.port == 6543:
            kwargs["connect_args"] = {
                "statement_cache_size": 0,
                "prepared_statement_cache_size": 0,
            }
    return kwargs

engine = create_async_engine(
    settings.DATABASE_URL,
    **_engine_kwargs(settings.DATABASE_URL),
)


class RequestSession(Session):
    """Session that repeats its user's identity at the start of every transaction."""


_SET_USER = text("SELECT set_config('app.user_id', :user_id, true)")


@event.listens_for(RequestSession, "after_begin")
def _apply_identity(session, _transaction, connection):
    # The setting is transaction-local: it disappears at commit or rollback, so a pooled
    # connection cannot carry it further, and each new transaction has to set it again.
    user_id = session.info.get("user_id")
    if user_id is not None:
        connection.execute(_SET_USER, {"user_id": user_id})


async def bind_user(db: AsyncSession, user_id: UUID) -> None:
    """In private mode, make PostgreSQL row-level security evaluate this session as the user."""
    if not settings.is_private:
        return
    if db.info.setdefault("user_id", str(user_id)) != str(user_id):
        raise RuntimeError("A request session cannot change user")
    if db.in_transaction():
        await db.execute(_SET_USER, {"user_id": str(user_id)})


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    sync_session_class=RequestSession,
    expire_on_commit=False,      # Keep objects usable after commit
    autoflush=False,
)

# Sign-in, ingestion, reindexing and cross-user cleanup have no user to act as.
system_engine = create_async_engine(
    settings.SYSTEM_DATABASE_URL, **_engine_kwargs(settings.SYSTEM_DATABASE_URL),
) if settings.is_private else None
_system_sessions = async_sessionmaker(system_engine, expire_on_commit=False, autoflush=False)


@asynccontextmanager
async def system_session() -> AsyncGenerator[AsyncSession, None]:
    """Session that bypasses row-level security in private mode; the normal session otherwise.

    The caller commits, and must check permissions itself when acting for a user.
    """
    async with (_system_sessions if settings.is_private else AsyncSessionLocal)() as session:
        yield session


_database_available = False
_database_error_type: str | None = None


def set_database_status(available: bool, *, error_type: str | None = None) -> None:
    global _database_available, _database_error_type
    _database_available = available
    _database_error_type = None if available else error_type


def is_database_available() -> bool:
    return _database_available


def database_retry_delays() -> Generator[int, None, None]:
    """Five bounded exponential delays, followed by 30-second recovery probes."""
    yield from (1, 2, 4, 8, 16)
    while True:
        yield 30


@asynccontextmanager
async def _request_scope(session: AsyncSession) -> AsyncGenerator[AsyncSession, None]:
    """Commit on success, roll back on failure, and map database errors to responses."""
    try:
        yield session
        await session.commit()
    except HTTPException:
        await session.rollback()
        raise
    except IntegrityError:
        # A constraint conflict (for example two requests creating the same row) says
        # nothing about connectivity, so it must not mark the database unavailable.
        await session.rollback()
        logger.warning("database_integrity_conflict")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The request conflicted with a concurrent change. Please retry.",
        ) from None
    except (SQLAlchemyError, OSError) as exc:
        await session.rollback()
        set_database_status(False, error_type=type(exc).__name__)
        logger.warning("database_request_failed", error_type=type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please retry shortly.",
        ) from None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields an async DB session and ensures cleanup."""
    if not is_database_available():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please retry shortly.",
        )
    async with AsyncSessionLocal() as session, _request_scope(session):
        yield session


async def get_system_db(db: AsyncSession = Depends(get_db)) -> AsyncGenerator[AsyncSession, None]:
    """Session for sign-in and system-wide counts. The request session itself outside private mode."""
    if not settings.is_private:
        yield db
        return
    async with system_session() as session, _request_scope(session):
        yield session


# ─── Supabase client ─────────────────────────────────────────────────────────
# Two clients: anon (user-facing) and service (admin bypass RLS)
_supabase_client: "Client | None" = None
_supabase_admin: "Client | None" = None


def _refuse_supabase_in_private_mode() -> None:
    if settings.is_private:
        raise RuntimeError("Supabase is not available in private mode")


def get_supabase() -> "Client":
    global _supabase_client
    _refuse_supabase_in_private_mode()
    if _supabase_client is None:
        _supabase_client = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_ANON_KEY,
        )
    return _supabase_client


def get_supabase_admin() -> "Client":
    """Service role client — bypasses RLS. Use only in trusted server code."""
    global _supabase_admin
    _refuse_supabase_in_private_mode()
    if _supabase_admin is None:
        _supabase_admin = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_KEY,
        )
    return _supabase_admin


# ─── Startup/shutdown hooks ──────────────────────────────────────────────────
def _create_sqlite_schema(connection) -> None:
    from app.models.models import Base

    Base.metadata.create_all(connection)
    # create_all never alters a table, so a database file from before organizations needs this.
    if "organization_id" not in {column["name"] for column in inspect(connection).get_columns("documents")}:
        connection.execute(text(
            "ALTER TABLE documents ADD COLUMN organization_id VARCHAR(36) REFERENCES organizations(id)"
        ))


async def _probe_system_engine() -> None:
    if system_engine is not None:
        async with system_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))


async def init_db(*, db_engine=None, database_url: str | None = None) -> bool:
    """Initialize SQLite tables or verify the configured PostgreSQL connection."""
    active_engine = db_engine or engine
    active_url = database_url or settings.DATABASE_URL
    try:
        validate_database_url(active_url)
        parsed = make_url(active_url)
        if parsed.drivername.startswith("sqlite"):
            async with active_engine.begin() as connection:
                await connection.run_sync(_create_sqlite_schema)

        async with active_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        await _probe_system_engine()

        set_database_status(True)
        logger.info(
            "database_connected",
            driver=parsed.drivername,
            host=parsed.host or "local",
        )
        return True
    except ValueError as exc:
        set_database_status(False, error_type="configuration")
        logger.error("database_configuration_invalid", reason=str(exc))
    except Exception as exc:
        set_database_status(False, error_type=type(exc).__name__)
        logger.error("database_connection_failed", error_type=type(exc).__name__)
    return False


async def check_database_health() -> bool:
    """Probe the primary engine and refresh availability state."""
    try:
        validate_database_url(settings.DATABASE_URL)
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        await _probe_system_engine()
        set_database_status(True)
        return True
    except Exception as exc:
        set_database_status(False, error_type=type(exc).__name__)
        return False


async def retry_database_connection(stop_event: asyncio.Event | None = None) -> None:
    """Retry a failed startup without preventing the API process from serving probes."""
    for delay_seconds in database_retry_delays():
        if stop_event is None:
            await asyncio.sleep(delay_seconds)
        else:
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=delay_seconds)
            if stop_event.is_set():
                return

        if await init_db():
            logger.info("database_reconnected")
            return


async def close_db() -> None:
    """Called at app shutdown — disposes the connection pool cleanly."""
    await engine.dispose()
    if system_engine is not None:
        await system_engine.dispose()
    logger.info("database_pool_closed")


async def check_schema_health() -> bool:
    """Check the columns used by the API without reading user rows."""
    from app.models.models import Document, DocumentChunk, IngestionJob, QueryHistory, RefreshSession, User
    try:
        # The request role cannot read every column, such as password hashes.
        async with (system_engine or engine).connect() as connection:
            for model in (User, Document, DocumentChunk, IngestionJob, QueryHistory, RefreshSession):
                await connection.execute(select(model).limit(0))
        return True
    except Exception as exc:
        logger.warning("database_schema_unavailable", error_type=type(exc).__name__)
        return False
