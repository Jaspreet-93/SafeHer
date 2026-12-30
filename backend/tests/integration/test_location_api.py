"""Integration tests for Phase 5 live location tracking API."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.incident import EmergencyIncident
from app.models.place import SafePlace

# ── Fixtures ──────────────────────────────────────────────────────────────────

async def _register_and_login(client: AsyncClient, email: str) -> tuple[str, uuid.UUID]:
    """Helper: register a user and return (access_token, user_id)."""
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "TestPass123!",
            "full_name": "Tracker Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201
    data = res.json()
    return data["access_token"], uuid.UUID(data["user_id"])


async def _create_incident(
    client: AsyncClient, token: str, lat: float = 28.6139, lng: float = 77.2090
) -> dict:
    """Helper: trigger an SOS incident and return the response JSON."""
    res = await client.post(
        "/api/v1/incidents/sos",
        json={
            "latitude": lat,
            "longitude": lng,
            "accuracy_meters": 15.0,
            "idempotency_key": str(uuid.uuid4()),
            "grace_period_seconds": 0,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _seed_safe_place(db: AsyncSession, lat: float, lng: float) -> SafePlace:
    place = SafePlace(
        name="Test Police Station",
        category="police_station",
        latitude=lat,
        longitude=lng,
        is_24_7=True,
        is_verified=True,
        verified_by="Test",
    )
    db.add(place)
    await db.commit()
    await db.refresh(place)
    return place


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_push_location_ping_success(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    token, _ = await _register_and_login(client, "loc_push@example.com")
    incident = await _create_incident(client, token)
    incident_id = incident["id"]

    res = await client.post(
        f"/api/v1/incidents/{incident_id}/location",
        json={"latitude": 28.6139, "longitude": 77.2090, "sequence": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["latitude"] == pytest.approx(28.6139)
    assert data["sequence"] == 1
    assert data["incident_id"] == incident_id


@pytest.mark.asyncio
async def test_push_ping_annotates_nearest_safe_place(
    client: AsyncClient, db_session: AsyncSession
):
    """Pings within 20 km of a safe place should be annotated with its ID."""
    await _seed_safe_place(db_session, lat=28.6315, lng=77.2167)  # ~2.6km from India Gate

    token, _ = await _register_and_login(client, "loc_annotate@example.com")
    incident = await _create_incident(client, token, lat=28.6129, lng=77.2295)

    res = await client.post(
        f"/api/v1/incidents/{incident['id']}/location",
        json={"latitude": 28.6129, "longitude": 77.2295, "sequence": 0},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["nearest_safe_place_id"] is not None
    assert data["nearest_safe_place_distance_km"] is not None
    assert data["nearest_safe_place_distance_km"] < 5.0  # Should be ~2.6 km


@pytest.mark.asyncio
async def test_push_ping_requires_authentication(client: AsyncClient):
    res = await client.post(
        f"/api/v1/incidents/{uuid.uuid4()}/location",
        json={"latitude": 28.6, "longitude": 77.2, "sequence": 0},
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_get_latest_location_via_share_token(
    client: AsyncClient, db_session: AsyncSession
):
    token, _ = await _register_and_login(client, "loc_share@example.com")
    incident_data = await _create_incident(client, token)
    incident_id = incident_data["id"]

    # Push a ping
    await client.post(
        f"/api/v1/incidents/{incident_id}/location",
        json={"latitude": 28.6200, "longitude": 77.2100, "sequence": 5},
        headers={"Authorization": f"Bearer {token}"},
    )

    # Fetch the incident's share_token from DB
    from sqlalchemy import select
    result = await db_session.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == uuid.UUID(incident_id))
    )
    incident_obj = result.scalar_one()
    share_token = str(incident_obj.share_token)

    # Contact reads latest location using share token (no auth header)
    res = await client.get(
        f"/api/v1/incidents/{incident_id}/location/latest",
        params={"share_token": share_token},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["sequence"] == 5
    assert data["latitude"] == pytest.approx(28.6200)


@pytest.mark.asyncio
async def test_get_latest_location_denied_without_token(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    token, _ = await _register_and_login(client, "loc_deny@example.com")
    incident_data = await _create_incident(client, token)
    incident_id = incident_data["id"]

    await client.post(
        f"/api/v1/incidents/{incident_id}/location",
        json={"latitude": 28.6, "longitude": 77.2, "sequence": 0},
        headers={"Authorization": f"Bearer {token}"},
    )

    # No token, no auth → 403
    res = await client.get(f"/api/v1/incidents/{incident_id}/location/latest")
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_location_trail_ordered_oldest_first(
    client: AsyncClient, db_session: AsyncSession
):
    token, _ = await _register_and_login(client, "loc_trail@example.com")
    incident_data = await _create_incident(client, token)
    incident_id = incident_data["id"]

    # Push 5 pings in order
    for seq in range(5):
        await client.post(
            f"/api/v1/incidents/{incident_id}/location",
            json={"latitude": 28.6 + seq * 0.001, "longitude": 77.2, "sequence": seq},
            headers={"Authorization": f"Bearer {token}"},
        )

    # Get share token
    from sqlalchemy import select
    result = await db_session.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == uuid.UUID(incident_id))
    )
    share_token = str(result.scalar_one().share_token)

    res = await client.get(
        f"/api/v1/incidents/{incident_id}/location/trail",
        params={"share_token": share_token},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_pings"] == 5

    sequences = [u["sequence"] for u in data["updates"]]
    assert sequences == sorted(sequences), "Trail must be oldest-first"


@pytest.mark.asyncio
async def test_route_safety_score_computed(
    client: AsyncClient, db_session: AsyncSession
):
    await _seed_safe_place(db_session, lat=28.6315, lng=77.2167)

    token, _ = await _register_and_login(client, "loc_safety@example.com")
    incident_data = await _create_incident(client, token, lat=28.6129, lng=77.2295)
    incident_id = incident_data["id"]

    # Push 3 pings near the safe place
    for seq in range(3):
        await client.post(
            f"/api/v1/incidents/{incident_id}/location",
            json={"latitude": 28.6129 + seq * 0.001, "longitude": 77.2295, "sequence": seq},
            headers={"Authorization": f"Bearer {token}"},
        )

    from sqlalchemy import select
    result = await db_session.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == uuid.UUID(incident_id))
    )
    share_token = str(result.scalar_one().share_token)

    res = await client.get(
        f"/api/v1/incidents/{incident_id}/location/safety",
        params={"share_token": share_token},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_pings"] == 3
    assert 0.0 <= data["safety_score"] <= 100.0
    assert data["avg_distance_to_safe_place_km"] is not None
    assert data["min_distance_to_safe_place_km"] <= data["avg_distance_to_safe_place_km"]


@pytest.mark.asyncio
async def test_route_safety_score_no_pings(
    client: AsyncClient, db_session: AsyncSession
):
    token, _ = await _register_and_login(client, "loc_empty@example.com")
    incident_data = await _create_incident(client, token)
    incident_id = incident_data["id"]

    from sqlalchemy import select
    result = await db_session.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == uuid.UUID(incident_id))
    )
    share_token = str(result.scalar_one().share_token)

    res = await client.get(
        f"/api/v1/incidents/{incident_id}/location/safety",
        params={"share_token": share_token},
    )
    assert res.status_code == 200
    data = res.json()
    # Neutral score when no pings yet
    assert data["total_pings"] == 0
    assert data["safety_score"] == pytest.approx(50.0)


@pytest.mark.asyncio
async def test_sse_stream_uses_async_engine_and_emits_ping(
    client: AsyncClient, db_session: AsyncSession
):
    """Regression test: SSE stream must wrap sync bind in AsyncEngine and yield pings."""
    import json

    from sqlalchemy import select

    from app.api.v1.routes.location import stream_location_sse

    token, _ = await _register_and_login(client, "loc_sse@example.com")
    incident_data = await _create_incident(client, token)
    incident_id = incident_data["id"]

    await client.post(
        f"/api/v1/incidents/{incident_id}/location",
        json={"latitude": 30.912, "longitude": 75.853, "sequence": 1},
        headers={"Authorization": f"Bearer {token}"},
    )

    result = await db_session.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == uuid.UUID(incident_id))
    )
    share_token = str(result.scalar_one().share_token)

    class _FakeRequest:
        def __init__(self) -> None:
            self.calls = 0

        async def is_disconnected(self) -> bool:
            self.calls += 1
            return self.calls > 1

    response = await stream_location_sse(
        incident_id=uuid.UUID(incident_id),
        request=_FakeRequest(),  # type: ignore[arg-type]
        share_token=share_token,
        poll_interval_s=1.0,
        db=db_session,
    )
    assert response.media_type == "text/event-stream"

    chunks: list[str] = []
    async for chunk in response.body_iterator:
        chunks.append(chunk if isinstance(chunk, str) else chunk.decode("utf-8"))

    assert any("event: connected" in c for c in chunks)
    data_lines = [c for c in chunks if c.startswith("data: {")]
    assert len(data_lines) == 1
    payload = json.loads(data_lines[0].removeprefix("data: ").strip())
    assert payload["latitude"] == pytest.approx(30.912)
    assert payload["sequence"] == 1
