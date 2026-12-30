"""
SQLAlchemy ORM models for async PostgreSQL (via asyncpg).
These mirror the Supabase table definitions — keep them in sync.
"""
import enum
import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import DeclarativeBase, relationship


@compiles(UUID, "sqlite")
def compile_uuid_for_sqlite(element, compiler, **kwargs):
    return "VARCHAR(36)"


@compiles(ARRAY, "sqlite")
def compile_array_for_sqlite(element, compiler, **kwargs):
    return "JSON"


@compiles(Vector, "sqlite")
def compile_vector_for_sqlite(element, compiler, **kwargs):
    return "TEXT"


class Base(DeclarativeBase):
    pass


def utcnow():
    return datetime.now(timezone.utc)


# ─── Enums ───────────────────────────────────────────────────────────────────
class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"
    premium = "premium"


class DocumentStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


# ─── Users ───────────────────────────────────────────────────────────────────
class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    id = Column(String(36), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_digest = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255))
    role = Column(SAEnum(UserRole, name="user_role"), default=UserRole.user, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Usage tracking
    documents_processed = Column(Integer, default=0)
    queries_made = Column(Integer, default=0)
    ai_tokens_used = Column(Integer, default=0)

    # Daily question quota
    daily_queries_count = Column(Integer, default=0)
    daily_queries_date = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Relationships
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    queries = relationship("QueryHistory", back_populates="user", cascade="all, delete-orphan")


# ─── Documents ───────────────────────────────────────────────────────────────
class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # NULL is a personal document: visible to its owner only, exactly as before organizations.
    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"),
                             nullable=True, index=True)

    # File metadata
    filename = Column(String(500), nullable=False)
    original_filename = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)          # pdf, txt, docx
    file_size_bytes = Column(Integer, nullable=False)
    storage_path = Column(String(1000), nullable=False)     # Supabase storage path
    storage_url = Column(String(2000))                      # Public URL if applicable

    # Processing status
    status = Column(SAEnum(DocumentStatus, name="doc_status"), default=DocumentStatus.pending, nullable=False)
    error_message = Column(Text)

    # Extracted content
    raw_text = Column(Text)
    chunk_count = Column(Integer, default=0)
    token_count = Column(Integer, default=0)
    page_count = Column(Integer)

    # AI analysis results (cached)
    summary = Column(Text)
    entities = Column(JSON)                                  # {persons:[], orgs:[], dates:[], ...}
    keywords = Column(ARRAY(String).with_variant(JSON, "sqlite"))
    sentiment = Column(JSON)                                 # {label, score, confidence}
    language = Column(String(10))

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    processed_at = Column(DateTime(timezone=True))

    # Relationships
    owner = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    queries = relationship("QueryHistory", back_populates="document")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    lease_id = Column(UUID(as_uuid=True))
    lease_until = Column(DateTime(timezone=True), index=True)
    attempts = Column(Integer, nullable=False, default=0)


# ─── Document Chunks (for RAG) ───────────────────────────────────────────────
class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)

    chunk_index = Column(Integer, nullable=False)           # Position in document
    content = Column(Text, nullable=False)                  # Raw chunk text
    token_count = Column(Integer, nullable=False)
    page_number = Column(Integer)                           # For PDFs

    # Durable vector embedding in pgvector (PostgreSQL)
    embedding = Column(Vector(768), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    document = relationship("Document", back_populates="chunks")


# ─── Query History ───────────────────────────────────────────────────────────
class QueryHistory(Base):
    __tablename__ = "query_history"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    document_ids = Column(JSON, nullable=True)             # List of document IDs for multi-doc synthesis queries

    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sources = Column(JSON)                                  # List of chunk excerpts used
    model_used = Column(String(100))
    tokens_used = Column(Integer, default=0)
    latency_ms = Column(Integer)                            # Response time tracking
    from_cache = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="queries")
    document = relationship("Document", back_populates="queries")


# ─── Analytics (aggregated counters) ─────────────────────────────────────────
class DailyStats(Base):
    __tablename__ = "daily_stats"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date = Column(DateTime(timezone=True), nullable=False, unique=True, index=True)
    documents_uploaded = Column(Integer, default=0)
    queries_processed = Column(Integer, default=0)
    total_tokens_used = Column(Integer, default=0)
    unique_users = Column(Integer, default=0)
    cache_hit_rate = Column(Float, default=0.0)
    avg_query_latency_ms = Column(Float, default=0.0)


# ─── Organizations and document access ───────────────────────────────────────
# Roles and permissions are stored as text with CHECK constraints so the ASP.NET Core
# service can read and write them without sharing PostgreSQL enum types.
ORGANIZATION_ROLES = ("owner", "admin", "member", "auditor")
DOCUMENT_PERMISSIONS = ("read", "query", "manage", "delete", "share")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(200), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (CheckConstraint(_one_of("role", ORGANIZATION_ROLES), name="ck_membership_role"),)

    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    role = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Group(Base):
    __tablename__ = "groups"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class GroupMembership(Base):
    __tablename__ = "group_memberships"

    group_id = Column(UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DocumentPermission(Base):
    """One permission granted to one user or one group. Absence of a row is a denial."""
    __tablename__ = "document_permissions"
    __table_args__ = (
        CheckConstraint(_one_of("permission", DOCUMENT_PERMISSIONS), name="ck_document_permission"),
        CheckConstraint("(grantee_user_id IS NULL) <> (grantee_group_id IS NULL)", name="ck_one_grantee"),
        UniqueConstraint("document_id", "grantee_user_id", "permission", name="uq_document_user_permission"),
        UniqueConstraint("document_id", "grantee_group_id", "permission", name="uq_document_group_permission"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    grantee_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    grantee_group_id = Column(UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    permission = Column(String(20), nullable=False)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditEvent(Base):
    """Append-oriented metadata. No foreign keys: an event must outlive what it describes."""
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(_one_of("outcome", ("success", "denied", "failure")), name="ck_audit_outcome"),
        Index("ix_audit_events_org_time", "organization_id", "occurred_at", "id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    occurred_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    organization_id = Column(UUID(as_uuid=True))
    actor_user_id = Column(UUID(as_uuid=True))
    action = Column(String(64), nullable=False)
    resource_type = Column(String(32))
    resource_id = Column(String(64))
    outcome = Column(String(16), nullable=False)
    correlation_id = Column(String(64))
    provider = Column(String(64))
    model = Column(String(200))
    latency_ms = Column(Integer)
    error_category = Column(String(64))
    detail = Column(JSON)                                    # small, content-free metadata only


# ─── Versioned embedding indexes ─────────────────────────────────────────────
class EmbeddingIndex(Base):
    """One vector space. Vectors from different rows here are never compared."""
    __tablename__ = "embedding_indexes"
    __table_args__ = (
        CheckConstraint(_one_of("status", ("building", "ready", "active", "retired", "failed")),
                        name="ck_embedding_index_status"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider = Column(String(32), nullable=False)
    model = Column(String(200), nullable=False)
    model_digest = Column(String(128))
    dimensions = Column(Integer, nullable=False)
    normalization = Column(String(32), nullable=False, default="l2")
    query_instruction = Column(Text, nullable=False, default="")
    index_version = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default="building")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    activated_at = Column(DateTime(timezone=True))


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"

    index_id = Column(UUID(as_uuid=True), ForeignKey("embedding_indexes.id", ondelete="CASCADE"), primary_key=True)
    chunk_id = Column(UUID(as_uuid=True), ForeignKey("document_chunks.id", ondelete="CASCADE"),
                      primary_key=True, index=True)
    embedding = Column(Vector(), nullable=False)             # dimension is recorded on the index
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
