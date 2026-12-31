"""Integration tests for standalone expiring Location Sharing Sessions (Module 4)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token
from app.models.location_share import LocationShareAccessLog, LocationSharingSession


async def _register(client: AsyncClient, email: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Share Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_hashed_token_viewer_log_stale_flag_and_revoke(
    client: AsyncClient, db_session: AsyncSession
):
    token = await _register(client, "sharer@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create 15m session
    created = (
        await client.post(
            "/api/v1/location/shares",
            json={
                "label": "Walk home",
                "message": "Taking main road home",
                "duration_mode": "15m",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "accuracy_m": 10.0,
            },
            headers=headers,
        )
    ).json()
    raw_token = created["share_token"]
    session_id = uuid.UUID(created["id"])
    assert created["message"] == "Taking main road home"

    # 2. Token MUST be stored hashed, never plaintext
    db_row = (
        await db_session.execute(
            select(LocationSharingSession).where(LocationSharingSession.id == session_id)
        )
    ).scalar_one()
    assert db_row.token_hash != raw_token
    assert db_row.token_hash == hash_token(raw_token)

    # 3. Public viewer read returns location + message + logs access
    view1 = await client.get(f"/api/v1/location/shared/{raw_token}")
    assert view1.status_code == 200
    assert view1.json()["latitude"] == pytest.approx(28.6139)
    assert view1.json()["message"] == "Taking main road home"
    assert view1.json()["is_stale"] is False

    log_count = (
        await db_session.execute(
            select(func.count(LocationShareAccessLog.id)).where(
                LocationShareAccessLog.session_id == session_id
            )
        )
    ).scalar_one()
    assert log_count == 1

    # 4. Simulate stale GPS fix (10 minutes old) -> is_stale MUST be True
    db_row.last_location_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    await db_session.commit()
    stale_view = (await client.get(f"/api/v1/location/shared/{raw_token}")).json()
    assert stale_view["is_stale"] is True
    assert "STALE" in stale_view["status_notice"]

    # 5. Immediate revoke -> 410 Gone with zero coordinates
    rev = await client.delete(f"/api/v1/location/shares/{session_id}", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["is_active"] is False

    gone = await client.get(f"/api/v1/location/shared/{raw_token}")
    assert gone.status_code == 410
    assert "latitude" not in gone.text


@pytest.mark.asyncio
async def test_expired_link_stop_all_and_idor(
    client: AsyncClient, db_session: AsyncSession
):
    tok_a = await _register(client, "share_a@example.com")
    tok_b = await _register(client, "share_b@example.com")
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    s1 = (
        await client.post(
            "/api/v1/location/shares",
            json={"label": "Manual 1", "duration_mode": "manual", "latitude": 28.6, "longitude": 77.2},
            headers=headers_a,
        )
    ).json()
    s2 = (
        await client.post(
            "/api/v1/location/shares",
            json={"label": "Short 30m", "duration_mode": "30m"},
            headers=headers_a,
        )
    ).json()

    # IDOR check: User B cannot ping or revoke User A's session
    assert (
        await client.post(
            f"/api/v1/location/shares/{s1['id']}/ping",
            json={"latitude": 28.7, "longitude": 77.3},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/location/shares/{s1['id']}", headers=headers_b)
    ).status_code == 404

    # Expire s2 manually in DB -> returns 410 Gone
    row_s2 = (
        await db_session.execute(
            select(LocationSharingSession).where(LocationSharingSession.id == uuid.UUID(s2["id"]))
        )
    ).scalar_one()
    row_s2.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    await db_session.commit()
    assert (await client.get(f"/api/v1/location/shared/{s2['share_token']}")).status_code == 410

    # stop-all revokes s1 immediately
    stop = await client.post("/api/v1/location/shares/stop-all", headers=headers_a)
    assert stop.status_code == 200
    assert (await client.get(f"/api/v1/location/shared/{s1['share_token']}")).status_code == 410
