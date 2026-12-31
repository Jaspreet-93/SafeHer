import hashlib
import hmac
import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.contact import EmergencyContact
from app.models.incident import EmergencyIncident, EmergencyNotification


def _sign_meta(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def _create_wa_notification(
    client: AsyncClient, db_session: AsyncSession, wamid: str
) -> uuid.UUID:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"wa_{uuid.uuid4().hex[:6]}@example.com",
            "password": "StrongPassword123!",
            "full_name": "WA Tester",
            "terms_consent": True,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    sos = await client.post(
        "/api/v1/incidents/sos",
        json={"latitude": 30.9, "longitude": 75.85, "grace_period_seconds": 0},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert sos.status_code == 201
    inc_id = uuid.UUID(sos.json()["id"])
    incident = (
        await db_session.execute(
            select(EmergencyIncident).where(EmergencyIncident.id == inc_id)
        )
    ).scalar_one()

    contact = EmergencyContact(
        user_id=incident.user_id,
        name="WA Friend",
        phone_number="9876543210",
        relationship="friend",
        priority=1,
        location_permission="always",
        is_verified=True,
        is_active=True,
    )
    db_session.add(contact)
    await db_session.flush()

    notif = EmergencyNotification(
        incident_id=incident.id,
        contact_id=contact.id,
        channel="whatsapp",
        status="sent",
        recipient_address="9876543210",
        message_body="SOS",
        provider_message_id=wamid,
        secure_ack_token=uuid.uuid4().hex,
    )
    db_session.add(notif)
    await db_session.commit()
    await db_session.refresh(notif)
    return notif.id


@pytest.mark.asyncio
async def test_whatsapp_webhook_verification_handshake(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_WEBHOOK_VERIFY_TOKEN", "verify-secret-123")

    bad = await client.get(
        "/api/v1/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "999"},
    )
    assert bad.status_code == 403

    ok = await client.get(
        "/api/v1/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "verify-secret-123",
            "hub.challenge": "challenge-xyz",
        },
    )
    assert ok.status_code == 200
    assert ok.text == "challenge-xyz"


@pytest.mark.asyncio
async def test_whatsapp_webhook_rejects_missing_or_invalid_signature(
    client: AsyncClient, monkeypatch
):
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", "meta-app-secret")
    body = json.dumps({"entry": []}).encode("utf-8")

    missing = await client.post("/api/v1/webhooks/whatsapp", content=body)
    assert missing.status_code == 401

    forged = await client.post(
        "/api/v1/webhooks/whatsapp",
        content=body,
        headers={"X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert forged.status_code == 401


@pytest.mark.asyncio
async def test_whatsapp_webhook_updates_delivered_and_failed_statuses(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    secret = "meta-app-secret-test"
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", secret)

    n1 = await _create_wa_notification(client, db_session, "wamid.DELIV1")
    n2 = await _create_wa_notification(client, db_session, "wamid.FAIL1")

    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "statuses": [
                                {"id": "wamid.DELIV1", "status": "delivered"},
                                {
                                    "id": "wamid.FAIL1",
                                    "status": "failed",
                                    "errors": [{"title": "Recipient not on WhatsApp"}],
                                },
                            ]
                        }
                    }
                ]
            }
        ]
    }
    raw = json.dumps(payload).encode("utf-8")
    res = await client.post(
        "/api/v1/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": _sign_meta(raw, secret), "Content-Type": "application/json"},
    )
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "updated": 2}

    row1 = (
        await db_session.execute(
            select(EmergencyNotification).where(EmergencyNotification.id == n1)
        )
    ).scalar_one()
    row2 = (
        await db_session.execute(
            select(EmergencyNotification).where(EmergencyNotification.id == n2)
        )
    ).scalar_one()
    assert row1.status == "delivered"
    assert row1.delivered_at is not None
    assert row2.status == "failed"
    assert row2.failure_reason == "Recipient not on WhatsApp"
