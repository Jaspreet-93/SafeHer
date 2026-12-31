"""
Phase 5 — Live Location Tracking API
"""

import asyncio
import json
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import UnauthorizedException
from app.core.security import decode_access_token, get_current_user
from app.models.incident import EmergencyIncident
from app.models.user import User
from app.schemas.location import (
    LocationPushRequest,
    LocationTrailResponse,
    LocationUpdateResponse,
    RouteSafetyScore,
)
from app.services.location_service import LocationService

router = APIRouter(prefix="/incidents/{incident_id}/location", tags=["live-tracking"])

_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_PREFIX}/auth/login",
    auto_error=False,
)


async def get_optional_user(
    token: Annotated[str | None, Depends(_oauth2)],
    db: AsyncSession = Depends(get_db),
) -> "User | None":
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user_id: str | None = payload.get("sub")
        if not user_id:
            return None
        parsed_id = uuid.UUID(user_id)
    except (UnauthorizedException, ValueError):
        return None
    result = await db.execute(select(User).where(User.id == parsed_id, User.is_active.is_(True)))
    return result.scalar_one_or_none()


async def _get_incident_or_404(db: AsyncSession, incident_id: uuid.UUID) -> EmergencyIncident:
    result = await db.execute(
        select(EmergencyIncident).where(EmergencyIncident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return incident


def _valid_share_token(incident: EmergencyIncident, share_token: str | None) -> bool:
    if not share_token:
        return False
    return secrets.compare_digest(share_token, str(incident.share_token))


async def _resolve_viewer(
    incident: EmergencyIncident,
    current_user: "User | None",
    share_token: str | None,
) -> None:
    if current_user and current_user.id == incident.user_id:
        return
    if _valid_share_token(incident, share_token):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Provide a valid share_token or authenticate as the incident owner.",
    )


@router.post("", response_model=LocationUpdateResponse, status_code=status.HTTP_201_CREATED)
async def push_location_ping(
    incident_id: uuid.UUID,
    req: LocationPushRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LocationUpdateResponse:
    """Victim's device pushes a GPS ping. Annotated with nearest safe place."""
    incident = await _get_incident_or_404(db, incident_id)
    if incident.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the incident owner can push location updates.")
    update = await LocationService.push_ping(db=db, incident_id=incident_id, user_id=current_user.id, req=req)
    return LocationUpdateResponse.model_validate(update)


@router.get("/latest", response_model=LocationUpdateResponse)
async def get_latest_location(
    incident_id: uuid.UUID,
    share_token: Annotated[str | None, Query()] = None,
    db: AsyncSession = Depends(get_db),
    current_user: "User | None" = Depends(get_optional_user),
) -> LocationUpdateResponse:
    """Latest GPS ping. Owner (JWT) or contact (share_token)."""
    incident = await _get_incident_or_404(db, incident_id)
    await _resolve_viewer(incident, current_user, share_token)
    update = await LocationService.get_latest_ping(db, incident_id)
    if not update:
        raise HTTPException(status_code=404, detail="No location data yet.")
    return LocationUpdateResponse.model_validate(update)


@router.get("/trail", response_model=LocationTrailResponse)
async def get_location_trail(
    incident_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    share_token: Annotated[str | None, Query()] = None,
    db: AsyncSession = Depends(get_db),
    current_user: "User | None" = Depends(get_optional_user),
) -> LocationTrailResponse:
    """Full breadcrumb trail, oldest-first. Owner or contact."""
    incident = await _get_incident_or_404(db, incident_id)
    await _resolve_viewer(incident, current_user, share_token)
    trail = await LocationService.get_trail(db, incident_id, limit=limit)
    return LocationTrailResponse(
        incident_id=incident_id,
        total_pings=len(trail),
        updates=[LocationUpdateResponse.model_validate(u) for u in trail],
        incident_status=incident.status,
        trigger_latitude=incident.latitude,
        trigger_longitude=incident.longitude,
        trigger_accuracy_m=incident.accuracy_meters,
        trigger_timestamp=incident.location_timestamp,
    )


@router.get("/safety", response_model=RouteSafetyScore)
async def get_route_safety_score(
    incident_id: uuid.UUID,
    share_token: Annotated[str | None, Query()] = None,
    db: AsyncSession = Depends(get_db),
    current_user: "User | None" = Depends(get_optional_user),
) -> RouteSafetyScore:
    """Route Safety Score 0–100 + nearest safe place ever visited."""
    incident = await _get_incident_or_404(db, incident_id)
    await _resolve_viewer(incident, current_user, share_token)
    return await LocationService.compute_route_safety(db, incident_id)


@router.get("/stream")
async def stream_location_sse(
    incident_id: uuid.UUID,
    request: Request,
    share_token: Annotated[str | None, Query()] = None,
    poll_interval_s: Annotated[float, Query(ge=1.0, le=10.0)] = 2.0,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    SSE live feed. Auth via ?share_token (EventSource can't send headers).
    Stream: data: {JSON}\\n\\n  |  event: connected  |  : heartbeat
    """
    incident = await _get_incident_or_404(db, incident_id)
    if not _valid_share_token(incident, share_token):
        raise HTTPException(status_code=403, detail="Valid share_token required.")

    # Capture the underlying Engine (AsyncSession.get_bind() returns a sync Engine/Connection)
    # and release the request-scoped session before entering the long-lived SSE loop.
    raw_bind = db.get_bind()
    sync_engine = raw_bind.engine if isinstance(raw_bind, Connection) else raw_bind
    session_factory = async_sessionmaker(
        bind=AsyncEngine(sync_engine),
        class_=AsyncSession,
        expire_on_commit=False,
    )
    await db.close()

    last_sequence = -1

    async def event_generator():
        nonlocal last_sequence
        yield 'event: connected\ndata: {"status": "tracking"}\n\n'
        while True:
            if await request.is_disconnected():
                break
            async with session_factory() as poll_db:
                trail = await LocationService.get_trail(poll_db, incident_id, limit=200)
                for ping in [p for p in trail if p.sequence > last_sequence]:
                    payload = await LocationService.format_sse_event(ping)
                    yield f"data: {json.dumps(payload)}\n\n"
                    last_sequence = ping.sequence
            yield ": heartbeat\n\n"
            await asyncio.sleep(poll_interval_s)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
