"""
Pydantic schemas — strict input validation and clean API response shapes.
Never expose internal model fields (hashed_password, storage_path, etc.) to the client.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ─── Auth ────────────────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    full_name: Optional[str] = Field(None, max_length=200)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshRequest(BaseModel):
    refresh_token: str


# ─── User ────────────────────────────────────────────────────────────────────
class UserPublic(BaseModel):
    id: UUID
    email: EmailStr
    full_name: Optional[str]
    role: str
    is_verified: bool
    documents_processed: int
    queries_made: int
    created_at: datetime
    is_demo: bool = False

    model_config = {"from_attributes": True}


# ─── Document ────────────────────────────────────────────────────────────────
class DocumentUploadResponse(BaseModel):
    id: UUID
    filename: str
    file_type: str
    file_size_bytes: int
    status: str
    created_at: datetime


class DocumentMeta(BaseModel):
    error_message: Optional[str] = None
    original_filename: Optional[str] = None
    id: UUID
    filename: str
    file_type: str
    file_size_bytes: int
    status: str
    chunk_count: int
    token_count: int
    page_count: Optional[int]
    language: Optional[str]
    created_at: datetime
    processed_at: Optional[datetime]
    organization_id: Optional[UUID] = None      # None is a personal document
    owner_user_id: Optional[UUID] = Field(None, validation_alias="user_id")
    permissions: List[str] = []                 # what the caller may do with it

    model_config = {"from_attributes": True}


class EntityExtractionResult(BaseModel):
    persons: List[str] = []
    organizations: List[str] = []
    locations: List[str] = []
    dates: List[str] = []
    technologies: List[str] = []
    monetary_values: List[str] = []
    other: List[str] = []


class SentimentResult(BaseModel):
    label: str                     # Positive | Negative | Neutral | Mixed
    score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    tone: str
    explanation: str


class DocumentInsights(BaseModel):
    summary: str = Field(min_length=1, max_length=6000)
    entities: EntityExtractionResult
    sentiment: SentimentResult
    keywords: List[str] = Field(max_length=15)


class DocumentAnalysis(BaseModel):
    id: UUID
    filename: str
    status: str
    summary: Optional[str]
    entities: Optional[EntityExtractionResult]
    keywords: Optional[List[str]]
    sentiment: Optional[SentimentResult]
    chunk_count: int
    token_count: int
    page_count: Optional[int]
    language: Optional[str]
    processed_at: Optional[datetime]

    model_config = {"from_attributes": True}


# ─── RAG / Q&A ───────────────────────────────────────────────────────────────
class ConversationTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=4000)


class QueryRequest(BaseModel):
    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value):
        return value.strip() if isinstance(value, str) else value

    history: List[ConversationTurn] = Field(default_factory=list, max_length=3)
    question: str = Field(min_length=5, max_length=1000)
    document_id: UUID
    max_tokens: int = Field(default=800, ge=100, le=2000)


class SourceChunk(BaseModel):
    content: str
    chunk_index: int
    page_number: Optional[int]
    similarity_score: float


class AnswerCitation(BaseModel):
    source: int  # position in `sources`, starting at 1
    document_id: UUID
    page_number: Optional[int] = None
    quote: str


class QueryResponse(BaseModel):
    question: str
    answer: str
    sources: List[SourceChunk]
    model_used: str
    tokens_used: int
    latency_ms: int
    from_cache: bool
    query_id: UUID
    reranked: bool = False
    # Filled in private mode and in the demo, which only uses extractive, needs_clarification and insufficient_evidence:
    #   extractive             sentences quoted from the documents; no model runs
    #   answered               written by the model, every figure and quote checked
    #   extractive_fallback    a sentence quoted from the documents, not a written answer
    #   conflicting_evidence   sources disagree; every version is cited and none is chosen
    #   needs_clarification    the answer depends on which company or document is meant
    #   insufficient_evidence  no supported answer; in the demo, a citation then marks the closest passage
    status: Optional[str] = None
    citations: List[AnswerCitation] = []
    # Private mode: "lexical" means embeddings were not used, for the reason given.
    retrieval_mode: Optional[str] = None
    retrieval_reason: Optional[str] = None


# ─── Multi-Document RAG ──────────────────────────────────────────────────────
class MultiQueryRequest(BaseModel):
    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value):
        return value.strip() if isinstance(value, str) else value

    document_ids: List[UUID] = Field(min_length=2, max_length=5)
    question: str = Field(min_length=1, max_length=2000)
    max_tokens: int = Field(default=1000, ge=100, le=4000)
    enable_rerank: bool = Field(default=True)

    @field_validator("document_ids")
    @classmethod
    def document_ids_must_be_unique(cls, value: List[UUID]) -> List[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("document_ids must be unique")
        return value


class MultiSourceChunk(BaseModel):
    content: str
    chunk_index: int
    document_id: UUID
    document_name: str
    page_number: Optional[int] = None
    similarity_score: float
    rerank_score: Optional[float] = None
    # Aliases/convenience fields
    document_title: Optional[str] = None
    snippet: Optional[str] = None
    page: Optional[int] = None
    score: Optional[float] = None

    def model_post_init(self, __context):
        if self.document_title is None:
            self.document_title = self.document_name
        if self.snippet is None:
            self.snippet = self.content
        if self.page is None:
            self.page = self.page_number
        if self.score is None:
            self.score = self.rerank_score if self.rerank_score is not None else self.similarity_score


class MultiQueryResponse(BaseModel):
    question: str
    answer: str
    sources: List[MultiSourceChunk]
    documents_queried: List[dict]
    model_used: str
    tokens_used: int
    latency_ms: int
    reranked: bool = False
    from_cache: bool = False
    query_id: UUID
    status: Optional[str] = None
    citations: List[AnswerCitation] = []
    # Private mode: "lexical" means embeddings were not used, for the reason given.
    retrieval_mode: Optional[str] = None
    retrieval_reason: Optional[str] = None


# ─── System status ───────────────────────────────────────────────────────────
class GenerationStatus(BaseModel):
    provider: str
    model: Optional[str] = None
    available: bool
    reason: Optional[str] = None  # runtime | missing | several | stale | other, when not available
    detail: Optional[str] = None
    digest: Optional[str] = None
    quantization: Optional[str] = None
    context_tokens: Optional[int] = None


class EmbeddingStatus(BaseModel):
    provider: str
    model: Optional[str] = None
    available: bool
    reason: Optional[str] = None  # runtime | missing | several | stale | other, when not available
    detail: Optional[str] = None
    dimensions: Optional[int] = None
    index_version: Optional[str] = None
    stale_documents: Optional[int] = None

    @field_validator("index_version", mode="before")
    @classmethod
    def version_as_text(cls, value):
        return None if value is None else str(value)


class SystemStatus(BaseModel):
    mode: str
    external_processing: bool
    generation: GenerationStatus
    embeddings: EmbeddingStatus
    database: str
    storage: str


# ─── Evaluation / Benchmark ──────────────────────────────────────────────────
class BenchmarkMetric(BaseModel):
    name: str
    baseline: float
    reranked: float
    delta: float
    description: str


class BenchmarkSummary(BaseModel):
    timestamp: str
    mode: str
    methodology_version: str = "legacy-v1"
    results_validated: bool = False
    evaluated_models: dict
    parameters: dict
    stats: dict
    total_cases: int = 0
    metrics: List[BenchmarkMetric]
    category_breakdown: Optional[dict] = None
    details: List[dict]

    @model_validator(mode="after")
    def derive_total_cases(self):
        if not self.total_cases:
            self.total_cases = len(self.details)
        return self


# ─── Query history ───────────────────────────────────────────────────────────
class QueryHistoryItem(BaseModel):
    id: UUID
    question: str
    answer: str
    tokens_used: int
    latency_ms: Optional[int]
    from_cache: bool
    created_at: datetime
    document_id: Optional[UUID] = None
    sources: List[dict] = []
    # True when the user can no longer question a document behind this answer; answer and sources are then empty.
    access_revoked: bool = False

    model_config = {"from_attributes": True}

    @field_validator("sources", mode="before")
    @classmethod
    def no_sources(cls, value):
        return value or []


# ─── Analytics ───────────────────────────────────────────────────────────────
class UserStats(BaseModel):
    documents_uploaded: int
    queries_made: int
    ai_tokens_used: int
    avg_query_latency_ms: Optional[float]
    cache_hit_rate: Optional[float]
    documents_stored: int
    document_limit: int
    queries_today: int
    daily_query_limit: int


class AdminStats(BaseModel):
    total_users: int
    total_documents: int
    total_queries: int
    total_tokens_used: int
    documents_today: int
    queries_today: int


# ─── Common ──────────────────────────────────────────────────────────────────
class MessageResponse(BaseModel):
    message: str
    detail: Optional[Any] = None


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    page: int
    page_size: int
    pages: int
