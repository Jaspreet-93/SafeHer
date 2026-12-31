import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.organization import AuditLog
from app.models.user import User


async def _register_and_token(client: AsyncClient, db_session: AsyncSession, email: str, role: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Admin WA Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201
    if role != "user":
        u = (await db_session.execute(select(User).where(User.email == email))).scalar_one()
        u.role = role
        await db_session.commit()
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        return login.json()["access_token"]
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_whatsapp_admin_requires_admin_role(client: AsyncClient, db_session: AsyncSession):
    user_token = await _register_and_token(client, db_session, "plain_wa@example.com", "user")
    res = await client.get(
        "/api/v1/admin/whatsapp/status",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_whatsapp_admin_configure_never_leaks_secret_and_disconnects(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    monkeypatch.setattr(settings, "WHATSAPP_PROVIDER", "mock")
    monkeypatch.setattr(settings, "WHATSAPP_ACCESS_TOKEN", None)
    monkeypatch.setattr(settings, "WHATSAPP_PHONE_NUMBER_ID", None)

    admin_token = await _register_and_token(client, db_session, "boss_wa@example.com", "admin")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Attach credentials
    cfg = await client.post(
        "/api/v1/admin/whatsapp/configure",
        json={
            "phone_number_id": "998877665544",
            "access_token": "EAAG_SUPER_SECRET_TOKEN",
            "template_name": "safeher_sos_alert",
        },
        headers=headers,
    )
    assert cfg.status_code == 200, cfg.text
    body = cfg.json()
    assert body["connected"] is True
    assert body["token_configured"] is True
    assert body["phone_number_id"] == "998877665544"
    assert "EAAG_SUPER_SECRET_TOKEN" not in cfg.text

    # 2. Audit log recorded
    logs = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "whatsapp.configured")
        )
    ).scalars().all()
    assert len(logs) == 1

    # 3. Disconnect cleanly reverts to mock
    disc = await client.post("/api/v1/admin/whatsapp/disconnect", headers=headers)
    assert disc.status_code == 200
    assert disc.json()["connected"] is False
    assert disc.json()["provider"] == "mock"
