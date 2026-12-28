"""
Journey Guardian & Safety Timer API Routes — Modules 5 & 6
"""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user, require_role
from app.models.user import User
from app.schemas.guardian import (
    GuardianTickResult,
    JourneyCheckinRequest,
    JourneyCreateRequest,
    JourneyExtendRequest,
    JourneyResponse,
    SafetyTimerCreateRequest,
    SafetyTimerExtendRequest,
    SafetyTimerResponse,
)
from app.services.guardian_service import GuardianService

journeys_router = APIRouter(prefix="/journeys", tags=["Journey Guardian"])
timers_router = APIRouter(prefix="/timers", tags=["Safety Timers"])
guardian_admin_router = APIRouter(prefix="/guardian", tags=["Guardian Scheduler"])


# ─── Journey Guardian ─────────────────────────────────────────────────────────

@journeys_router.post("", response_model=JourneyResponse, status_code=status.HTTP_201_CREATED)
async def create_journey(
    req: JourneyCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.create_journey(db, current_user, req)
    return JourneyResponse.model_validate(journey)


@journeys_router.get("", response_model=list[JourneyResponse])
async def list_journeys(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[JourneyResponse]:
    journeys = await GuardianService.list_journeys(db, current_user.id)
    return [JourneyResponse.model_validate(j) for j in journeys]


@journeys_router.get("/{journey_id}", response_model=JourneyResponse)
async def get_journey(
    journey_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.get_journey(db, current_user.id, journey_id)
    return JourneyResponse.model_validate(journey)


@journeys_router.post("/{journey_id}/checkin", response_model=JourneyResponse)
async def checkin_journey(
    journey_id: uuid.UUID,
    req: JourneyCheckinRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.checkin_journey(db, current_user.id, journey_id, req)
    return JourneyResponse.model_validate(journey)


@journeys_router.post("/{journey_id}/extend", response_model=JourneyResponse)
async def extend_journey(
    journey_id: uuid.UUID,
    req: JourneyExtendRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.extend_journey(
        db, current_user.id, journey_id, req.extend_minutes
    )
    return JourneyResponse.model_validate(journey)


@journeys_router.post("/{journey_id}/end", response_model=JourneyResponse)
async def end_journey(
    journey_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.end_journey(db, current_user.id, journey_id)
    return JourneyResponse.model_validate(journey)


@journeys_router.post("/{journey_id}/cancel", response_model=JourneyResponse)
async def cancel_journey(
    journey_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneyResponse:
    journey = await GuardianService.cancel_journey(db, current_user.id, journey_id)
    return JourneyResponse.model_validate(journey)


# ─── Safety Timers ────────────────────────────────────────────────────────────

@timers_router.post("", response_model=SafetyTimerResponse, status_code=status.HTTP_201_CREATED)
async def create_timer(
    req: SafetyTimerCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyTimerResponse:
    timer = await GuardianService.create_timer(db, current_user, req)
    return SafetyTimerResponse.model_validate(timer)


@timers_router.get("", response_model=list[SafetyTimerResponse])
async def list_timers(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyTimerResponse]:
    timers = await GuardianService.list_timers(db, current_user.id)
    return [SafetyTimerResponse.model_validate(t) for t in timers]


@timers_router.get("/{timer_id}", response_model=SafetyTimerResponse)
async def get_timer(
    timer_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyTimerResponse:
    timer = await GuardianService.get_timer(db, current_user.id, timer_id)
    return SafetyTimerResponse.model_validate(timer)


@timers_router.post("/{timer_id}/extend", response_model=SafetyTimerResponse)
async def extend_timer(
    timer_id: uuid.UUID,
    req: SafetyTimerExtendRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyTimerResponse:
    timer = await GuardianService.extend_timer(
        db, current_user.id, timer_id, req.extend_minutes
    )
    return SafetyTimerResponse.model_validate(timer)


@timers_router.post("/{timer_id}/confirm", response_model=SafetyTimerResponse)
async def confirm_timer_safe(
    timer_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyTimerResponse:
    timer = await GuardianService.confirm_timer_safe(db, current_user.id, timer_id)
    return SafetyTimerResponse.model_validate(timer)


@timers_router.post("/{timer_id}/cancel", response_model=SafetyTimerResponse)
async def cancel_timer(
    timer_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyTimerResponse:
    timer = await GuardianService.cancel_timer(db, current_user.id, timer_id)
    return SafetyTimerResponse.model_validate(timer)


# ─── Admin / Worker Tick Endpoint ─────────────────────────────────────────────

@guardian_admin_router.post(
    "/process-due",
    response_model=GuardianTickResult,
    dependencies=[Depends(require_role("admin"))],
)
async def process_due_guardian_events(
    db: AsyncSession = Depends(get_db),
) -> GuardianTickResult:
    """Admin/cron hook running server-side prompt & single-shot escalation evaluation."""
    return await GuardianService.process_due_events(db)
