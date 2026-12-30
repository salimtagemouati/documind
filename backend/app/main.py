"""
DocuMind FastAPI Application — main entrypoint.

Responsibilities:
- Register all routers
- Configure CORS, rate limiting, error handlers
- Lifespan hooks (database initialization and Redis connectivity)
- Health check endpoint
"""
import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIASGIMiddleware, SlowAPIMiddleware

from app.api.routes import analytics, auth, documents, query, system, ws
from app.core.config import get_settings
from app.core.internal_auth import InternalAuthMiddleware
from app.core.limiter import limiter
from app.core.logging import configure_logging, get_logger
from app.db.database import (
    check_database_health,
    check_schema_health,
    close_db,
    init_db,
    retry_database_connection,
)
from app.services import audit

settings = get_settings()
configure_logging()
logger = get_logger(__name__)


# ─── Sentry (error tracking in production) ───────────────────────────────────
if settings.SENTRY_DSN and not settings.is_private:
    import sentry_sdk

    sentry_sdk.init(dsn=settings.SENTRY_DSN, traces_sample_rate=0.2)


# ─── Lifespan ────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("startup", app=settings.APP_NAME, env=settings.ENVIRONMENT)
    retry_task: asyncio.Task | None = None
    database_connected = await init_db()
    if database_connected:
        await audit.record_provider_change()
    else:
        async def reconnect():
            await retry_database_connection()
            await audit.record_provider_change()

        retry_task = asyncio.create_task(reconnect())

    vector_engine = "sqlite-lexical" if settings.DATABASE_URL.startswith("sqlite") else "pgvector"
    logger.info("vector_store_active", engine=vector_engine, table="document_chunks")

    worker = asyncio.create_task(documents.recovery_loop())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        if retry_task is not None:
            retry_task.cancel()
            with suppress(asyncio.CancelledError):
                await retry_task
        await close_db()
        logger.info("shutdown")


# ─── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="DocuMind API",
    description="AI-powered document intelligence platform. RAG, entity extraction, summarization.",
    version=settings.APP_VERSION,
    docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/api/redoc" if settings.ENVIRONMENT != "production" else None,
    lifespan=lifespan,
)

# ─── Middleware ───────────────────────────────────────────────────────────────
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
# The default middleware hides a closed connection from the route, so a local model would keep running.
app.add_middleware(SlowAPIASGIMiddleware if settings.is_private else SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Added last, so it runs first. It does nothing outside private mode.
app.add_middleware(InternalAuthMiddleware)


# ─── Global error handlers ────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error_type=type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred. Our team has been notified."},
    )


# ─── Routes ───────────────────────────────────────────────────────────────────
API_PREFIX = "/api/v1"

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(query.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(ws.router, prefix=API_PREFIX)
app.include_router(system.router, prefix=API_PREFIX)


# ─── Health check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
async def health():
    """Dependency health used by local diagnostics and uptime monitors."""
    if not await check_database_health():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "db": "unreachable"},
        )
    return {"status": "healthy", "db": "connected"}


@app.get("/ready", tags=["Health"])
async def ready():
    """Cloud Run readiness probe; traffic is accepted only with a working DB."""
    database_health = await health()
    if isinstance(database_health, JSONResponse):
        return database_health
    if settings.ENVIRONMENT == "production" and not await check_schema_health():
        return JSONResponse(status_code=503, content={"status": "degraded", "schema": "unavailable"})
    if settings.ENVIRONMENT == "production" and settings.REDIS_URL:
        from app.services.cache_service import get_redis
        try:
            cache = await get_redis()
            if cache is None or not await asyncio.wait_for(cache.ping(), timeout=3):
                raise ConnectionError("Shared cache unavailable")
        except Exception:
            return JSONResponse(status_code=503, content={"status": "degraded", "cache": "unreachable"})
    return database_health


async def root():
    return {
        "name": settings.APP_NAME,
        "docs": "/api/docs",
        "health": "/health",
    }


if settings.FRONTEND_DIST_DIR:
    from app.core.spa import SPAStaticFiles

    frontend_dir = Path(settings.FRONTEND_DIST_DIR).resolve()
    if not (frontend_dir / "index.html").is_file():
        raise RuntimeError("FRONTEND_DIST_DIR must contain a built index.html")
    app.mount("/", SPAStaticFiles(directory=frontend_dir, html=True), name="frontend")
else:
    app.get("/", tags=["Root"])(root)
