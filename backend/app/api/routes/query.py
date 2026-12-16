"""
Query (RAG) API Routes
POST /api/v1/query/          — ask a question about a document
GET  /api/v1/query/history   — get user's query history
"""
import asyncio
import uuid
from contextlib import nullcontext
from uuid import UUID

import litellm
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.limiter import exempt_non_demo_request, limiter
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
from app.services.ai_service import answer_question, synthesize_multi_document_query
from app.services.cache_service import get_cached_answer, set_cached_answer
from app.services.stripe_service import QueryLimitReached, query_slot

router = APIRouter(prefix="/query", tags=["Q&A"])
logger = get_logger(__name__)


async def _run_query(db, user_id, is_demo, generate, **kwargs):
    """Apply identical quota, provider error and accounting rules to both routes."""
    try:
        async with nullcontext() if is_demo else query_slot(user_id, db):
            response = await asyncio.wait_for(generate(db=db, user_id=user_id, **kwargs), timeout=90)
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
                await db.commit()
            return response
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
@limiter.limit("10/hour", exempt_when=exempt_non_demo_request)
async def query_document(
    request: Request,
    payload: QueryRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    RAG-powered question answering over a specific document.

    Flow:
    1. Verify document ownership and readiness
    2. Check cache for identical question
    3. If cache miss: run RAG pipeline with pgvector + re-ranking
    4. Persist to query history
    5. Return answer with source citations
    """
    from uuid import UUID as UUIDType
    user_id = UUIDType(current_user["sub"])

    # Verify document exists and is owned by user
    result = await db.execute(
        select(Document).where(
            Document.id == payload.document_id,
            Document.user_id == user_id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.status != DocumentStatus.ready:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document is {doc.status.value}. Please wait for processing to complete.",
        )

    # Check cache first (same question + document → return cached answer)
    query_id = uuid.uuid4()
    config = get_settings()
    primary_model = config.GROQ_GPT_OSS_MODEL if config.ENABLE_GROQ_GPT_OSS else config.LLM_MODEL
    cache_question = f"v5:{primary_model}:{payload.max_tokens}:" + payload.question
    cached = await get_cached_answer(str(payload.document_id), cache_question) if not payload.history else None
    if cached:
        logger.info("query_cache_hit", document_id=str(payload.document_id))
        cached["from_cache"] = True
        cached["query_id"] = str(query_id)
        return QueryResponse(**cached)

    is_demo = bool(current_user.get("is_demo"))
    response = await _run_query(
        db, user_id, is_demo, answer_question,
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
@limiter.limit("10/hour", exempt_when=exempt_non_demo_request)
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

    # Verify all documents exist, are owned by user, and are ready
    result = await db.execute(
        select(Document).where(
            Document.id.in_(payload.document_ids),
            Document.user_id == user_id,
        )
    )
    docs = result.scalars().all()
    if len(docs) != len(payload.document_ids):
        found_ids = {d.id for d in docs}
        missing = [str(did) for did in payload.document_ids if did not in found_ids]
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"One or more documents not found or unauthorized: {', '.join(missing)}",
        )

    for d in docs:
        if d.status != DocumentStatus.ready:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f'Document "{d.original_filename}" is {d.status.value}. Please wait for processing to complete.',
            )

    return await _run_query(
        db, user_id, bool(current_user.get("is_demo")), synthesize_multi_document_query,
        document_ids=payload.document_ids,
        question=payload.question,
        query_id=uuid.uuid4(),
        documents_meta=[{"id": d.id, "name": d.original_filename or d.filename} for d in docs],
        max_tokens=payload.max_tokens,
        enable_rerank=payload.enable_rerank,
    )


@router.get("/history", response_model=PaginatedResponse)
async def get_query_history(
    document_id: UUID = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the user's Q&A history, optionally filtered by document."""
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
        items=[QueryHistoryItem.model_validate(q) for q in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )
