"""
Documents API Routes

POST /api/v1/documents/upload     — upload + trigger async processing
GET  /api/v1/documents/           — list the documents the user can read
GET  /api/v1/documents/{id}       — get document metadata
GET  /api/v1/documents/{id}/file  — download the original
GET  /api/v1/documents/{id}/analysis — get full AI analysis
DELETE /api/v1/documents/{id}     — delete document + cleanup
"""
import asyncio
import os
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import String, cast, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import get_current_user
from app.db import database
from app.db.database import get_db
from app.models.models import (
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentStatus,
    IngestionJob,
    OrganizationMembership,
    QueryHistory,
    User,
)
from app.schemas.schemas import (
    DocumentAnalysis,
    DocumentMeta,
    DocumentUploadResponse,
    EntityExtractionResult,
    MessageResponse,
    PaginatedResponse,
    SentimentResult,
)
from app.services import audit, ingestion
from app.services.ai_service import (
    analyze_document,
    analyze_sentiment,
    extract_entities,
    extract_keywords,
    summarize_document,
)
from app.services.authorization import accessible_document_ids, permissions_on, require_document
from app.services.cache_service import (
    invalidate_document_cache,
)
from app.services.document_processor import chunk_text, extract_text, validate_file
from app.services.embeddings import EmbeddingError
from app.services.lazy_litellm import litellm
from app.services.local_excerpts import analyze_locally
from app.services.progress_service import publish_progress
from app.services.providers import ProviderError
from app.services.quota_service import check_document_limit
from app.services.rag_service import delete_document_index, prepare_index, replace_index

router = APIRouter(prefix="/documents", tags=["Documents"])
settings = get_settings()
logger = get_logger(__name__)


INTERRUPTED_MESSAGE = "Processing was interrupted. Retry processing to use the stored original."


# ─── Background processing pipeline ──────────────────────────────────────────
async def _read_original(doc: Document) -> bytes:
    if _uses_local_storage():
        def read_original():
            with _local_storage_path(doc.storage_path).open("rb") as source:
                return source.read(settings.MAX_FILE_SIZE_MB * 1024 * 1024 + 1)
        file_bytes = await asyncio.to_thread(read_original)
    else:
        file_bytes = await asyncio.to_thread(
            database.get_supabase_admin().storage.from_(settings.SUPABASE_BUCKET).download,
            doc.storage_path,
        )
    validate_file(doc.original_filename, len(file_bytes), doc.file_type)
    return file_bytes


async def recover_jobs(db_session_factory) -> None:
    """Sweep abandoned leases even when nobody opens the dashboard."""
    async with db_session_factory() as db:
        ids = await ingestion.pending_jobs(db)
    for document_id in ids:
        await process_document_pipeline(document_id, None, db_session_factory)


async def recovery_loop():
    while True:
        try:
            if database.is_database_available():
                await recover_jobs(database.system_session)
        except Exception as exc:
            logger.warning("ingestion_recovery_failed", error_type=type(exc).__name__)
        await asyncio.sleep(10)


_processing_slots = asyncio.Semaphore(2)


async def process_document_pipeline(document_id: UUID, file_bytes: bytes | None, db_session_factory) -> None:
    """Process a stored upload. Only the owner of the current lease can publish results."""
    doc_id_str = str(document_id)
    async with _processing_slots, db_session_factory() as db:
        claimed = await ingestion.claim(db, document_id)
        if not claimed:
            return
        doc, lease = claimed
        pipeline_stage = "storage"
        try:
            async with asyncio.timeout(settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS):
                if file_bytes is None:
                    file_bytes = await _read_original(doc)
                pipeline_stage = "extracting"
                # ── Stage 1: Extract text ─────────────────────────────────────
                await publish_progress(doc_id_str, "extracting", 10, "Extracting text from document...")
                logger.info("pipeline_extracting_text", document_id=doc_id_str)
                raw_text, page_count = await asyncio.to_thread(extract_text, file_bytes, doc.file_type)
                doc.raw_text = raw_text
                doc.page_count = page_count

                await publish_progress(doc_id_str, "extracting", 20, f"Extracted {len(raw_text):,} characters")

                pipeline_stage = "chunking"
                # ── Stage 2: Chunk ────────────────────────────────────────────
                await publish_progress(doc_id_str, "chunking", 30, "Splitting into semantic chunks...")
                logger.info("pipeline_chunking", document_id=doc_id_str)
                chunks_data = await asyncio.to_thread(chunk_text, raw_text)
                if doc.file_type == "pdf":
                    for chunk in chunks_data:
                        chunk["page_number"] = chunk["page_number"] or 1
                doc.chunk_count = len(chunks_data)
                doc.token_count = sum(c["token_count"] for c in chunks_data)

                await publish_progress(
                    doc_id_str, "chunking", 40,
                    f"Created {len(chunks_data)} chunks ({doc.token_count:,} tokens)"
                )

                pipeline_stage = "analysis"

                await publish_progress(doc_id_str, "analyzing", 70, "Analyzing document passages...")
                logger.info("pipeline_running_ai", document_id=doc_id_str)

                if settings.local_excerpts:
                    summary, entities, keywords = analyze_locally(raw_text)
                    sentiment = None
                elif settings.ANALYSIS_MODE == "combined":
                    insights = await analyze_document(chunks_data, doc.original_filename)
                    summary, entities, sentiment, keywords = (
                        insights.summary, insights.entities, insights.sentiment, insights.keywords
                    )
                else:
                    summary_task = summarize_document(chunks_data, doc.original_filename)
                    entities_task = extract_entities(chunks_data)
                    sentiment_task = analyze_sentiment(chunks_data, doc.original_filename)
                    keywords_task = extract_keywords(raw_text[:4000])

                    await publish_progress(doc_id_str, "analyzing", 75, "Generating summary & extracting entities...")

                    summary, entities, sentiment, keywords = await asyncio.gather(
                        summary_task, entities_task, sentiment_task, keywords_task,
                        return_exceptions=True,
                    )

                await publish_progress(doc_id_str, "analyzing", 80, "Finalizing analysis results...")

                if all(isinstance(value, Exception) for value in (summary, entities, sentiment)):
                    raise next(value for value in (summary, entities, sentiment) if isinstance(value, Exception))

                # Store results (skip individual failures gracefully)
                if isinstance(summary, str):
                    doc.summary = summary
                if isinstance(entities, EntityExtractionResult):
                    doc.entities = entities.model_dump()
                if isinstance(sentiment, SentimentResult):
                    doc.sentiment = sentiment.model_dump()
                if isinstance(keywords, list):
                    doc.keywords = keywords

                pipeline_stage = "embedding"
                await publish_progress(doc_id_str, "embedding", 90, "Indexing document passages...")
                rows = await prepare_index(db, document_id, chunks_data)
                if not await ingestion.finish(db, document_id, lease):
                    await db.rollback()
                    return
                await replace_index(db, document_id, rows)
                doc.status = DocumentStatus.ready
                doc.processed_at = datetime.now(timezone.utc)

                await db.execute(update(User).where(User.id == doc.user_id).values(
                    documents_processed=func.coalesce(User.documents_processed, 0) + 1
                ))
                await db.commit()

        except asyncio.CancelledError:
            # The next worker can retry immediately on graceful shutdown.
            await db.rollback()
            await db.execute(update(IngestionJob).where(
                IngestionJob.document_id == document_id, IngestionJob.lease_id == lease,
            ).values(lease_until=None, lease_id=None))
            await db.commit()
            raise
        except Exception as e:
            logger.error("pipeline_failed", document_id=doc_id_str, stage=pipeline_stage, error_type=type(e).__name__)
            await db.rollback()
            if not await ingestion.finish(db, document_id, lease):
                return
            doc = await db.get(Document, document_id)
            if doc is None or doc.status != DocumentStatus.processing:
                return
            doc.status = DocumentStatus.failed
            if isinstance(e, (EmbeddingError, ProviderError)):
                doc.error_message = str(e)  # Written for users, without document text or addresses.
            elif isinstance(e, litellm.RateLimitError):
                doc.error_message = "AI provider request quota reached. Retry processing after your provider allowance resets."
            elif isinstance(e, (TimeoutError, litellm.Timeout)):
                doc.error_message = "Document processing timed out. Please retry later or upload a smaller file."
            elif pipeline_stage == "extracting":
                doc.error_message = "Could not extract readable text. Check the file; scanned PDFs require OCR before upload."
            else:
                doc.error_message = "Document processing failed. Check the file and server AI configuration, then retry processing."

            await db.commit()

            await publish_progress(
                doc_id_str, "error", 0,
                doc.error_message
            )

        else:
            # A progress delivery failure cannot invalidate a committed result.
            await publish_progress(doc_id_str, "complete", 100, "Ready!")
            logger.info("pipeline_complete", document_id=doc_id_str)


# ─── Routes ───────────────────────────────────────────────────────────────────
@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    organization_id: UUID | None = Form(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a document. Returns immediately with status=pending.
    Processing happens asynchronously in the background.
    Connect via WebSocket at /api/v1/ws/documents/{id} for real-time progress.
    """
    if current_user.get("is_demo") or current_user.get("role") == "demo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo accounts are read-only. Create a free account to upload your own documents.",
        )

    user_id = UUID(current_user["sub"])
    if organization_id is not None:
        await _require_uploader(db, user_id, organization_id)

    file_bytes = await file.read(settings.MAX_FILE_SIZE_MB * 1024 * 1024 + 1)
    filename = Path((file.filename or "").replace("\\", "/")).name
    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    # Validate before storing
    try:
        validate_file(filename, len(file_bytes), file_type)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    # ── Account limit ─────────────────────────────────────────────────
    try:
        await check_document_limit(str(user_id), db)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e))

    # Upload to Supabase Storage
    storage_path = f"{user_id}/{uuid.uuid4()}/{filename}"
    try:
        if _uses_local_storage():
            local_path = _local_storage_path(storage_path)
            await asyncio.to_thread(_write_local_original, local_path, file_bytes)
        else:
            supabase = database.get_supabase_admin()
            await asyncio.to_thread(
                supabase.storage.from_(settings.SUPABASE_BUCKET).upload,
                path=storage_path,
                file=file_bytes,
                file_options={"content-type": file.content_type or "application/octet-stream"},
            )
    except Exception as e:
        logger.error("storage_upload_failed", error_type=type(e).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="File upload failed")

    # Create DB record
    doc = Document(
        user_id=user_id,
        organization_id=organization_id,
        filename=storage_path.rsplit("/", 1)[-1],
        original_filename=filename,
        file_type=file_type,
        file_size_bytes=len(file_bytes),
        storage_path=storage_path,
        status=DocumentStatus.pending,
    )
    try:
        db.add(doc)
        await db.flush()

        db.add(IngestionJob(document_id=doc.id))
        await audit.record(
            db, "document.upload", actor=user_id, organization_id=organization_id, resource_type="document",
            resource_id=doc.id, file_type=file_type, file_size_bytes=len(file_bytes),
        )
        # Background tasks use a separate session; make the record visible first.
        await db.commit()
    except Exception:
        # Without a row nobody could find or delete the stored original.
        await _delete_original(storage_path)
        raise

    # Queue background processing (non-blocking)
    background_tasks.add_task(process_document_pipeline, doc.id, file_bytes, database.system_session)

    logger.info("document_uploaded", document_id=str(doc.id))
    return DocumentUploadResponse(
        id=doc.id,
        filename=doc.original_filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        status=doc.status.value,
        created_at=doc.created_at,
    )


@router.post("/{document_id}/retry", response_model=DocumentMeta, status_code=202)
async def retry_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reprocess a failed original without creating another document or upload."""
    if current_user.get("is_demo"):
        raise HTTPException(status_code=403, detail="Demo accounts are read-only.")
    user_id = UUID(current_user["sub"])
    await require_document(db, user_id, document_id, "manage")
    doc = await db.scalar(
        select(Document).where(Document.id == document_id).with_for_update().execution_options(populate_existing=True)
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.status != DocumentStatus.failed:
        raise HTTPException(status_code=409, detail="Only failed documents can be retried.")
    try:
        file_bytes = await _read_original(doc)
    except Exception as exc:
        logger.warning("retry_original_unavailable", error_type=type(exc).__name__)
        raise HTTPException(status_code=503, detail="Could not read the stored original. Please retry later or upload it again.") from None
    doc.status = DocumentStatus.pending
    doc.error_message = None
    db.add(IngestionJob(document_id=doc.id))
    await audit.record(db, "index.rebuild", actor=user_id, organization_id=doc.organization_id,
                       resource_type="document", resource_id=doc.id)
    await db.commit()
    background_tasks.add_task(process_document_pipeline, doc.id, file_bytes, database.system_session)
    return (await _describe(db, user_id, [doc]))[0]


@router.get("/", response_model=PaginatedResponse)
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the documents the authenticated user can read, with pagination."""
    user_id = UUID(current_user["sub"])
    readable = Document.id.in_(accessible_document_ids(user_id, "read"))
    await _recover_stalled_documents(db, user_id)
    offset = (page - 1) * page_size

    total_result = await db.execute(
        select(func.count(Document.id)).where(readable)
    )
    total = total_result.scalar()

    docs_result = await db.execute(
        select(Document)
        .where(readable)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    docs = docs_result.scalars().all()

    return PaginatedResponse(
        items=await _describe(db, user_id, docs),
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.get("/{document_id}", response_model=DocumentMeta)
async def get_document(
    document_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get document metadata and processing status."""
    user_id = UUID(current_user["sub"])
    doc = await _get_document(document_id, user_id, db)
    return (await _describe(db, user_id, [doc]))[0]


_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "txt": "text/plain; charset=utf-8",
    "md": "text/plain; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@router.get("/{document_id}/file")
async def download_original(
    document_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the original upload as a download that a browser must not render or sniff."""
    user_id = UUID(current_user["sub"])
    doc = await require_document(db, user_id, document_id, "read")
    try:
        content = await _read_original(doc)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="The stored original is missing") from None
    except Exception as exc:
        logger.warning("original_unavailable", error_type=type(exc).__name__)
        raise HTTPException(status_code=503, detail="Could not read the stored original. Please retry later.") from None
    await _record_open(db, user_id, doc, "file")
    return Response(content, media_type=_MEDIA_TYPES.get(doc.file_type, "application/octet-stream"), headers={
        "Content-Disposition": _attachment(doc.original_filename),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    })


@router.get("/{document_id}/analysis", response_model=DocumentAnalysis)
async def get_document_analysis(
    document_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get full AI analysis for a processed document."""
    user_id = UUID(current_user["sub"])
    doc = await _get_document(document_id, user_id, db)

    if doc.status != DocumentStatus.ready:
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail=f"Document is still {doc.status.value}. Try again shortly.",
        )

    entities = EntityExtractionResult(**doc.entities) if doc.entities else None
    sentiment = SentimentResult(**doc.sentiment) if doc.sentiment else None
    await _record_open(db, user_id, doc, "analysis")

    return DocumentAnalysis(
        id=doc.id,
        filename=doc.original_filename,
        status=doc.status.value,
        summary=doc.summary,
        entities=entities,
        keywords=doc.keywords,
        sentiment=sentiment,
        chunk_count=doc.chunk_count,
        token_count=doc.token_count,
        page_count=doc.page_count,
        language=doc.language,
        processed_at=doc.processed_at,
    )


@router.delete("/{document_id}", response_model=MessageResponse)
async def delete_document(
    document_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a document, its cascaded chunks, and cached data."""
    if current_user.get("is_demo") or current_user.get("role") == "demo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo accounts are read-only. Cannot delete sample documents.",
        )

    user_id = UUID(current_user["sub"])
    doc = await require_document(db, user_id, document_id, "delete")

    # Other people's saved answers quote this document too, and row-level security hides those rows
    # from this user, so in private mode the system role deletes them after checking the rule again.
    async with database.system_session() if settings.is_private else nullcontext(db) as writer:
        if writer is not db:
            doc = await require_document(writer, user_id, document_id, "delete")
        await writer.execute(delete(QueryHistory).where(or_(
            QueryHistory.document_id == document_id,
            cast(QueryHistory.document_ids, String).contains(str(document_id)),
        )))
        # Explicit, because SQLite does not enforce the cascades.
        for table in (IngestionJob, DocumentPermission, DocumentChunk):
            await writer.execute(delete(table).where(table.document_id == document_id))
        await writer.execute(delete(Document).where(Document.id == document_id))
        await audit.record(writer, "document.delete", actor=user_id, organization_id=doc.organization_id,
                           resource_type="document", resource_id=document_id)
        try:
            await _delete_original(doc.storage_path)
        except Exception as e:
            await writer.rollback()
            logger.warning("storage_delete_failed", error_type=type(e).__name__)
            raise HTTPException(status_code=503, detail="Could not delete the stored original. Please retry.") from None
        await writer.commit()

    delete_document_index(document_id)
    await invalidate_document_cache(str(document_id))

    logger.info("document_deleted", document_id=str(document_id))
    return MessageResponse(message="Document deleted successfully")


# ─── Helpers ──────────────────────────────────────────────────────────────────
async def _get_document(document_id: UUID, user_id: UUID, db: AsyncSession) -> Document:
    """Fetch a readable document after exposing interrupted processing. Raises 404 otherwise."""
    await _recover_stalled_documents(db, user_id)
    return await require_document(db, user_id, document_id, "read")


async def _describe(db: AsyncSession, user_id: UUID, docs) -> list[DocumentMeta]:
    held = await permissions_on(db, user_id, [doc.id for doc in docs]) if docs else {}
    return [
        DocumentMeta.model_validate(doc).model_copy(update={"permissions": held.get(doc.id, [])}) for doc in docs
    ]


async def _require_uploader(db: AsyncSession, user_id: UUID, organization_id: UUID) -> None:
    role = await db.scalar(select(OrganizationMembership.role).where(
        OrganizationMembership.organization_id == organization_id, OrganizationMembership.user_id == user_id,
    ))
    if role is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    if role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Your role in this organization cannot upload documents")


async def _record_open(db: AsyncSession, user_id: UUID, doc: Document, view: str) -> None:
    """Commit the event before the content leaves the server."""
    await audit.record(db, "document.open", actor=user_id, organization_id=doc.organization_id,
                       resource_type="document", resource_id=doc.id, view=view)
    await db.commit()


def _attachment(filename: str) -> str:
    """Content-Disposition for an untrusted name: a plain ASCII fallback and the RFC 5987 form."""
    plain = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in filename)
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(filename, safe='')}"


async def _delete_original(storage_path: str) -> None:
    if _uses_local_storage():
        await asyncio.to_thread(_local_storage_path(storage_path).unlink, missing_ok=True)
    else:
        await asyncio.to_thread(
            database.get_supabase_admin().storage.from_(settings.SUPABASE_BUCKET).remove, [storage_path],
        )


def _local_storage_path(storage_path: str) -> Path:
    """Keep local originals beneath the configured private upload directory."""
    root = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    target = (root / storage_path).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError("Invalid storage path")
    return target


def _uses_local_storage() -> bool:
    return settings.STORAGE_BACKEND == "local" or (
        settings.STORAGE_BACKEND == "auto" and settings.DATABASE_URL.startswith("sqlite")
    )


async def _recover_stalled_documents(db: AsyncSession, user_id: UUID) -> None:
    """Expose interrupted jobs as retryable failures after the processing deadline.

    The grace interval avoids racing a worker finalizing its timeout. The permission
    filter prevents a workspace read from changing another tenant's job state.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS + 30)
    await db.execute(update(Document).where(
        Document.id.in_(accessible_document_ids(user_id, "manage")),
        Document.status.in_([DocumentStatus.pending, DocumentStatus.processing]),
        Document.updated_at < cutoff,
        ~select(IngestionJob).where(IngestionJob.document_id == Document.id).exists(),
    ).values(status=DocumentStatus.failed, error_message=INTERRUPTED_MESSAGE))


def _write_local_original(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as target:
        target.write(content)
