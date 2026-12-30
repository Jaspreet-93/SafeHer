import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.integrations.routing.osrm_provider import OsrmRoutingProvider
from app.models.community import CommunityReport
from app.models.guardian import Journey, JourneyCheckin
from app.models.incident import EmergencyIncident
from app.models.place import SafePlace
from app.models.user import User


@pytest.mark.asyncio
async def test_route_analysis_evidence_based_and_fuzzed_reports(
    db_session: AsyncSession, client: AsyncClient
):
    user = User(
        email="route_user@example.com",
        hashed_password=hash_password("StrongPass123!"),
        role="user",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token = create_access_token(str(user.id), role="user")

    # Seed one verified SafePlace right on the corridor and one unverified (must not be counted)
    db_session.add_all(
        [
            SafePlace(
                name="Connaught Place Police Post",
                category="police_station",
                latitude=28.622,
                longitude=77.213,
                is_verified=True,
                is_24_7=True,
            ),
            SafePlace(
                name="Unverified Entry",
                category="pharmacy",
                latitude=28.622,
                longitude=77.213,
                is_verified=False,
                is_24_7=False,
            ),
        ]
    )
    # Seed one verified report whose exact coord is FAR away, but fuzzed display coord is ON the corridor
    # (proves we read ONLY display_latitude/display_longitude)
    db_session.add(
        CommunityReport(
            reporter_id=user.id,
            title="Fuzzed Corridor Report",
            category="harassment",
            severity="medium",
            status="verified",
            description="Verified report with fuzzed coordinates",
            latitude=29.0,
            longitude=78.0,
            display_latitude=28.622,
            display_longitude=77.213,
        )
    )
    await db_session.commit()

    res = await client.post(
        "/api/v1/routes/analyze",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "origin_lat": 28.6139,
            "origin_lng": 77.2090,
            "dest_lat": 28.6315,
            "dest_lng": 77.2167,
            "corridor_radius_m": 500,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["is_mock_geometry"] is True
    assert len(body["routes"]) == 3

    direct = body["routes"][0]
    assert direct["verified_safe_places_count"] == 1
    assert direct["verified_community_reports_count"] == 1
    assert "not label routes as safe or dangerous" in body["evidence_notice"].lower()
    # Must not emit binary safe/dangerous route label keys
    assert "safety_label" not in direct
    assert "is_safe" not in direct


@pytest.mark.asyncio
async def test_osrm_provider_parses_real_response_via_mock_transport():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 2450,
                        "duration": 420,
                        "geometry": {"coordinates": [[77.209, 28.6139], [77.2167, 28.6315]]},
                    }
                ]
            },
        )

    provider = OsrmRoutingProvider(
        base_url="http://osrm.test",
        transport=httpx.MockTransport(handler),
    )
    routes = await provider.get_routes(28.6139, 77.2090, 28.6315, 77.2167)
    assert len(routes) == 1
    assert routes[0].is_mock_geometry is False
    assert routes[0].source == "osrm"
    assert routes[0].distance_km == 2.45
    assert routes[0].duration_minutes == 7.0


@pytest.mark.asyncio
async def test_safety_trends_rbac_and_cohort_suppression(
    db_session: AsyncSession, client: AsyncClient
):
    admin = User(
        email="analytics_admin@example.com",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
        is_verified=True,
    )
    member = User(
        email="analytics_member@example.com",
        hashed_password=hash_password("MemberPass123!"),
        role="user",
        is_active=True,
        is_verified=True,
    )
    db_session.add_all([admin, member])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(member)

    now = datetime.now(timezone.utc)
    # Only 3 incidents (< 5 cohort floor) -> must be suppressed
    for i in range(3):
        db_session.add(
            EmergencyIncident(
                user_id=member.id,
                idempotency_key=f"trend-small-{i}-{uuid.uuid4()}",
                latitude=28.61,
                longitude=77.20,
                status="active",
                triggered_at=now,
            )
        )
    # 5 verified street_lighting reports (>= 5 floor) -> must be visible
    for i in range(5):
        db_session.add(
            CommunityReport(
                reporter_id=member.id,
                title=f"Street Light Outage {i}",
                category="street_lighting",
                severity="low",
                status="verified",
                description=f"Outage {i}",
                latitude=28.61,
                longitude=77.20,
                display_latitude=28.61,
                display_longitude=77.20,
                created_at=now,
            )
        )
    await db_session.commit()

    user_token = create_access_token(str(member.id), role="user")
    admin_token = create_access_token(str(admin.id), role="admin")

    assert (
        await client.get(
            "/api/v1/analytics/safety-trends",
            headers={"Authorization": f"Bearer {user_token}"},
        )
    ).status_code == 403

    res = await client.get(
        "/api/v1/analytics/safety-trends?window_days=30",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["sos_suppressed"] is True
    assert data["sos_total"] is None
    lighting = next(b for b in data["verified_reports_by_category"] if b["label"] == "street_lighting")
    assert lighting["suppressed"] is False
    assert lighting["count"] == 5
    # Must contain zero PII/coordinate keys
    assert "latitude" not in str(data)
    assert "email" not in str(data)


@pytest.mark.asyncio
async def test_journey_signals_owner_only_and_heuristics(
    db_session: AsyncSession, client: AsyncClient
):
    owner = User(
        email="sig_owner@example.com",
        hashed_password=hash_password("Pass12345!"),
        role="user",
        is_active=True,
    )
    other = User(
        email="sig_other@example.com",
        hashed_password=hash_password("Pass12345!"),
        role="user",
        is_active=True,
    )
    db_session.add_all([owner, other])
    await db_session.commit()
    await db_session.refresh(owner)
    await db_session.refresh(other)

    now = datetime.now(timezone.utc)
    journey = Journey(
        user_id=owner.id,
        title="Late Return",
        destination_label="Hostel",
        status="active",
        checkin_interval_minutes=15,
        grace_window_minutes=5,
        next_checkin_due_at=now - timedelta(minutes=10),
        last_location_at=now - timedelta(minutes=25),
    )
    db_session.add(journey)
    await db_session.flush()
    db_session.add_all(
        [
            JourneyCheckin(
                journey_id=journey.id,
                status="ok",
                latitude=28.6139,
                longitude=77.2090,
                recorded_at=now - timedelta(minutes=30),
            ),
            JourneyCheckin(
                journey_id=journey.id,
                status="ok",
                latitude=29.6139,  # ~111 km jump in 5 min
                longitude=77.2090,
                recorded_at=now - timedelta(minutes=25),
            ),
        ]
    )
    await db_session.commit()

    owner_token = create_access_token(str(owner.id), role="user")
    other_token = create_access_token(str(other.id), role="user")

    # IDOR blocked with 404
    assert (
        await client.get(
            f"/api/v1/journeys/{journey.id}/signals",
            headers={"Authorization": f"Bearer {other_token}"},
        )
    ).status_code == 404

    res = await client.get(
        f"/api/v1/journeys/{journey.id}/signals",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert res.status_code == 200
    body = res.json()
    signal_types = {s["signal_type"] for s in body["signals"]}
    assert "overdue_checkin" in signal_types
    assert "stale_location" in signal_types
    assert "unusual_location_jump" in signal_types
    assert "not a prediction" in body["disclaimer"].lower()
