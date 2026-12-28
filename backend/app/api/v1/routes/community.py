"""
Community Safety Network & Moderation API — Phase 6 (Module 8)
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user, require_role
from app.models.user import User
from app.schemas.community import (
    CommunityCategory,
    CommunityReportCreate,
    CommunityReportCreateResponse,
    CommunityReportFlagCreate,
    CommunityReportFlagResponse,
    CommunityReportModerationResponse,
    CommunityReportPublicListResponse,
    CommunityReportPublicResponse,
    ModerationQueueResponse,
    ModerationTransitionRequest,
    ReporterIdentityResponse,
    ReporterRevealRequest,
    ReportStatus,
)
from app.services.community_service import CommunityService

router = APIRouter(prefix="/community", tags=["Community Safety Network"])

MODERATOR_ROLES = ["coordinator", "admin"]


@router.get("/reports", response_model=CommunityReportPublicListResponse)
async def list_public_reports(
    latitude: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    longitude: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    radius_km: Annotated[float, Query(ge=0.1, le=50.0)] = 10.0,
    category: Annotated[CommunityCategory | None, Query()] = None,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    db: AsyncSession = Depends(get_db),
) -> CommunityReportPublicListResponse:
    """
    Public feed of verified/resolved community safety reports.
    Never exposes reporter identity or exact coordinates for sensitive categories.
    """
    reports = await CommunityService.list_public_reports(
        db=db,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        category=category,
        report_status=status_filter,
        limit=limit,
    )
    has_geo = latitude is not None and longitude is not None
    return CommunityReportPublicListResponse(
        reports=reports,
        total=len(reports),
        radius_km=radius_km if has_geo else None,
    )


@router.get("/reports/{report_id}", response_model=CommunityReportPublicResponse)
async def get_public_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> CommunityReportPublicResponse:
    """
    Public detail view for a single verified/resolved report.
    Unverified/rejected reports return 404.
    """
    return await CommunityService.get_public_report(db=db, report_id=report_id)


@router.post(
    "/reports",
    response_model=CommunityReportCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_community_report(
    req: CommunityReportCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> CommunityReportCreateResponse:
    """
    Submit a community safety or infrastructure report.
    Rate-limited to 5 reports/hour per account. Enters `submitted` moderation queue.
    """
    report = await CommunityService.create_report(db=db, reporter=current_user, req=req)
    return CommunityReportCreateResponse(
        id=report.id,
        category=report.category,
        severity=report.severity,
        title=report.title,
        status=report.status,
        is_anonymous=report.is_anonymous,
        is_location_fuzzed=report.is_location_fuzzed,
        possible_duplicate=report.possible_duplicate_of_id is not None,
        created_at=report.created_at,
    )


@router.post("/reports/{report_id}/flag", response_model=CommunityReportFlagResponse)
async def flag_community_report(
    report_id: uuid.UUID,
    req: CommunityReportFlagCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> CommunityReportFlagResponse:
    """Flags a report for spam or abuse (one flag per user per report)."""
    flag_count = await CommunityService.flag_report(
        db=db,
        report_id=report_id,
        flagger=current_user,
        reason=req.reason,
    )
    return CommunityReportFlagResponse(
        report_id=report_id,
        flag_count=flag_count,
        message="Report flagged for moderator review.",
    )


@router.get("/moderation/queue", response_model=ModerationQueueResponse)
async def get_moderation_queue(
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    moderator: User = Depends(require_role(MODERATOR_ROLES)),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> ModerationQueueResponse:
    """Moderator-only queue ordered by flag count, severity, and submission time."""
    reports = await CommunityService.get_moderation_queue(
        db=db, status_filter=status_filter, limit=limit
    )
    return ModerationQueueResponse(reports=reports, total=len(reports))


@router.post(
    "/moderation/{report_id}/transition",
    response_model=CommunityReportModerationResponse,
)
async def transition_report_status(
    report_id: uuid.UUID,
    req: ModerationTransitionRequest,
    moderator: User = Depends(require_role(MODERATOR_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> CommunityReportModerationResponse:
    """Moderator-only status transition with mandatory audit reason."""
    return await CommunityService.transition_report(
        db=db, report_id=report_id, moderator=moderator, req=req
    )


@router.post(
    "/moderation/{report_id}/reporter",
    response_model=ReporterIdentityResponse,
)
async def reveal_reporter_identity(
    report_id: uuid.UUID,
    req: ReporterRevealRequest,
    moderator: User = Depends(require_role(MODERATOR_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> ReporterIdentityResponse:
    """
    Moderator-only audited reveal of reporter identity.
    Uses POST with JSON body so the audit reason is not logged in URL query strings.
    Persists an append-only `view_reporter` audit log entry before returning.
    """
    return await CommunityService.reveal_reporter_identity(
        db=db, report_id=report_id, moderator=moderator, reason=req.reason
    )
