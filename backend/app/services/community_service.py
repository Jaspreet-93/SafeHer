"""
Community Safety Network & Moderation Service — Phase 6 (Module 8)

Guarantees:
  • Sensitive categories (e.g., `harassment`) are deterministically displaced
    200–320 m from exact coordinates so public APIs never leak exact locations
    and repeated reads cannot be averaged to triangulate the source.
  • Public APIs never expose reporter identity (`reporter_id`, email, name).
  • Moderation state transitions follow an explicit state machine.
  • Every moderator transition and reporter-identity view appends to
    `report_moderation_actions`.
"""

import hashlib
import math
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException, SafeHerException, ValidationException
from app.core.logging import logger
from app.models.community import (
    SENSITIVE_CATEGORIES,
    CommunityReport,
    ReportAbuseFlag,
    ReportModerationAction,
)
from app.models.user import User
from app.schemas.community import (
    CommunityReportCreate,
    CommunityReportModerationResponse,
    CommunityReportPublicResponse,
    ModerationActionResponse,
    ModerationTransitionRequest,
    ReporterIdentityResponse,
)
from app.services.place_service import EARTH_RADIUS_KM, bounding_box, haversine_distance

# ─── Constants ────────────────────────────────────────────────────────────────

MAX_REPORTS_PER_HOUR = 5
DUPLICATE_RADIUS_KM = 0.1  # 100 m
DUPLICATE_WINDOW_HOURS = 24
PUBLIC_STATUSES = frozenset({"verified", "resolved"})

# Fuzz displacement range for sensitive categories (metres)
FUZZ_MIN_METRES = 200.0
FUZZ_MAX_METRES = 320.0

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "submitted": frozenset({"under_review", "verified", "rejected"}),
    "under_review": frozenset({"verified", "rejected"}),
    "verified": frozenset({"resolved", "rejected"}),
    "rejected": frozenset({"under_review"}),
    "resolved": frozenset(),
}

ACTION_BY_STATUS: dict[str, str] = {
    "under_review": "start_review",
    "verified": "verify",
    "rejected": "reject",
    "resolved": "resolve",
}


# ─── Privacy & State Machine Helpers ──────────────────────────────────────────

def compute_display_coordinates(
    latitude: float,
    longitude: float,
    category: str,
    seed: str,
) -> tuple[float, float, bool]:
    """
    Computes public display coordinates for a community report.

    For sensitive categories (`harassment`), applies a deterministic polar offset
    between 200 m and 320 m keyed by `seed`. Returns `(display_lat, display_lng, is_fuzzed)`.
    """
    if category not in SENSITIVE_CATEGORIES:
        return latitude, longitude, False

    digest = hashlib.sha256(f"{seed}:{category}".encode()).digest()
    bearing_unit = int.from_bytes(digest[0:4], "big") / (2**32)
    dist_unit = int.from_bytes(digest[4:8], "big") / (2**32)

    bearing = bearing_unit * 2.0 * math.pi
    distance_km = (FUZZ_MIN_METRES + dist_unit * (FUZZ_MAX_METRES - FUZZ_MIN_METRES)) / 1000.0

    lat_rad = math.radians(latitude)
    lng_rad = math.radians(longitude)
    angular_dist = distance_km / EARTH_RADIUS_KM

    new_lat_rad = math.asin(
        math.sin(lat_rad) * math.cos(angular_dist)
        + math.cos(lat_rad) * math.sin(angular_dist) * math.cos(bearing)
    )
    new_lng_rad = lng_rad + math.atan2(
        math.sin(bearing) * math.sin(angular_dist) * math.cos(lat_rad),
        math.cos(angular_dist) - math.sin(lat_rad) * math.sin(new_lat_rad),
    )

    display_lat = max(-90.0, min(90.0, math.degrees(new_lat_rad)))
    display_lng = ((math.degrees(new_lng_rad) + 180.0) % 360.0) - 180.0
    return round(display_lat, 6), round(display_lng, 6), True


def validate_transition(from_status: str, to_status: str) -> None:
    """Validates a moderation status transition against the state machine."""
    allowed = ALLOWED_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise ValidationException(
            f"Illegal status transition: '{from_status}' -> '{to_status}'",
            details={"allowed_next_statuses": sorted(allowed)},
        )


def _to_public_dto(
    report: CommunityReport, distance_km: float | None = None
) -> CommunityReportPublicResponse:
    """Converts a CommunityReport into a privacy-safe public DTO."""
    return CommunityReportPublicResponse(
        id=report.id,
        category=report.category,
        severity=report.severity,
        title=report.title,
        description=report.description,
        latitude=report.display_latitude,
        longitude=report.display_longitude,
        is_location_fuzzed=report.is_location_fuzzed,
        status=report.status,
        distance_km=round(distance_km, 3) if distance_km is not None else None,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _to_moderation_dto(report: CommunityReport) -> CommunityReportModerationResponse:
    return CommunityReportModerationResponse(
        id=report.id,
        category=report.category,
        severity=report.severity,
        title=report.title,
        description=report.description,
        latitude=report.latitude,
        longitude=report.longitude,
        display_latitude=report.display_latitude,
        display_longitude=report.display_longitude,
        is_location_fuzzed=report.is_location_fuzzed,
        is_anonymous=report.is_anonymous,
        status=report.status,
        possible_duplicate_of_id=report.possible_duplicate_of_id,
        flag_count=report.flag_count,
        created_at=report.created_at,
        updated_at=report.updated_at,
        moderation_actions=[
            ModerationActionResponse.model_validate(a) for a in report.moderation_actions
        ],
    )


# ─── Service ──────────────────────────────────────────────────────────────────

class CommunityService:
    @staticmethod
    async def create_report(
        db: AsyncSession,
        reporter: User,
        req: CommunityReportCreate,
    ) -> CommunityReport:
        now = datetime.now(timezone.utc)

        # 1. Per-user sliding window rate limit
        window_start = now - timedelta(hours=1)
        count_res = await db.execute(
            select(func.count(CommunityReport.id)).where(
                CommunityReport.reporter_id == reporter.id,
                CommunityReport.created_at >= window_start,
            )
        )
        recent_count = count_res.scalar_one() or 0
        if recent_count >= MAX_REPORTS_PER_HOUR:
            raise SafeHerException(
                message=f"Rate limit exceeded: max {MAX_REPORTS_PER_HOUR} reports per hour.",
                error_code="RATE_LIMIT_EXCEEDED",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # 2. Duplicate detection (same category, <= 100m, last 24h)
        dup_id = await CommunityService._find_duplicate_report_id(
            db=db,
            category=req.category,
            latitude=req.latitude,
            longitude=req.longitude,
            now=now,
        )

        # 3. Deterministic privacy fuzzing for sensitive categories
        report_id = uuid.uuid4()
        display_lat, display_lng, is_fuzzed = compute_display_coordinates(
            latitude=req.latitude,
            longitude=req.longitude,
            category=req.category,
            seed=str(report_id),
        )

        report = CommunityReport(
            id=report_id,
            reporter_id=reporter.id,
            is_anonymous=req.is_anonymous,
            category=req.category,
            severity=req.severity,
            title=req.title.strip(),
            description=req.description.strip(),
            latitude=req.latitude,
            longitude=req.longitude,
            display_latitude=display_lat,
            display_longitude=display_lng,
            is_location_fuzzed=is_fuzzed,
            status="submitted",
            possible_duplicate_of_id=dup_id,
            created_at=now,
            updated_at=now,
        )
        db.add(report)
        await db.commit()
        await db.refresh(report)

        logger.info(
            f"[COMMUNITY REPORT] id={report.id} category={report.category} "
            f"fuzzed={is_fuzzed} dup={dup_id is not None}"
        )
        return report

    @staticmethod
    async def list_public_reports(
        db: AsyncSession,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float = 10.0,
        category: str | None = None,
        report_status: str | None = None,
        limit: int = 50,
    ) -> list[CommunityReportPublicResponse]:
        # Public feed may ONLY expose verified / resolved reports
        if report_status and report_status not in PUBLIC_STATUSES:
            return []

        query = select(CommunityReport).where(
            CommunityReport.status == report_status
            if report_status
            else CommunityReport.status.in_(PUBLIC_STATUSES)
        )
        if category:
            query = query.where(CommunityReport.category == category)

        has_geo = latitude is not None and longitude is not None
        if has_geo:
            min_lat, max_lat, min_lng, max_lng = bounding_box(latitude, longitude, radius_km)
            # Filter strictly on PUBLIC display coordinates to avoid leaking exact coords
            query = query.where(
                CommunityReport.display_latitude >= min_lat,
                CommunityReport.display_latitude <= max_lat,
                CommunityReport.display_longitude >= min_lng,
                CommunityReport.display_longitude <= max_lng,
            )

        query = query.order_by(CommunityReport.created_at.desc())
        result = await db.execute(query)
        rows = list(result.scalars().all())

        if not has_geo:
            return [_to_public_dto(r) for r in rows[:limit]]

        ranked: list[tuple[float, CommunityReport]] = []
        for report in rows:
            dist = haversine_distance(
                latitude, longitude, report.display_latitude, report.display_longitude
            )
            if dist <= radius_km:
                ranked.append((dist, report))

        ranked.sort(key=lambda item: item[0])
        return [_to_public_dto(r, dist) for dist, r in ranked[:limit]]

    @staticmethod
    async def get_public_report(
        db: AsyncSession,
        report_id: uuid.UUID,
    ) -> CommunityReportPublicResponse:
        result = await db.execute(
            select(CommunityReport).where(
                CommunityReport.id == report_id,
                CommunityReport.status.in_(PUBLIC_STATUSES),
            )
        )
        report = result.scalar_one_or_none()
        if not report:
            raise NotFoundException("Community report not found")
        return _to_public_dto(report)

    @staticmethod
    async def flag_report(
        db: AsyncSession,
        report_id: uuid.UUID,
        flagger: User,
        reason: str,
    ) -> int:
        result = await db.execute(
            select(CommunityReport).where(CommunityReport.id == report_id)
        )
        report = result.scalar_one_or_none()
        if not report:
            raise NotFoundException("Community report not found")

        existing_res = await db.execute(
            select(ReportAbuseFlag).where(
                ReportAbuseFlag.report_id == report_id,
                ReportAbuseFlag.flagger_id == flagger.id,
            )
        )
        if existing_res.scalar_one_or_none():
            raise ValidationException("You have already flagged this report.")

        db.add(
            ReportAbuseFlag(
                report_id=report_id,
                flagger_id=flagger.id,
                reason=reason.strip(),
            )
        )
        report.flag_count += 1
        await db.commit()
        return report.flag_count

    @staticmethod
    async def get_moderation_queue(
        db: AsyncSession,
        status_filter: str | None = None,
        limit: int = 100,
    ) -> list[CommunityReportModerationResponse]:
        severity_rank = case(
            (CommunityReport.severity == "high", 3),
            (CommunityReport.severity == "medium", 2),
            else_=1,
        )
        query = (
            select(CommunityReport)
            .options(selectinload(CommunityReport.moderation_actions))
            .order_by(
                CommunityReport.flag_count.desc(),
                severity_rank.desc(),
                CommunityReport.created_at.asc(),
            )
            .limit(limit)
        )
        if status_filter:
            query = query.where(CommunityReport.status == status_filter)
        else:
            query = query.where(CommunityReport.status.in_(("submitted", "under_review")))

        result = await db.execute(query)
        reports = list(result.scalars().all())
        return [_to_moderation_dto(r) for r in reports]

    @staticmethod
    async def transition_report(
        db: AsyncSession,
        report_id: uuid.UUID,
        moderator: User,
        req: ModerationTransitionRequest,
    ) -> CommunityReportModerationResponse:
        result = await db.execute(
            select(CommunityReport)
            .where(CommunityReport.id == report_id)
            .options(selectinload(CommunityReport.moderation_actions))
        )
        report = result.scalar_one_or_none()
        if not report:
            raise NotFoundException("Community report not found")

        validate_transition(report.status, req.to_status)

        old_status = report.status
        report.status = req.to_status
        report.updated_at = datetime.now(timezone.utc)

        action = ReportModerationAction(
            report_id=report.id,
            moderator_id=moderator.id,
            action=ACTION_BY_STATUS.get(req.to_status, "transition"),
            from_status=old_status,
            to_status=req.to_status,
            reason=req.reason.strip(),
        )
        db.add(action)
        await db.commit()

        refreshed = await db.execute(
            select(CommunityReport)
            .where(CommunityReport.id == report_id)
            .options(selectinload(CommunityReport.moderation_actions))
        )
        return _to_moderation_dto(refreshed.scalar_one())

    @staticmethod
    async def reveal_reporter_identity(
        db: AsyncSession,
        report_id: uuid.UUID,
        moderator: User,
        reason: str,
    ) -> ReporterIdentityResponse:
        result = await db.execute(
            select(CommunityReport).where(CommunityReport.id == report_id)
        )
        report = result.scalar_one_or_none()
        if not report:
            raise NotFoundException("Community report not found")

        reporter_email: str | None = None
        if report.reporter_id is not None:
            user_res = await db.execute(
                select(User.email).where(User.id == report.reporter_id)
            )
            reporter_email = user_res.scalar_one_or_none()

        now = datetime.now(timezone.utc)
        audit_entry = ReportModerationAction(
            report_id=report.id,
            moderator_id=moderator.id,
            action="view_reporter",
            from_status=report.status,
            to_status=report.status,
            reason=reason.strip(),
            created_at=now,
        )
        db.add(audit_entry)
        await db.commit()
        await db.refresh(audit_entry)

        logger.warning(
            f"[MODERATION AUDIT] Reporter identity revealed | report={report.id} "
            f"moderator={moderator.id} audit_id={audit_entry.id}"
        )

        return ReporterIdentityResponse(
            report_id=report.id,
            reporter_id=report.reporter_id,
            reporter_email=reporter_email,
            is_anonymous=report.is_anonymous,
            audit_action_id=audit_entry.id,
            viewed_at=now,
        )

    # ── Internal Helpers ──────────────────────────────────────────────────────

    @staticmethod
    async def _find_duplicate_report_id(
        db: AsyncSession,
        category: str,
        latitude: float,
        longitude: float,
        now: datetime,
    ) -> uuid.UUID | None:
        cutoff = now - timedelta(hours=DUPLICATE_WINDOW_HOURS)
        min_lat, max_lat, min_lng, max_lng = bounding_box(
            latitude, longitude, DUPLICATE_RADIUS_KM
        )
        res = await db.execute(
            select(CommunityReport).where(
                CommunityReport.category == category,
                CommunityReport.status != "rejected",
                CommunityReport.created_at >= cutoff,
                CommunityReport.latitude >= min_lat,
                CommunityReport.latitude <= max_lat,
                CommunityReport.longitude >= min_lng,
                CommunityReport.longitude <= max_lng,
            )
        )
        for candidate in res.scalars().all():
            dist = haversine_distance(
                latitude, longitude, candidate.latitude, candidate.longitude
            )
            if dist <= DUPLICATE_RADIUS_KM:
                return candidate.id
        return None
