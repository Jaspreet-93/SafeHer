"""Integration & safety tests for Phase 11 Subscriptions, Entitlements & Payment Webhooks."""

import hashlib
import hmac
import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.billing import PaymentEvent
from app.services.entitlement_service import NEVER_GATED_FEATURES, EntitlementService


def _sign(body_bytes: bytes) -> str:
    return hmac.new(
        settings.WEBHOOK_SECRET.encode("utf-8"), body_bytes, hashlib.sha256
    ).hexdigest()


async def _register(client: AsyncClient, email: str) -> tuple[str, str]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Billing Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], data["user_id"]


def test_emergency_features_are_never_paywalled():
    for plan in ("free", "premium", "organization"):
        for sub_status in ("active", "past_due", "cancelled"):
            for feature in NEVER_GATED_FEATURES:
                assert EntitlementService.check(feature, plan, sub_status) is True, (
                    f"CRITICAL SAFETY VIOLATION: {feature} gated on {plan}/{sub_status}"
                )
    assert EntitlementService.check("extended_history", "free", "active") is False
    assert EntitlementService.check("extended_history", "premium", "active") is True
    assert EntitlementService.check("extended_history", "premium", "past_due") is False


@pytest.mark.asyncio
async def test_payment_webhook_hmac_idempotency_and_lifecycle(
    client: AsyncClient, db_session: AsyncSession
):
    token, user_id = await _register(client, "payer@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Default free plan keeps emergency entitlements enabled
    me_before = (await client.get("/api/v1/billing/me", headers=headers)).json()
    assert me_before["plan_code"] == "free"
    assert me_before["entitlements"]["sos"] is True
    assert me_before["entitlements"]["call_112"] is True
    assert me_before["entitlements"]["extended_history"] is False

    # 2. Mock checkout
    checkout = await client.post(
        "/api/v1/billing/checkout",
        json={"plan_code": "premium"},
        headers=headers,
    )
    assert checkout.status_code == 200
    assert checkout.json()["is_mock"] is True

    # 3. Invalid webhook signature rejected (401)
    evt_id = f"evt_{uuid.uuid4().hex[:12]}"
    raw_body = json.dumps(
        {
            "provider_event_id": evt_id,
            "user_id": user_id,
            "plan_code": "premium",
            "amount_paise": 19900,
            "status": "succeeded",
        }
    ).encode("utf-8")
    bad = await client.post(
        "/api/v1/webhooks/payments",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": "bad"},
    )
    assert bad.status_code == 401

    # 4. Valid signed webhook activates premium
    sig = _sign(raw_body)
    ok1 = await client.post(
        "/api/v1/webhooks/payments",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": sig},
    )
    assert ok1.status_code == 200
    assert ok1.json()["status"] == "processed"

    # 5. Replaying same webhook is idempotent (exactly 1 PaymentEvent row!)
    ok2 = await client.post(
        "/api/v1/webhooks/payments",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": sig},
    )
    assert ok2.status_code == 200
    assert ok2.json()["status"] == "ignored_duplicate"

    evt_count = (
        await db_session.execute(
            select(func.count(PaymentEvent.id)).where(
                PaymentEvent.provider_event_id == evt_id
            )
        )
    ).scalar_one()
    assert evt_count == 1

    # 6. Cancel marks cancel_at_period_end while preserving emergency access
    cancelled = (await client.post("/api/v1/billing/cancel", headers=headers)).json()
    assert cancelled["cancel_at_period_end"] is True
    assert cancelled["entitlements"]["sos"] is True
