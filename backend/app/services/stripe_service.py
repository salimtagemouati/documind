"""Stripe checkout, subscription reconciliation and local quota enforcement."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from time import time
from uuid import UUID

import stripe
from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.models import Document, User

settings = get_settings()
logger = get_logger(__name__)


class BillingUnavailable(Exception):
    """A temporary failure. Never return provider details to the caller."""


def payments_enabled() -> bool:
    return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_PRICE_ID_PRO and settings.STRIPE_WEBHOOK_SECRET)


async def _provider(request):
    try:
        return await asyncio.wait_for(request, timeout=8)
    except (stripe.StripeError, asyncio.TimeoutError) as exc:
        logger.warning("billing_unavailable", error_type=type(exc).__name__)
        raise BillingUnavailable from exc


async def _current_subscription(customer_id: str) -> tuple[str | None, str]:
    # Stripe's default list excludes canceled subscriptions. Prefer an active
    # match even if a newer checkout is still awaiting payment.
    subscriptions = await stripe.Subscription.list_async(
        api_key=settings.STRIPE_SECRET_KEY,
        customer=customer_id,
        price=settings.STRIPE_PRICE_ID_PRO,
        limit=100,
    )
    pending = (None, "inactive")
    async for subscription in subscriptions.auto_paging_iter():
        data = subscription.to_dict()
        if data["customer"] != customer_id:
            raise BillingUnavailable
        if data["status"] in {"canceled", "incomplete_expired"}:
            continue
        if data["status"] == "active":
            return data["id"], "active"
        if pending[0] is None:
            pending = (data["id"], data["status"])
    return pending


async def reconcile_customer(customer_id: str, db: AsyncSession) -> bool:
    """Treat signed events as prompts to read current state, regardless of delivery order."""
    if not payments_enabled():
        raise BillingUnavailable
    # Serialize refreshes for this customer on PostgreSQL. Bound the entire
    # provider read (including pagination) so an outage releases the row lock.
    user = await db.scalar(
        select(User)
        .where(User.stripe_customer_id == customer_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not user:
        return False
    subscription_id, status = await _provider(_current_subscription(customer_id))
    user.stripe_subscription_id = subscription_id
    user.subscription_status = status
    user.subscription_tier = "pro" if status == "active" else "free"
    await db.commit()
    return True


async def sync_subscription(user_id: str, db: AsyncSession) -> dict:
    customer_id = await db.scalar(select(User.stripe_customer_id).where(User.id == UUID(user_id)))
    if customer_id:
        await reconcile_customer(customer_id, db)
    return await get_subscription_status(user_id, db)


async def create_checkout_session(user_id: str, db: AsyncSession) -> str:
    if not payments_enabled():
        raise BillingUnavailable
    user = await db.get(User, UUID(user_id))
    if not user:
        raise ValueError("User not found")

    customer_id = user.stripe_customer_id
    if customer_id:
        status = await sync_subscription(user_id, db)
        if status["has_subscription"]:
            raise ValueError("You already have a subscription. Manage it in the billing portal.")
    else:
        customer = await _provider(
            stripe.Customer.create_async(
                api_key=settings.STRIPE_SECRET_KEY,
                email=user.email,
                metadata={"documind_user_id": user_id},
                idempotency_key=f"customer-{user_id}",
            )
        )
        customer_id = customer.id
        user.stripe_customer_id = customer_id
        await db.commit()

    session = await _provider(
        stripe.checkout.Session.create_async(
            api_key=settings.STRIPE_SECRET_KEY,
            idempotency_key=f"checkout-{user_id}-{int(time()) // 60}",
            customer=customer_id,
            mode="subscription",
            line_items=[{"price": settings.STRIPE_PRICE_ID_PRO, "quantity": 1}],
            success_url=f"{settings.FRONTEND_URL}/billing?status=success",
            cancel_url=f"{settings.FRONTEND_URL}/billing?status=canceled",
            metadata={"documind_user_id": user_id},
            subscription_data={"metadata": {"documind_user_id": user_id}},
        )
    )
    return session.url


SYNC_EVENTS = {
    "checkout.session.completed",
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
    "customer.subscription.paused",
    "customer.subscription.resumed",
    "invoice.paid",
    "invoice.payment_failed",
}


async def handle_webhook(payload: bytes, sig_header: str, db: AsyncSession) -> dict:
    if not payments_enabled():
        raise BillingUnavailable
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET).to_dict()
    except stripe.SignatureVerificationError:
        raise ValueError("Invalid webhook signature") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Invalid webhook payload") from None

    event_type = event.get("type")
    processed = False
    if isinstance(event_type, str) and event_type in SYNC_EVENTS:
        try:
            customer_id = event["data"]["object"].get("customer")
        except (KeyError, TypeError, AttributeError):
            raise ValueError("Invalid webhook payload") from None
        if isinstance(customer_id, str) and customer_id:
            processed = await reconcile_customer(customer_id, db)
    return {"event_type": event_type, "status": "processed" if processed else "ignored"}


async def get_subscription_status(user_id: str, db: AsyncSession) -> dict:
    """
    Get the current subscription status for a user.
    Returns subscription info for the billing page.
    """
    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("User not found")

    # Calculate remaining quotas
    docs_used = await db.scalar(select(func.count(Document.id)).where(Document.user_id == user.id))
    queries_today = _get_daily_query_count(user)

    is_pro = user.subscription_tier == "pro" and user.subscription_status == "active"

    return {
        "tier": user.subscription_tier or "free",
        "status": user.subscription_status or "inactive",
        "stripe_customer_id": user.stripe_customer_id,
        "has_subscription": bool(user.stripe_subscription_id),
        "limits": {
            "documents": {
                "used": docs_used,
                "limit": None if is_pro else settings.STRIPE_FREE_DOC_LIMIT,
                "remaining": None if is_pro else max(0, settings.STRIPE_FREE_DOC_LIMIT - docs_used),
            },
            "queries_per_day": {
                "used": queries_today,
                "limit": None if is_pro else settings.STRIPE_FREE_QUERY_LIMIT,
                "remaining": None if is_pro else max(0, settings.STRIPE_FREE_QUERY_LIMIT - queries_today),
            },
        },
        "is_pro": is_pro,
    }


async def create_portal_session(user_id: str, db: AsyncSession) -> str:
    """
    Create a Stripe Customer Portal session for managing subscription.
    Returns the portal URL.
    """
    if not settings.STRIPE_SECRET_KEY:
        raise BillingUnavailable

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.stripe_customer_id:
        raise ValueError("No Stripe customer found. Subscribe first.")

    session = await _provider(
        stripe.billing_portal.Session.create_async(
            api_key=settings.STRIPE_SECRET_KEY,
            customer=user.stripe_customer_id,
            return_url=f"{settings.FRONTEND_URL}/billing",
        )
    )
    return session.url


# ─── Tier enforcement helpers ─────────────────────────────────────────────────
def _get_daily_query_count(user: User) -> int:
    """Get the user's query count for today, resetting if it's a new day."""
    today = datetime.now(timezone.utc).date()
    if user.daily_queries_date and user.daily_queries_date.date() == today:
        return user.daily_queries_count or 0
    return 0


async def check_document_limit(user_id: str, db: AsyncSession) -> None:
    """
    Check if the user can upload another document.
    Raises ValueError if the free tier limit is reached.
    """
    # Serialize concurrent uploads per owner until the new pending document is
    # committed. Pending/failed documents also occupy storage slots.
    result = await db.execute(select(User).where(User.id == UUID(user_id)).with_for_update())
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("User not found")

    is_pro = user.subscription_tier == "pro" and user.subscription_status == "active"
    if is_pro:
        return  # No limits for pro users

    doc_count = await db.scalar(select(func.count(Document.id)).where(Document.user_id == user.id))
    if doc_count >= settings.STRIPE_FREE_DOC_LIMIT:
        raise ValueError(
            f"Free tier limit reached: {settings.STRIPE_FREE_DOC_LIMIT} documents. Delete a document to free a slot."
        )


class QueryLimitReached(Exception):
    """The daily free allowance is exhausted."""


@asynccontextmanager
async def query_slot(user_id: UUID, db: AsyncSession):
    """Reserve before generation without holding a row lock during provider I/O."""
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today = and_(User.daily_queries_date >= start, User.daily_queries_date < start + timedelta(days=1))
    used = case((today, func.coalesce(User.daily_queries_count, 0)), else_=0)
    pro = and_(User.subscription_tier == "pro", User.subscription_status == "active")
    result = await db.execute(
        update(User)
        .where(User.id == user_id, or_(pro, used < settings.STRIPE_FREE_QUERY_LIMIT))
        .values(daily_queries_count=used + 1, daily_queries_date=now)
        .returning(User.id)
        .execution_options(synchronize_session=False)
    )
    if result.scalar_one_or_none() is None:
        await db.rollback()
        raise QueryLimitReached(
            f"Free tier daily limit reached: {settings.STRIPE_FREE_QUERY_LIMIT} queries/day. "
            "Your daily allowance resets at midnight UTC."
        )
    await db.commit()
    try:
        yield
    except BaseException:
        # Include request cancellation. Never refund yesterday's query against today.
        await db.rollback()
        await db.execute(
            update(User)
            .where(User.id == user_id, today, User.daily_queries_count > 0)
            .values(daily_queries_count=User.daily_queries_count - 1)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        raise
