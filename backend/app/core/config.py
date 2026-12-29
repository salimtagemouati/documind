"""
Application configuration — all settings loaded from environment variables.
Never hardcode secrets. Use .env locally, set env vars in production.
"""
import ast
import json
from functools import lru_cache
from typing import Any, List, Literal
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings

from app.core.signing_key import load_private_key

CLOUD_MODEL_PREFIXES = ("gemini/", "openai/", "anthropic/", "groq/", "gpt-", "claude-")


class Settings(BaseSettings):
    # ─── Operating mode ─────────────────────────────────────────────────────
    # demo | private | cloud. Empty keeps the behaviour of deployments that predate modes:
    # LLM_MODEL=local/excerpts resolves to demo, everything else to cloud. It never resolves
    # to private, and private never falls back to another mode.
    DOCUMIND_MODE: Literal["", "demo", "private", "cloud"] = ""

    # ─── App ────────────────────────────────────────────────────────────────
    APP_NAME: str = "DocuMind"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | staging | production
    DEBUG: bool = False
    FRONTEND_DIST_DIR: str = ""  # Optional built SPA served by the same process.

    # ─── Security ───────────────────────────────────────────────────────────
    # Signs user tokens in demo and cloud mode. Generate: openssl rand -hex 32
    SECRET_KEY: str = ""
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Deployment env vars might be parsed as strings by pydantic_settings JSON decode
    # if we use `List[str]`, so we tell pydantic_settings not to automatically parse
    # it as JSON by making the type hint `str | List[str]` initially, then forcing it.
    ALLOWED_ORIGINS: Any = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "https://documind.vercel.app",
    ]

    @field_validator("ALLOWED_ORIGINS", "ALLOWED_EXTENSIONS", "PRIVATE_ALLOWED_INFERENCE_HOSTS", mode="before")
    @classmethod
    def parse_list_vars(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            # Try to parse as JSON first (e.g. '["a", "b"]')
            if v.startswith("[") and v.endswith("]"):
                try:
                    return json.loads(v)
                except Exception:
                    try:
                        return ast.literal_eval(v)
                    except Exception:
                        pass
            # Fallback to comma-separated string (e.g. 'a, b, c')
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    # ─── Database (Supabase / PostgreSQL) ───────────────────────────────────
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_KEY: str = ""         # Server-side admin key
    DATABASE_URL: str = "sqlite+aiosqlite:///./dev.db"
    # Private mode: sign-in, ingestion and reindexing run before or outside a user context, so
    # they use a second role. Request handling uses DATABASE_URL, whose role is subject to RLS.
    SYSTEM_DATABASE_URL: str = ""

    # ─── Storage ────────────────────────────────────────────────────────────
    STORAGE_BACKEND: Literal["auto", "local", "supabase"] = "auto"
    SUPABASE_BUCKET: str = "documents"
    LOCAL_UPLOAD_DIR: str = "data/uploads"
    DOCUMENT_PROCESSING_TIMEOUT_SECONDS: int = 120
    MAX_FILE_SIZE_MB: int = 20
    ALLOWED_EXTENSIONS: Any = ["pdf", "txt", "docx", "md"]

    # ─── Multi-Provider AI / LLM (LiteLLM abstraction) ──────────────────────
    LLM_PROVIDER: str = "gemini"         # gemini | openai | anthropic | groq | ollama
    GOOGLE_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OLLAMA_API_BASE: str = "http://localhost:11434"

    # Deployment may override this with another available provider model.
    LLM_MODEL: str = "gemini/gemini-3.5-flash-lite"
    ENABLE_GROQ_GPT_OSS: bool = False
    GROQ_GPT_OSS_MODEL: str = "groq/openai/gpt-oss-120b"
    ENABLE_GEMINI_FALLBACK: bool = False
    GEMINI_FALLBACK_MODEL: str = "gemini/gemini-3.5-flash-lite"
    EMBEDDING_MODEL: str = "gemini/gemini-embedding-001"
    EMBEDDING_DIM: int = 768
    LLM_MAX_CONCURRENCY: int = 3
    ANALYSIS_MODE: Literal["combined", "separate"] = "combined"

    @property
    def local_excerpts(self) -> bool:
        return self.LLM_MODEL == "local/excerpts" and not self.ENABLE_GROQ_GPT_OSS

    # Backward compatibility properties
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    # ─── Private mode: local inference ──────────────────────────────────────
    # Model names are the identifiers the runtime reports (GET /v1/models for LM Studio,
    # /api/tags for Ollama). Empty means: use the only installed model of the right type, and
    # report a diagnostic instead of guessing when there are none or several.
    PRIVATE_LLM_PROVIDER: Literal["lmstudio", "ollama", "extractive"] = "lmstudio"
    PRIVATE_LLM_MODEL: str = ""
    LMSTUDIO_API_BASE: str = "http://localhost:1234/v1"
    # Exact hostnames a private-mode process may call for inference. Anything else is refused.
    PRIVATE_ALLOWED_INFERENCE_HOSTS: Any = ["localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"]
    LOCAL_LLM_TEMPERATURE: float = 0.0
    LOCAL_LLM_CONTEXT_TOKENS: int = 8192
    LOCAL_LLM_MAX_OUTPUT_TOKENS: int = 512
    LOCAL_LLM_THINKING: bool = False
    LOCAL_LLM_MAX_CONCURRENCY: int = 1
    LOCAL_LLM_MAX_QUEUE: int = 8
    LOCAL_LLM_TIMEOUT_SECONDS: int = 120
    LOCAL_LLM_KEEP_ALIVE: str = "5m"

    # ─── Private mode: local embeddings ─────────────────────────────────────
    PRIVATE_EMBEDDING_PROVIDER: Literal["lmstudio", "ollama", "none"] = "lmstudio"
    PRIVATE_EMBEDDING_MODEL: str = ""
    LOCAL_EMBEDDING_BATCH_SIZE: int = 16
    LOCAL_EMBEDDING_TIMEOUT_SECONDS: int = 120

    # ─── Private mode: service trust ────────────────────────────────────────
    # Proves that a request came through the business API. Both services hold it.
    INTERNAL_SERVICE_KEY: str = ""
    # Signs user tokens (P-256, base64 PKCS#8). Only this service holds it; the business API gets
    # the public half. See docs/private-platform/TOKEN_SIGNING.md.
    JWT_PRIVATE_KEY: str = ""

    # ─── RAG / Retrieval & Re-ranking ───────────────────────────────────────
    CHUNK_SIZE: int = 800                 # tokens per chunk
    CHUNK_OVERLAP: int = 100             # overlap between consecutive chunks
    MAX_CHUNKS_PER_DOC: int = 200        # hard cap to control cost
    RAG_TOP_K: int = 6                   # final chunks for LLM context
    RAG_INITIAL_TOP_K: int = 15          # candidate pool for 2-stage reranking
    RAG_SIMILARITY_THRESHOLD: float = 0.50
    ENABLE_RERANKING: bool = False
    ENABLE_HYBRID_SEARCH: bool = True

    # ─── Rate limiting ──────────────────────────────────────────────────────
    RATE_LIMIT_REQUESTS: int = 60        # requests per window
    RATE_LIMIT_WINDOW: int = 60          # window in seconds
    AI_RATE_LIMIT_REQUESTS: int = 10     # AI calls per window (cost control)
    AI_RATE_LIMIT_WINDOW: int = 60

    # ─── Redis (caching) ────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379"
    # Header set by a trusted edge proxy with the visitor's address (for example "x-real-ip"
    # on Vercel). Leave empty unless every request passes through a proxy that overwrites it.
    TRUSTED_CLIENT_IP_HEADER: str = ""
    CACHE_TTL_SECONDS: int = 3600        # 1 hour default TTL

    # ─── Account limits ─────────────────────────────────────────────────────
    MAX_DOCUMENTS_PER_USER: int = 3
    MAX_QUERIES_PER_DAY: int = 20

    FRONTEND_URL: str = "http://localhost:5173"

    # ─── Monitoring ─────────────────────────────────────────────────────────
    SENTRY_DSN: str = ""

    # ─── Mode helpers ───────────────────────────────────────────────────────
    @property
    def mode(self) -> str:
        """The mode that is actually in force, never merely the one requested."""
        if self.DOCUMIND_MODE:
            return self.DOCUMIND_MODE
        return "demo" if self.local_excerpts else "cloud"

    @property
    def is_private(self) -> bool:
        return self.DOCUMIND_MODE == "private"

    @property
    def external_processing(self) -> bool:
        """True when document text can leave the deployment for generation or embeddings."""
        return self.mode == "cloud"

    @model_validator(mode="after")
    def check_mode(self) -> "Settings":
        """Fail at startup on contradictory settings instead of guessing which one was meant."""
        errors: list[str] = []
        if self.DOCUMIND_MODE == "demo" and not self.local_excerpts:
            errors.append("demo mode requires LLM_MODEL=local/excerpts and ENABLE_GROQ_GPT_OSS=false")
        if self.DOCUMIND_MODE == "private":
            for name in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "SENTRY_DSN",
                         "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY"):
                if getattr(self, name):
                    errors.append(f"{name} must be empty in private mode")
            for name in ("ENABLE_GROQ_GPT_OSS", "ENABLE_GEMINI_FALLBACK", "ENABLE_RERANKING"):
                if getattr(self, name):
                    errors.append(f"{name} must be false in private mode")
            if self.PRIVATE_LLM_MODEL.startswith(CLOUD_MODEL_PREFIXES):
                errors.append("PRIVATE_LLM_MODEL names a cloud provider")
            if self.STORAGE_BACKEND != "local":
                errors.append("STORAGE_BACKEND must be local in private mode")
            if not self.DATABASE_URL.startswith("postgresql"):
                errors.append("DATABASE_URL must be PostgreSQL in private mode")
            if not self.SYSTEM_DATABASE_URL.startswith("postgresql"):
                errors.append("SYSTEM_DATABASE_URL must be PostgreSQL in private mode")
            if len(self.INTERNAL_SERVICE_KEY) < 32:
                errors.append("INTERNAL_SERVICE_KEY must have at least 32 characters in private mode")
            try:
                load_private_key(self.JWT_PRIVATE_KEY)
            except ValueError as exc:
                errors.append(str(exc))
            for name in ("OLLAMA_API_BASE", "LMSTUDIO_API_BASE"):
                host = urlsplit(getattr(self, name)).hostname
                if host not in self.PRIVATE_ALLOWED_INFERENCE_HOSTS:
                    errors.append(f"{name} host is not in PRIVATE_ALLOWED_INFERENCE_HOSTS")
        elif not self.SECRET_KEY:
            errors.append("SECRET_KEY is required")
        if errors:
            raise ValueError("Invalid configuration: " + "; ".join(errors))
        return self

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Cached settings instance — loaded once at startup."""
    return Settings()
