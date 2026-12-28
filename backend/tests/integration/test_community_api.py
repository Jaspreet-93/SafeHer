"""Integration tests for Phase 6 Community Safety Network & Moderation API."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.community import ReportModerationAction
from app.models.user import User
from app.services.place_service import haversine_distance


async def _register_user(client: AsyncClient, email: str) -> tuple[str, uuid.UUID]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Community Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], uuid.UUID(data["user_id"])


async def _promote_role(db: AsyncSession, user_id: uuid.UUID, role: str) -> None:
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one()
    user.role = role
    await db.commit()


@pytest.mark.asyncio
async def test_submit_and_moderate_lifecycle_and_privacy_acs(
    client: AsyncClient, db_session: AsyncSession
):
    reporter_token, _ = await _register_user(client, "reporter1@example.com")
    mod_token, mod_id = await _register_user(client, "mod1@example.com")
    await _promote_role(db_session, mod_id, "coordinator")

    exact_lat, exact_lng = 28.6139, 77.2090

    # 1. Submit harassment report (anonymous default)
    create_res = await client.post(
        "/api/v1/community/reports",
        json={
            "category": "harassment",
            "severity": "high",
            "title": "Verbal harassment near bus stop",
            "description": "Group loitering and harassing commuters after 8pm.",
            "latitude": exact_lat,
            "longitude": exact_lng,
            "is_anonymous": True,
        },
        headers={"Authorization": f"Bearer {reporter_token}"},
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    report_id = created["id"]
    assert created["status"] == "submitted"
    assert created["is_location_fuzzed"] is True
    assert created["possible_duplicate"] is False

    # 2. Unverified report must NOT appear in public feed or detail (404)
    pub_list_before = await client.get("/api/v1/community/reports")
    assert pub_list_before.status_code == 200
    assert all(r["id"] != report_id for r in pub_list_before.json()["reports"])

    pub_detail_before = await client.get(f"/api/v1/community/reports/{report_id}")
    assert pub_detail_before.status_code == 404

    # 3. Moderator moves report submitted -> under_review -> verified
    t1 = await client.post(
        f"/api/v1/community/moderation/{report_id}/transition",
        json={"to_status": "under_review", "reason": "Triaging report details."},
        headers={"Authorization": f"Bearer {mod_token}"},
    )
    assert t1.status_code == 200
    assert t1.json()["status"] == "under_review"

    t2 = await client.post(
        f"/api/v1/community/moderation/{report_id}/transition",
        json={"to_status": "verified", "reason": "Corroborated with local patrol log."},
        headers={"Authorization": f"Bearer {mod_token}"},
    )
    assert t2.status_code == 200
    assert t2.json()["status"] == "verified"

    # 4. Privacy AC: public detail omits reporter identity AND fuzzes harassment coords
    pub_detail = await client.get(f"/api/v1/community/reports/{report_id}")
    assert pub_detail.status_code == 200
    body = pub_detail.json()
    assert "reporter_id" not in body
    assert "reporter_email" not in body
    assert body["is_location_fuzzed"] is True
    assert body["source_label"] == "Community Report — User Submitted"

    displaced_m = haversine_distance(
        exact_lat, exact_lng, body["latitude"], body["longitude"]
    ) * 1000.0
    assert displaced_m >= 190.0, f"Expected >= 200m fuzzing, got {displaced_m:.1f}m"

    # 5. Moderator can resolve verified report
    t3 = await client.post(
        f"/api/v1/community/moderation/{report_id}/transition",
        json={"to_status": "resolved", "reason": "Patrol unit assigned."},
        headers={"Authorization": f"Bearer {mod_token}"},
    )
    assert t3.status_code == 200
    assert t3.json()["status"] == "resolved"

    # 6. Audit Log AC: moderator revealing reporter identity writes append-only log (POST body)
    reveal = await client.post(
        f"/api/v1/community/moderation/{report_id}/reporter",
        json={"reason": "Investigating coordinated safety hazard"},
        headers={"Authorization": f"Bearer {mod_token}"},
    )
    assert reveal.status_code == 200
    assert reveal.json()["reporter_email"] == "reporter1@example.com"

    audit_res = await db_session.execute(
        select(ReportModerationAction).where(
            ReportModerationAction.report_id == uuid.UUID(report_id),
            ReportModerationAction.action == "view_reporter",
        )
    )
    assert audit_res.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_moderation_endpoints_reject_regular_user(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    user_token, _ = await _register_user(client, "regular@example.com")
    headers = {"Authorization": f"Bearer {user_token}"}

    q_res = await client.get("/api/v1/community/moderation/queue", headers=headers)
    assert q_res.status_code == 403

    t_res = await client.post(
        f"/api/v1/community/moderation/{uuid.uuid4()}/transition",
        json={"to_status": "verified", "reason": "Trying unauthorized approve"},
        headers=headers,
    )
    assert t_res.status_code == 403

    r_res = await client.post(
        f"/api/v1/community/moderation/{uuid.uuid4()}/reporter",
        json={"reason": "Trying unauthorized reveal"},
        headers=headers,
    )
    assert r_res.status_code == 403


@pytest.mark.asyncio
async def test_duplicate_detection_and_abuse_flagging(
    client: AsyncClient, db_session: AsyncSession
):
    reporter_token, _ = await _register_user(client, "dup_reporter@example.com")
    flagger_token, _ = await _register_user(client, "flagger@example.com")
    mod_token, mod_id = await _register_user(client, "dup_mod@example.com")
    await _promote_role(db_session, mod_id, "admin")

    payload = {
        "category": "street_lighting",
        "severity": "low",
        "title": "Broken streetlight near park gate",
        "description": "Pole #14 light has been off for three nights.",
        "latitude": 28.6315,
        "longitude": 77.2167,
    }
    first = await client.post(
        "/api/v1/community/reports",
        json=payload,
        headers={"Authorization": f"Bearer {reporter_token}"},
    )
    assert first.status_code == 201
    first_id = first.json()["id"]
    assert first.json()["possible_duplicate"] is False

    # Same category ~20m away within 24h -> flagged possible duplicate
    second = await client.post(
        "/api/v1/community/reports",
        json={**payload, "latitude": 28.63165, "longitude": 77.21675},
        headers={"Authorization": f"Bearer {reporter_token}"},
    )
    assert second.status_code == 201
    assert second.json()["possible_duplicate"] is True

    # Flag the first report once (second flag by same user must fail)
    flag1 = await client.post(
        f"/api/v1/community/reports/{first_id}/flag",
        json={"reason": "Looks like spam / duplicate"},
        headers={"Authorization": f"Bearer {flagger_token}"},
    )
    assert flag1.status_code == 200
    assert flag1.json()["flag_count"] == 1

    flag2 = await client.post(
        f"/api/v1/community/reports/{first_id}/flag",
        json={"reason": "Flagging again to test dedup"},
        headers={"Authorization": f"Bearer {flagger_token}"},
    )
    assert flag2.status_code == 422

    # Flagged report surfaces first in moderation queue
    queue = await client.get(
        "/api/v1/community/moderation/queue",
        headers={"Authorization": f"Bearer {mod_token}"},
    )
    assert queue.status_code == 200
    items = queue.json()["reports"]
    assert len(items) >= 2
    assert items[0]["id"] == first_id
    assert items[0]["flag_count"] == 1


@pytest.mark.asyncio
async def test_submission_rate_limit_enforced(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    token, _ = await _register_user(client, "spammer@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for i in range(5):
        res = await client.post(
            "/api/v1/community/reports",
            json={
                "category": "damaged_infrastructure",
                "severity": "low",
                "title": f"Broken footpath tile #{i}",
                "description": "Sidewalk slab cracked creating trip hazard.",
                "latitude": 28.60 + i * 0.01,
                "longitude": 77.20,
            },
            headers=headers,
        )
        assert res.status_code == 201, res.text

    sixth = await client.post(
        "/api/v1/community/reports",
        json={
            "category": "other",
            "severity": "low",
            "title": "Sixth report in same hour",
            "description": "Should trigger sliding-window rate limit.",
            "latitude": 28.69,
            "longitude": 77.29,
        },
        headers=headers,
    )
    assert sixth.status_code == 429
