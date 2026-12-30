from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models.user import User


@pytest.mark.asyncio
async def test_google_geolocation_requires_auth_and_fails_honestly_without_key(
    db_session, client: AsyncClient, monkeypatch
):
    monkeypatch.setattr(settings, "GOOGLE_GEOLOCATION_API_KEY", None)
    monkeypatch.setattr(settings, "GOOGLE_MAPS_API_KEY", None)

    assert (await client.post("/api/v1/location/geolocate-google")).status_code == 401

    user = User(
        email="geo_test@example.com",
        hashed_password=hash_password("Pass12345!"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token = create_access_token(str(user.id), role="user")

    res_missing = await client.post(
        "/api/v1/location/geolocate-google",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_missing.status_code == 503
    assert "GOOGLE_GEOLOCATION_API_KEY" in res_missing.json()["detail"]

    # Mock successful Google Geolocation API response when key is configured
    monkeypatch.setattr(settings, "GOOGLE_GEOLOCATION_API_KEY", "test-google-key")
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"location": {"lat": 30.7333, "lng": 76.7794}, "accuracy": 1200}

    with patch("app.api.v1.routes.location_shares.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post.return_value = fake_resp
        mock_cls.return_value.__aenter__.return_value = mock_client

        res_ok = await client.post(
            "/api/v1/location/geolocate-google",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert res_ok.status_code == 200
    body = res_ok.json()
    assert body["latitude"] == 30.7333
    assert body["longitude"] == 76.7794
    assert body["accuracy_m"] == 1200.0
    assert body["source"] == "google_geolocation"
    assert body["is_approximate"] is True


@pytest.mark.asyncio
async def test_ip_approximate_geolocation_fallback(client: AsyncClient):
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "success": True,
        "latitude": 30.7333,
        "longitude": 76.7794,
        "city": "Chandigarh",
        "region": "Chandigarh",
        "country": "India",
    }

    with patch("app.api.v1.routes.location_shares.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = fake_resp
        mock_cls.return_value.__aenter__.return_value = mock_client

        res = await client.post("/api/v1/location/geolocate-ip")

    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "ip_approximate"
    assert body["is_approximate"] is True
    assert body["city"] == "Chandigarh"
    assert body["accuracy_m"] == 10000.0
