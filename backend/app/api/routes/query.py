"""
Query (RAG) API Routes
POST /api/v1/query/          — ask a question about a document
GET  /api/v1/query/history   — get user's query history
"""
import asyncio
import uuid
from contextlib import nullcontext
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.limiter import demo_question_limit, exempt_non_demo_request, limiter
from app.core.logging import get_logger
from app.core.security import get_current_user
from app.db.database import get_db
from app.models.models import Document, DocumentStatus, QueryHistory, User
from app.schemas.schemas import (
    MultiQueryRequest,
    MultiQueryResponse,
    PaginatedResponse,
    QueryHistoryItem,
    QueryRequest,
    QueryResponse,
)
from app.services import audit
from app.services.ai_service import answer_question, synthesize_multi_document_query
from app.services.authorization import accessible_document_ids, require_document, require_documents
from app.services.cache_service import get_cached_answer, set_cached_answer
from app.services.lazy_litellm import litellm
from app.services.providers import ProviderError, cancel_on_disconnect
from app.services.quota_service import QueryLimitReached, query_slot

router = APIRouter(prefix="/query", tags=["Q&A"])
logger = get_logger(__name__)


async def _audit_query(db, action, user_id, subjects, **fields):
    """One event per document, so each organization sees the use of its own documents."""
    for document_id, organization_id in subjects:
        await audit.record(db, action, actor=user_id, organization_id=organization_id, resource_type="document",
                           resource_id=document_id, document_count=len(subjects), **fields)


def _generate(request, work):
    """Bound the wait. A local model is slower, and stops when the client leaves."""
    config = get_settings()
    if not config.is_private:
        return asyncio.wait_for(work, timeout=90)
    # One generation, one repair attempt and some queueing. The business API gives up after 300 s.
    return asyncio.wait_for(cancel_on_disconnect(request, work), min(2 * config.LOCAL_LLM_TIMEOUT_SECONDS + 30, 285))


async def _run_query(request, db, user_id, docs, is_demo, generate, **kwargs):
    """Apply identical permission, quota, provider error and accounting rules to both routes."""
    provider = get_settings().PRIVATE_LLM_PROVIDER
    # Plain values: the rollback after a failure expires the ORM objects.
    subjects = [(doc.id, doc.organization_id) for doc in docs]
    try:
        async with nullcontext() if is_demo else query_slot(user_id, db):
            await _audit_query(db, "query.ask", user_id, subjects)
            await db.commit()
            response = await _generate(request, generate(db=db, user_id=user_id, **kwargs))
            # Generation can take minutes. Access revoked in the meantime discards the answer.
            await require_documents(db, user_id, [document_id for document_id, _ in subjects], "query")
            if not is_demo:
                document_ids = kwargs.get("document_ids")
                db.add(QueryHistory(
                    id=kwargs["query_id"],
                    user_id=user_id,
                    document_id=document_ids[0] if document_ids else kwargs["document_id"],
                    document_ids=[str(did) for did in document_ids] if document_ids else None,
                    question=kwargs["question"],
                    answer=response.answer,
                    sources=[source.model_dump(mode="json") for source in response.sources],
                    model_used=response.model_used,
                    tokens_used=response.tokens_used,
                    latency_ms=response.latency_ms,
                    from_cache=False,
                ))
                await db.execute(update(User).where(User.id == user_id).values(
                    queries_made=func.coalesce(User.queries_made, 0) + 1,
                    ai_tokens_used=func.coalesce(User.ai_tokens_used, 0) + response.tokens_used,
                ))
                answer_status = getattr(response, "status", None)
                await _audit_query(
                    db, "query.abstain" if answer_status == "insufficient_evidence" else "query.answer", user_id,
                    subjects, provider=provider, model=response.model_used, latency_ms=response.latency_ms,
                    answer_status=answer_status,
                )
                await db.commit()
            return response
    except ProviderError as exc:
        await _audit_query(db, "query.answer", user_id, subjects, outcome="failure", provider=provider,
                           error_category=exc.code)
        await db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
    except QueryLimitReached as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from None
    except (litellm.AuthenticationError, litellm.BadRequestError, litellm.NotFoundError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI provider configuration is unavailable. Check the server API key and model settings.",
        ) from None
    except litellm.RateLimitError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI service rate limit reached. Please try again later.",
        )
    except (litellm.Timeout, TimeoutError):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI service timed out. Please try again later.",
        )
    except litellm.ServiceUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable. Please try again later.",
        )


@router.post("/", response_model=QueryResponse)
@limiter.limit(demo_question_limit, exempt_when=exempt_non_demo_request)
async def query_document(
    request: Request,
    payload: QueryRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    RAG-powered question answering over a specific document.

    Flow:
    1. Verify the query permission and readiness
    2. Check cache for identical question
    3. If cache miss: run RAG pipeline with pgvector + re-ranking
    4. Persist to query history
    5. Return answer with source citations
    """
    from uuid import UUID as UUIDType
    user_id = UUIDType(current_user["sub"])

    # Before the cache: a stored answer must not outlive the permission.
    doc = await require_document(db, user_id, payload.document_id, "query")

    if doc.status != DocumentStatus.ready:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document is {doc.status.value}. Please wait for processing to complete.",
        )

    # Check cache first (same question + document → return cached answer)
    query_id = uuid.uuid4()
    config = get_settings()
    primary_model = config.GROQ_GPT_OSS_MODEL if config.ENABLE_GROQ_GPT_OSS else config.LLM_MODEL
    cache_question = (
        f"v6:{user_id}:{primary_model}:{config.EMBEDDING_MODEL}:{payload.max_tokens}:" + payload.question
    )
    cached = await get_cached_answer(str(payload.document_id), cache_question) if not payload.history else None
    if cached:
        logger.info("query_cache_hit", document_id=str(payload.document_id))
        cached["from_cache"] = True
        cached["query_id"] = str(query_id)
        return QueryResponse(**cached)

    is_demo = bool(current_user.get("is_demo"))
    response = await _run_query(
        request, db, user_id, [doc], is_demo, answer_question,
        document_id=payload.document_id,
        question=payload.question,
        query_id=query_id,
        filename=doc.original_filename,
        max_tokens=payload.max_tokens,
        history=[turn.model_dump() for turn in payload.history],
    )
    if is_demo:
        return response

    # Cache the response (serialize for storage)
    cache_payload = {
        "question": response.question,
        "answer": response.answer,
        "sources": [s.model_dump() for s in response.sources],
        "model_used": response.model_used,
        "tokens_used": response.tokens_used,
        "latency_ms": response.latency_ms,
        "from_cache": True,
        "query_id": str(query_id),
        "reranked": response.reranked,
    }
    if not payload.history and response.model_used == primary_model:
        await set_cached_answer(str(payload.document_id), cache_question, cache_payload)

    return response


@router.post("/multi", response_model=MultiQueryResponse)
@limiter.limit(demo_question_limit, exempt_when=exempt_non_demo_request)
async def query_multiple_documents(
    request: Request,
    payload: MultiQueryRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Multi-Document Cross-Query & Synthesis Engine.
    Retrieves evidence across multiple documents and generates a comparative,
    provenance-attributed synthesis.
    """
    from uuid import UUID as UUIDType
    user_id = UUIDType(current_user["sub"])

    docs = await require_documents(db, user_id, payload.document_ids, "query")

    for d in docs:
        if d.status != DocumentStatus.ready:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f'Document "{d.original_filename}" is {d.status.value}. Please wait for processing to complete.',
            )

    return await _run_query(
        request, db, user_id, docs, bool(current_user.get("is_demo")), synthesize_multi_document_query,
        document_ids=payload.document_ids,
        question=payload.question,
        query_id=uuid.uuid4(),
        documents_meta=[{"id": d.id, "name": d.original_filename or d.filename} for d in docs],
        max_tokens=payload.max_tokens,
        enable_rerank=payload.enable_rerank,
    )


def _documents_of(item: QueryHistory) -> set[UUID]:
    return {UUID(str(d)) for d in [*(item.document_ids or []), item.document_id] if d}


async def _visible_history(db: AsyncSession, user_id: UUID, items) -> list[QueryHistoryItem]:
    mentioned = set().union(*(_documents_of(item) for item in items))
    allowed = set(await db.scalars(
        select(Document.id).where(Document.id.in_(mentioned), Document.id.in_(accessible_document_ids(user_id, "query")))
    )) if mentioned else set()
    # An answer that no longer names any document cannot be checked, so private mode hides it.
    private = get_settings().is_private
    return [
        entry if (documents := _documents_of(item)) <= allowed and (documents or not private)
        else entry.model_copy(update={"answer": "", "sources": [], "access_revoked": True})
        for item in items for entry in [QueryHistoryItem.model_validate(item)]
    ]


@router.get("/history", response_model=PaginatedResponse)
async def get_query_history(
    document_id: UUID = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the user's Q&A history, optionally filtered by document.

    The answer and its sources quote the documents, so they are returned only while the user may
    still question every one of them. The user's own question always stays.
    """
    from uuid import UUID as UUIDType

    from sqlalchemy import func

    user_id = UUIDType(current_user["sub"])
    base_filter = [QueryHistory.user_id == user_id]
    if document_id:
        base_filter.append(QueryHistory.document_id == document_id)

    total_result = await db.execute(
        select(func.count(QueryHistory.id)).where(*base_filter)
    )
    total = total_result.scalar()

    items_result = await db.execute(
        select(QueryHistory)
        .where(*base_filter)
        .order_by(QueryHistory.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = items_result.scalars().all()

    return PaginatedResponse(
        items=await _visible_history(db, user_id, items),
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )
