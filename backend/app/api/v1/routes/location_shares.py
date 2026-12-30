import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.schemas.location_share import (
    LocationShareCreatedResponse,
    LocationShareCreateRequest,
    LocationSharePingRequest,
    LocationShareSummary,
    SharedLocationViewResponse,
)
from app.services.location_share_service import LocationShareService

router = APIRouter(prefix="/location", tags=["Location Sharing Sessions"])


@router.post("/shares", response_model=LocationShareCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_location_share(
    req: LocationShareCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> LocationShareCreatedResponse:
    return await LocationShareService.create_session(db, current_user, req)


@router.get("/shares", response_model=list[LocationShareSummary])
async def list_my_location_shares(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[LocationShareSummary]:
    return await LocationShareService.list_sessions(db, current_user.id)


@router.post("/shares/{session_id}/ping", response_model=LocationShareSummary)
async def ping_location_share(
    session_id: uuid.UUID,
    req: LocationSharePingRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> LocationShareSummary:
    return await LocationShareService.push_ping(db, current_user.id, session_id, req)


@router.delete("/shares/{session_id}", response_model=LocationShareSummary)
async def revoke_location_share(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> LocationShareSummary:
    return await LocationShareService.revoke_session(db, current_user.id, session_id)


@router.post("/shares/stop-all")
async def stop_all_location_shares(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int | str]:
    revoked = await LocationShareService.stop_all(db, current_user.id)
    return {"status": "stopped_all", "revoked_count": revoked}


@router.post("/geolocate-google")
async def geolocate_via_google(
    _current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    """
    Server-side proxy to Google Geolocation API (keeps API key off the frontend).
    Used as an explicit fallback when browser GPS is unavailable or times out.
    Returns HTTP 503 honestly when GOOGLE_GEOLOCATION_API_KEY / GOOGLE_MAPS_API_KEY is absent.
    """
    api_key = settings.effective_google_geo_key
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google Geolocation API key is not configured. Set GOOGLE_GEOLOCATION_API_KEY "
                "(or GOOGLE_MAPS_API_KEY) in backend/.env to enable server-side Google location fallback."
            ),
        )

    url = f"https://www.googleapis.com/geolocation/v1/geolocate?key={api_key}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(url, json={"considerIp": True})
        if res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Google Geolocation API returned HTTP {res.status_code}.",
            )
        data = res.json()
        loc = data.get("location") or {}
        lat = loc.get("lat")
        lng = loc.get("lng")
        if lat is None or lng is None:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Google Geolocation API response did not include coordinates.",
            )
        return {
            "latitude": float(lat),
            "longitude": float(lng),
            "accuracy_m": float(data.get("accuracy", 0.0)),
            "source": "google_geolocation",
            "is_approximate": True,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to contact Google Geolocation API: {exc}",
        ) from exc


@router.post("/geolocate-ip")
async def geolocate_via_ip(request: Request) -> dict[str, Any]:
    """
    Free, no-API-key approximate IP geolocation fallback (city/ISP accuracy ONLY — NOT live GPS).
    Used only when browser geolocation and Google Geolocation API are unavailable.
    Never invents fake hardcoded coordinates; returns HTTP 502 when external providers fail.
    """
    client_ip = ""
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        candidate = fwd.split(",")[0].strip()
        if candidate and candidate not in ("127.0.0.1", "::1", "localhost"):
            client_ip = candidate
    elif request.client and request.client.host not in ("127.0.0.1", "::1", "localhost"):
        client_ip = request.client.host

    now_iso = datetime.now(timezone.utc).isoformat()
    ipwho_url = f"https://ipwho.is/{client_ip}" if client_ip else "https://ipwho.is/"
    ipapi_url = f"https://ipapi.co/{client_ip}/json/" if client_ip else "https://ipapi.co/json/"

    async with httpx.AsyncClient(timeout=6.0) as client:
        # Provider 1: ipwho.is
        try:
            r1 = await client.get(ipwho_url)
            if r1.status_code == 200:
                d1 = r1.json()
                if d1.get("success") is not False and d1.get("latitude") is not None and d1.get("longitude") is not None:
                    return {
                        "latitude": float(d1["latitude"]),
                        "longitude": float(d1["longitude"]),
                        "accuracy_m": 10000.0,
                        "city": d1.get("city"),
                        "region": d1.get("region"),
                        "country": d1.get("country"),
                        "source": "ip_approximate",
                        "is_approximate": True,
                        "recorded_at": now_iso,
                    }
        except Exception:
            pass

        # Provider 2: ipapi.co fallback
        try:
            r2 = await client.get(ipapi_url, headers={"User-Agent": "SafeHer/0.1"})
            if r2.status_code == 200:
                d2 = r2.json()
                if d2.get("latitude") is not None and d2.get("longitude") is not None:
                    return {
                        "latitude": float(d2["latitude"]),
                        "longitude": float(d2["longitude"]),
                        "accuracy_m": 10000.0,
                        "city": d2.get("city"),
                        "region": d2.get("region"),
                        "country": d2.get("country_name"),
                        "source": "ip_approximate",
                        "is_approximate": True,
                        "recorded_at": now_iso,
                    }
        except Exception:
            pass

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Approximate IP geolocation providers are unreachable. Enable browser location or enter coordinates manually.",
    )


@router.get("/shared/{raw_token}", response_model=SharedLocationViewResponse)
async def view_shared_location(
    raw_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SharedLocationViewResponse:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return await LocationShareService.view_shared(db, raw_token, ip_address=ip, user_agent=ua)
