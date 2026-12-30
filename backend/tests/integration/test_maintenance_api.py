from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, hash_token
from app.models.location_share import LocationSharingSession
from app.models.user import User
from app.services.maintenance_service import MaintenanceService


@pytest.mark.asyncio
async def test_maintenance_endpoint_rbac_and_expired_share_cleanup(
    db_session: AsyncSession, client: AsyncClient
):
    admin = User(
        email="maint_admin@example.com",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
    )
    member = User(
        email="maint_user@example.com",
        hashed_password=hash_password("UserPass123!"),
        role="user",
        is_active=True,
    )
    db_session.add_all([admin, member])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(member)

    now = datetime.now(timezone.utc)
    expired_share = LocationSharingSession(
        user_id=member.id,
        label="Old Link",
        token_hash=hash_token("old-expired-token-123"),
        duration_mode="15m",
        expires_at=now - timedelta(minutes=5),
    )
    active_share = LocationSharingSession(
        user_id=member.id,
        label="Fresh Link",
        token_hash=hash_token("fresh-active-token-456"),
        duration_mode="1h",
        expires_at=now + timedelta(minutes=45),
    )
    db_session.add_all([expired_share, active_share])
    await db_session.commit()

    user_token = create_access_token(str(member.id), role="user")
    admin_token = create_access_token(str(admin.id), role="admin")

    assert (
        await client.post(
            "/api/v1/admin/maintenance/run",
            headers={"Authorization": f"Bearer {user_token}"},
        )
    ).status_code == 403

    res = await client.post(
        "/api/v1/admin/maintenance/run",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["all_ok"] is True
    assert body["jobs"]["expired_shares"]["result"]["expired_revoked"] == 1

    exp_row = (
        await db_session.execute(
            select(LocationSharingSession).where(LocationSharingSession.id == expired_share.id)
        )
    ).scalar_one()
    act_row = (
        await db_session.execute(
            select(LocationSharingSession).where(LocationSharingSession.id == active_share.id)
        )
    ).scalar_one()
    assert exp_row.revoked_at is not None
    assert act_row.revoked_at is None


@pytest.mark.asyncio
async def test_maintenance_isolates_job_failure(db_session: AsyncSession):
    with patch(
        "app.services.maintenance_service.EmailService.retry_due_emails",
        new=AsyncMock(side_effect=RuntimeError("Transient DB error")),
    ):
        report = await MaintenanceService.run_cycle(db_session)

    assert report["all_ok"] is False
    assert report["failed_jobs"] == ["email_retries"]
    assert report["jobs"]["email_retries"]["ok"] is False
    assert report["jobs"]["guardian"]["ok"] is True
    assert report["jobs"]["retention_purge"]["ok"] is True
    assert report["jobs"]["expired_shares"]["ok"] is True
