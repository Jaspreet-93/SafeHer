import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.integrations.mock.email import mock_email_provider
from app.models.contact import EmergencyContact
from app.models.email import EmailDeliveryLog
from app.models.user import User


@pytest.mark.asyncio
async def test_sos_and_im_safe_notify_officer_and_admins_idempotently(
    db_session: AsyncSession, client: AsyncClient, monkeypatch
):
    mock_email_provider.reset()
    monkeypatch.setattr(settings, "SAFETY_OFFICER_EMAIL", "officer@safety.example")

    admin = User(
        email="hq_admin@safety.example",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
    )
    user = User(
        email="sos_officer_user@example.com",
        hashed_password=hash_password("Pass12345!"),
        role="user",
        is_active=True,
    )
    db_session.add_all([admin, user])
    await db_session.commit()
    await db_session.refresh(user)

    # Trusted contact WITH email & sos_only permission must receive parallel email
    rel_ok = EmergencyContact(
        user_id=user.id,
        name="Sister",
        phone_number="+919876543211",
        email="sister@family.example",
        location_permission="sos_only",
        is_active=True,
    )
    # Trusted contact WITH permission='none' must NOT receive location email
    rel_none = EmergencyContact(
        user_id=user.id,
        name="NoLoc",
        phone_number="+919876543212",
        email="noloc@family.example",
        location_permission="none",
        is_active=True,
    )
    db_session.add_all([rel_ok, rel_none])
    await db_session.commit()
    token = create_access_token(str(user.id), role="user")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Triggering & cancelling during countdown (never activated) must send ZERO officer emails
    countdown = await client.post(
        "/api/v1/incidents/sos",
        headers=headers,
        json={
            "idempotency_key": "officer-countdown-cancel",
            "latitude": 30.9120,
            "longitude": 75.8538,
            "grace_period_seconds": 5,
        },
    )
    assert countdown.status_code == 201
    await client.post(
        f"/api/v1/incidents/{countdown.json()['id']}/cancel",
        headers=headers,
        json={"cancel_reason": "Accidental tap"},
    )
    assert (await db_session.execute(select(EmailDeliveryLog))).scalars().all() == []

    # 2. Activated SOS notifies BOTH SAFETY_OFFICER_EMAIL and active admin idempotently
    created = await client.post(
        "/api/v1/incidents/sos",
        headers=headers,
        json={
            "idempotency_key": "officer-sos-test-1",
            "latitude": 30.9120,
            "longitude": 75.8538,
            "grace_period_seconds": 0,
        },
    )
    assert created.status_code == 201
    inc_id = created.json()["id"]

    # Re-activating must not duplicate
    await client.post(f"/api/v1/incidents/{inc_id}/activate", headers=headers)

    sos_logs = (
        await db_session.execute(
            select(EmailDeliveryLog).where(EmailDeliveryLog.template_key == "sos_alert")
        )
    ).scalars().all()
    assert {row.recipient_email for row in sos_logs} == {
        "officer@safety.example",
        "hq_admin@safety.example",
        "sister@family.example",
    }
    assert len(sos_logs) == 3
    # Verify family contact info and live tracking link are included in officer SOS email
    officer_sos = next(row for row in sos_logs if row.recipient_email == "officer@safety.example")
    assert "Sister" in officer_sos.html_body
    assert "+919876543211" in officer_sos.html_body
    assert "/track?incident=" in officer_sos.html_body

    # 3. Marking "I'm Safe" (resolve) sends sos_safe_update to officer, admin, and consented contact
    resolved = await client.post(
        f"/api/v1/incidents/{inc_id}/resolve",
        headers=headers,
        json={"resolution_notes": "Reached home safely"},
    )
    assert resolved.status_code == 200

    safe_logs = (
        await db_session.execute(
            select(EmailDeliveryLog).where(EmailDeliveryLog.template_key == "sos_safe_update")
        )
    ).scalars().all()
    assert {row.recipient_email for row in safe_logs} == {
        "officer@safety.example",
        "hq_admin@safety.example",
        "sister@family.example",
    }
    assert all(row.status == "sent" for row in safe_logs)
