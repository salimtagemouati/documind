"""Stripe billing routes. Only the signature-verified webhook accepts anonymous writes."""

from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter
from app.core.security import ensure_not_demo, get_current_user
from app.db.database import get_db
from app.services.stripe_service import (
    BillingUnavailable,
    create_checkout_session,
    create_portal_session,
    get_subscription_status,
    handle_webhook,
    payments_enabled,
    sync_subscription,
)

router = APIRouter(prefix="/billing", tags=["Billing"])


@contextmanager
def billing_errors():
    try:
        yield
    except BillingUnavailable:
        raise HTTPException(status_code=503, detail="Billing unavailable. Retry shortly.") from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/config")
async def billing_config():
    """Expose only whether the server has enough Stripe config for checkout."""
    return {"payments_enabled": payments_enabled()}


@router.post("/sync")
@limiter.limit("6/minute")
async def sync_billing(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Recover a missed webhook for the authenticated customer only."""
    ensure_not_demo(current_user)
    with billing_errors():
        return await sync_subscription(current_user["sub"], db)


@router.post("/checkout")
async def create_checkout(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ensure_not_demo(current_user)
    with billing_errors():
        return {"checkout_url": await create_checkout_session(current_user["sub"], db)}


@router.post("/portal")
async def manage_subscription(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ensure_not_demo(current_user)
    with billing_errors():
        return {"portal_url": await create_portal_session(current_user["sub"], db)}


@router.get("/status")
async def billing_status(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    with billing_errors():
        return await get_subscription_status(current_user["sub"], db)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Stripe webhook endpoint. Called by Stripe to notify us of
    subscription events. Signature is verified using the webhook secret.

    This endpoint is NOT authenticated via JWT — Stripe signs it instead.
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    if not sig_header:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe signature header",
        )

    with billing_errors():
        return await handle_webhook(payload, sig_header, db)
