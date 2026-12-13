"""Exercise the pinned SDK's real signature verification with a stubbed subscription list."""

import hmac
import json
from secrets import token_hex
from time import time
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
import stripe

from app.core.security import create_access_token
from app.models.models import User
from app.services.stripe_service import settings

pytestmark = pytest.mark.asyncio
BASE = "/api/v1/billing"


def subscriptions(*statuses):
    return stripe.ListObject.construct_from(
        {
            "object": "list",
            "has_more": False,
            "data": [
                {"object": "subscription", "id": f"sub_{i}", "customer": "cus_linden", "status": status}
                for i, status in enumerate(statuses)
            ],
        },
        None,
    )


@pytest_asyncio.fixture
async def account(db_session, monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", token_hex())
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", token_hex())
    monkeypatch.setattr(settings, "STRIPE_PRICE_ID_PRO", "price_linden")
    lookup = AsyncMock(return_value=subscriptions("active"))
    monkeypatch.setattr(stripe.Subscription, "list_async", lookup)
    user = User(id=uuid4(), email="account@example.com", hashed_password="unused", stripe_customer_id="cus_linden")
    db_session.add(user)
    await db_session.commit()
    return user, lookup, {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


def signed_event(kind, customer="cus_linden"):
    payload = json.dumps(
        {
            "id": "evt_example",
            "object": "event",
            "type": kind,
            "data": {"object": {"object": "subscription", "customer": customer, "status": "canceled"}},
        }
    ).encode()
    timestamp = int(time())
    digest = hmac.digest(settings.STRIPE_WEBHOOK_SECRET.encode(), f"{timestamp}.".encode() + payload, "sha256")
    return {"content": payload, "headers": {"stripe-signature": f"t={timestamp},v1={digest.hex()}"}}


async def test_duplicate_and_late_events_use_current_plan(async_client, account):
    user, lookup, _ = account
    lookup.return_value = subscriptions("past_due", "active")
    event = signed_event("customer.subscription.deleted")
    for _ in range(2):
        result = await async_client.post(f"{BASE}/webhook", **event)
        assert result.json()["status"] == "processed"
        assert (user.subscription_tier, user.stripe_subscription_id) == ("pro", "sub_1")
    assert lookup.await_args.kwargs["customer"] == "cus_linden"
    assert lookup.await_args.kwargs["price"] == "price_linden"

    lookup.return_value = subscriptions()
    await async_client.post(f"{BASE}/webhook", **signed_event("checkout.session.completed"))
    assert (user.subscription_tier, user.stripe_subscription_id) == ("free", None)


async def test_recover_payment_and_missed_webhook(async_client, account):
    user, lookup, headers = account
    lookup.return_value = subscriptions("past_due")
    await async_client.post(f"{BASE}/webhook", **signed_event("invoice.payment_failed"))
    assert (user.subscription_tier, user.subscription_status) == ("free", "past_due")
    lookup.return_value = subscriptions("active")
    result = await async_client.post(f"{BASE}/sync", headers=headers, json={"customer": "cus_other"})
    assert result.json()["is_pro"]
    assert lookup.await_args.kwargs["customer"] == "cus_linden"
    assert (await async_client.post(f"{BASE}/checkout", headers=headers)).status_code == 400


async def test_invalid_signature_unlinked_customer_and_unrelated_events(async_client, account):
    user, lookup, _ = account
    event = signed_event("invoice.paid")
    event["content"] += b" "
    assert (await async_client.post(f"{BASE}/webhook", **event)).status_code == 400
    for event in (signed_event("invoice.paid", "cus_other"), signed_event("invoice.created")):
        assert (await async_client.post(f"{BASE}/webhook", **event)).json()["status"] == "ignored"
    lookup.assert_not_called()
    assert user.subscription_tier == "free"


async def test_provider_outage_keeps_last_plan_and_requests_retry(async_client, account):
    user, lookup, _ = account
    await async_client.post(f"{BASE}/webhook", **signed_event("invoice.paid"))
    lookup.side_effect = stripe.APIConnectionError("private diagnostic")
    result = await async_client.post(f"{BASE}/webhook", **signed_event("customer.subscription.updated"))
    assert result.status_code == 503
    assert "private diagnostic" not in result.text
    assert user.subscription_tier == "pro"


async def test_partial_configuration_disables_checkout(async_client, account, monkeypatch):
    _, lookup, headers = account
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", "")
    assert (await async_client.get(f"{BASE}/config")).json() == {"payments_enabled": False}
    assert (await async_client.post(f"{BASE}/checkout", headers=headers)).status_code == 503
    lookup.assert_not_called()


async def test_checkout_and_portal_use_saved_customer(async_client, account, monkeypatch, db_session):
    user, _, headers = account
    user.stripe_customer_id = None
    await db_session.commit()
    customer = AsyncMock(return_value=stripe.Customer.construct_from({"id": "cus_new"}, None))
    checkout = AsyncMock(return_value=stripe.checkout.Session.construct_from({"url": "https://example.com/new"}, None))
    portal = AsyncMock(
        return_value=stripe.billing_portal.Session.construct_from({"url": "https://example.com/me"}, None)
    )
    monkeypatch.setattr(stripe.Customer, "create_async", customer)
    monkeypatch.setattr(stripe.checkout.Session, "create_async", checkout)
    monkeypatch.setattr(stripe.billing_portal.Session, "create_async", portal)
    assert (await async_client.post(f"{BASE}/checkout", headers=headers)).json()["checkout_url"].endswith("/new")
    assert customer.await_args.kwargs["email"] == user.email
    assert checkout.await_args.kwargs["customer"] == user.stripe_customer_id == "cus_new"
    assert (await async_client.post(f"{BASE}/portal", headers=headers)).json()["portal_url"].endswith("/me")
    assert portal.await_args.kwargs["customer"] == "cus_new"
