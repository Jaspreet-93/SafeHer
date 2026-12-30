import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException
from app.models.community import CommunityReport
from app.models.guardian import Journey
from app.models.incident import EmergencyIncident
from app.schemas.intelligence import (
    AnalyticsBucket,
    JourneySignal,
    JourneySignalsResponse,
    SafetyTrendsResponse,
)
from app.services.place_service import haversine_distance

COHORT_FLOOR = 5
TIME_WINDOWS = (
    ("00:00-05:59 UTC", range(0, 6)),
    ("06:00-11:59 UTC", range(6, 12)),
    ("12:00-17:59 UTC", range(12, 18)),
    ("18:00-23:59 UTC", range(18, 24)),
)
TRENDS_DISCLAIMER = (
    "Aggregate descriptive statistics only. Buckets with fewer than 5 events are suppressed "
    "for privacy. These figures are NOT crime predictions and must not be used to score individuals."
)
SIGNALS_DISCLAIMER = (
    "Heuristic signal for user awareness only — not a prediction or proof of danger."
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _apply_floor(label: str, raw_count: int) -> AnalyticsBucket:
    if raw_count < COHORT_FLOOR:
        return AnalyticsBucket(label=label, count=None, suppressed=True)
    return AnalyticsBucket(label=label, count=raw_count, suppressed=False)


class SafetyAnalyticsService:
    """
    Module 14 — Strictly aggregate, privacy-preserving analytics & explainable journey signals.
    """

    @staticmethod
    async def get_safety_trends(
        db: AsyncSession,
        *,
        window_days: int = 30,
        now: datetime | None = None,
    ) -> SafetyTrendsResponse:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        since = ts - timedelta(days=window_days)

        inc_res = await db.execute(
            select(EmergencyIncident.triggered_at).where(EmergencyIncident.triggered_at >= since)
        )
        inc_times = [_ensure_utc(t) for t in inc_res.scalars().all()]
        sos_total = len(inc_times)

        journey_res = await db.execute(
            select(Journey.id).where(Journey.created_at >= since)
        )
        journeys_total = len(list(journey_res.scalars().all()))

        rep_res = await db.execute(
            select(CommunityReport.category).where(
                CommunityReport.status == "verified",
                CommunityReport.created_at >= since,
            )
        )
        cat_counter = Counter(rep_res.scalars().all())
        report_buckets = [
            _apply_floor(cat, count) for cat, count in sorted(cat_counter.items())
        ]

        time_buckets: list[AnalyticsBucket] = []
        for label, hours in TIME_WINDOWS:
            cnt = sum(1 for t in inc_times if t is not None and t.hour in hours)
            time_buckets.append(_apply_floor(label, cnt))

        return SafetyTrendsResponse(
            window_days=window_days,
            cohort_floor=COHORT_FLOOR,
            sos_total=None if sos_total < COHORT_FLOOR else sos_total,
            sos_suppressed=sos_total < COHORT_FLOOR,
            journeys_total=None if journeys_total < COHORT_FLOOR else journeys_total,
            journeys_suppressed=journeys_total < COHORT_FLOOR,
            verified_reports_by_category=report_buckets,
            sos_by_time_window=time_buckets,
            disclaimer=TRENDS_DISCLAIMER,
        )

    @staticmethod
    async def get_journey_signals(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        journey_id: uuid.UUID,
        now: datetime | None = None,
    ) -> JourneySignalsResponse:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(Journey)
            .where(Journey.id == journey_id, Journey.user_id == user_id)
            .options(selectinload(Journey.checkins))
        )
        journey = res.scalar_one_or_none()
        if not journey:
            raise NotFoundException("Journey not found.")

        signals: list[JourneySignal] = []

        # 1. Overdue check-in check
        due = _ensure_utc(journey.next_checkin_due_at)
        if journey.status in ("active", "awaiting_checkin_response") and due and due < ts:
            overdue_min = int((ts - due).total_seconds() // 60)
            signals.append(
                JourneySignal(
                    signal_type="overdue_checkin",
                    severity="notice",
                    message="Scheduled check-in time has passed without confirmation.",
                    observed_value=f"{overdue_min}m overdue",
                )
            )

        # 2. Stale location fix check (> 10 minutes old while journey active)
        last_loc = _ensure_utc(journey.last_location_at)
        if journey.status in ("active", "awaiting_checkin_response") and last_loc:
            age_min = int((ts - last_loc).total_seconds() // 60)
            if age_min >= 10:
                signals.append(
                    JourneySignal(
                        signal_type="stale_location",
                        severity="info",
                        message="Last recorded location is older than 10 minutes (not live).",
                        observed_value=f"{age_min}m old",
                    )
                )

        # 3. Unusual implied speed jump between consecutive check-ins (> 180 km/h)
        located_checkins = sorted(
            [
                c
                for c in journey.checkins
                if c.latitude is not None and c.longitude is not None and c.recorded_at is not None
            ],
            key=lambda c: _ensure_utc(c.recorded_at) or ts,
        )
        for i in range(1, len(located_checkins)):
            prev_c, cur_c = located_checkins[i - 1], located_checkins[i]
            t1 = _ensure_utc(prev_c.recorded_at)
            t2 = _ensure_utc(cur_c.recorded_at)
            if not t1 or not t2:
                continue
            dt_hours = (t2 - t1).total_seconds() / 3600.0
            if dt_hours <= 0:
                continue
            dist_km = haversine_distance(
                prev_c.latitude, prev_c.longitude, cur_c.latitude, cur_c.longitude  # type: ignore[arg-type]
            )
            speed_kmh = dist_km / dt_hours
            if dist_km >= 1.0 and speed_kmh > 180.0:
                signals.append(
                    JourneySignal(
                        signal_type="unusual_location_jump",
                        severity="info",
                        message="Consecutive check-in coordinates imply a large distance jump (may be GPS drift or high-speed transit).",
                        observed_value=f"{round(dist_km, 1)} km (~{round(speed_kmh)} km/h)",
                    )
                )
                break

        return JourneySignalsResponse(
            journey_id=journey.id,
            status=journey.status,
            disclaimer=SIGNALS_DISCLAIMER,
            signals=signals,
        )
