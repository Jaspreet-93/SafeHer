import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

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


@router.get("/shared/{raw_token}", response_model=SharedLocationViewResponse)
async def view_shared_location(
    raw_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SharedLocationViewResponse:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return await LocationShareService.view_shared(db, raw_token, ip_address=ip, user_agent=ua)
