import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.integrations.mock.email import mock_email_provider
from app.models.email import EmailDeliveryLog
from app.models.user import User


@pytest.mark.asyncio
async def test_sos_activation_notifies_safety_officer_email_idempotently(
    db_session: AsyncSession, client: AsyncClient, monkeypatch
):
    mock_email_provider.reset()
    monkeypatch.setattr(settings, "SAFETY_OFFICER_EMAIL", "officer@safety.example")

    user = User(
        email="sos_officer_user@example.com",
        hashed_password=hash_password("Pass12345!"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token = create_access_token(str(user.id), role="user")
    headers = {"Authorization": f"Bearer {token}"}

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

    # Re-activating same incident must not duplicate officer email
    await client.post(f"/api/v1/incidents/{inc_id}/activate", headers=headers)

    logs = (
        await db_session.execute(
            select(EmailDeliveryLog).where(
                EmailDeliveryLog.recipient_email == "officer@safety.example",
                EmailDeliveryLog.template_key == "sos_alert",
            )
        )
    ).scalars().all()
    assert len(logs) == 1
    assert logs[0].status == "sent"  # Honest [MOCK] acceptance status, never delivered
