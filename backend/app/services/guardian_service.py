"""
Journey Guardian & Safety Timer Service — Modules 5 & 6

Safety Guarantees:
  1. Missed check-in / timer expiry is treated as a WARNING signal, never proof
     of danger. Always prompts the user first via grace states
     (`awaiting_checkin_response` / `expired_grace`) before alerting contacts.
  2. Single-shot escalation: checks `escalated_at is None` and stamps it once,
     so repeated scheduler ticks never spam trusted contacts.
  3. Permission scoping: only verified contacts with `location_permission` in
     ('journeys', 'always') receive last-known GPS coordinates in journey alerts.
  4. Honest status tracking: dispatches through NotificationRouter and records
     actual `sent`/`failed` results — never claims `delivered` without confirmation.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException, ValidationException
from app.core.logging import logger
from app.models.contact import EmergencyContact
from app.models.guardian import (
    Journey,
    JourneyCheckin,
    JourneyParticipant,
    SafetyTimer,
    SafetyTimerContact,
)
from app.models.user import User, UserProfile
from app.schemas.guardian import (
    GuardianTickResult,
    JourneyCheckinRequest,
    JourneyCreateRequest,
    SafetyTimerCreateRequest,
)
from app.services.email_templates import render_email_template
from app.services.notification_router import notification_router

JOURNEY_ALLOWED_LOCATION_SCOPES = frozenset({"journeys", "always"})

JOURNEY_ACTIVE_STATES = frozenset({"active", "awaiting_checkin_response"})
TIMER_ACTIVE_STATES = frozenset({"running", "reminder_sent", "expired_grace"})

JOURNEY_TRANSITIONS: dict[str, frozenset[str]] = {
    "active": frozenset({"awaiting_checkin_response", "completed", "cancelled"}),
    "awaiting_checkin_response": frozenset({"active", "completed", "cancelled", "escalated"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
    "escalated": frozenset({"completed"}),
}

TIMER_TRANSITIONS: dict[str, frozenset[str]] = {
    "running": frozenset({"reminder_sent", "expired_grace", "confirmed_safe", "cancelled"}),
    "reminder_sent": frozenset({"expired_grace", "confirmed_safe", "cancelled"}),
    "expired_grace": frozenset({"confirmed_safe", "cancelled", "escalated"}),
    "confirmed_safe": frozenset(),
    "cancelled": frozenset(),
    "escalated": frozenset({"confirmed_safe"}),
}


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_journey_transition(from_status: str, to_status: str) -> None:
    allowed = JOURNEY_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise ValidationException(
            f"Illegal journey transition: '{from_status}' -> '{to_status}'",
            details={"allowed": sorted(allowed)},
        )


def validate_timer_transition(from_status: str, to_status: str) -> None:
    allowed = TIMER_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise ValidationException(
            f"Illegal timer transition: '{from_status}' -> '{to_status}'",
            details={"allowed": sorted(allowed)},
        )


class GuardianService:
    # ── Contact Helper ────────────────────────────────────────────────────────

    @staticmethod
    async def _load_owned_contacts(
        db: AsyncSession,
        user_id: uuid.UUID,
        contact_ids: list[uuid.UUID],
    ) -> list[EmergencyContact]:
        if not contact_ids:
            return []
        unique_ids = list(dict.fromkeys(contact_ids))
        res = await db.execute(
            select(EmergencyContact).where(
                EmergencyContact.user_id == user_id,
                EmergencyContact.is_active.is_(True),
                EmergencyContact.id.in_(unique_ids),
            )
        )
        contacts = list(res.scalars().all())
        if len(contacts) != len(unique_ids):
            raise ValidationException("One or more selected emergency contacts were not found.")
        return contacts

    # ── Journey Guardian ──────────────────────────────────────────────────────

    @staticmethod
    async def create_journey(
        db: AsyncSession,
        user: User,
        req: JourneyCreateRequest,
        now: datetime | None = None,
    ) -> Journey:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        contacts = await GuardianService._load_owned_contacts(db, user.id, req.contact_ids)

        journey = Journey(
            user_id=user.id,
            title=req.title.strip(),
            origin_label=req.origin_label.strip() if req.origin_label else None,
            origin_lat=req.origin_lat,
            origin_lng=req.origin_lng,
            destination_label=req.destination_label.strip(),
            destination_lat=req.destination_lat,
            destination_lng=req.destination_lng,
            status="active",
            eta_at=ts + timedelta(minutes=req.eta_minutes) if req.eta_minutes else None,
            checkin_interval_minutes=req.checkin_interval_minutes,
            next_checkin_due_at=ts + timedelta(minutes=req.checkin_interval_minutes),
            grace_window_minutes=req.grace_window_minutes,
            last_lat=req.origin_lat,
            last_lng=req.origin_lng,
            last_location_at=ts if (req.origin_lat is not None and req.origin_lng is not None) else None,
            created_at=ts,
            updated_at=ts,
        )
        db.add(journey)
        await db.flush()

        for contact in contacts:
            can_share_loc = (
                contact.is_verified
                and contact.location_permission in JOURNEY_ALLOWED_LOCATION_SCOPES
            )
            db.add(
                JourneyParticipant(
                    journey_id=journey.id,
                    contact_id=contact.id,
                    share_location=can_share_loc,
                )
            )

        await db.commit()
        return await GuardianService.get_journey(db, user.id, journey.id)

    @staticmethod
    async def list_journeys(db: AsyncSession, user_id: uuid.UUID) -> list[Journey]:
        res = await db.execute(
            select(Journey)
            .where(Journey.user_id == user_id)
            .options(selectinload(Journey.participants), selectinload(Journey.checkins))
            .order_by(Journey.created_at.desc())
            .limit(50)
        )
        return list(res.scalars().all())

    @staticmethod
    async def get_journey(
        db: AsyncSession, user_id: uuid.UUID, journey_id: uuid.UUID
    ) -> Journey:
        res = await db.execute(
            select(Journey)
            .where(Journey.id == journey_id, Journey.user_id == user_id)
            .options(selectinload(Journey.participants), selectinload(Journey.checkins))
        )
        journey = res.scalar_one_or_none()
        if not journey:
            raise NotFoundException("Journey not found")
        return journey

    @staticmethod
    async def checkin_journey(
        db: AsyncSession,
        user_id: uuid.UUID,
        journey_id: uuid.UUID,
        req: JourneyCheckinRequest,
        now: datetime | None = None,
    ) -> Journey:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        journey = await GuardianService.get_journey(db, user_id, journey_id)
        if journey.status not in JOURNEY_ACTIVE_STATES:
            raise ValidationException(
                f"Cannot check in when journey status is '{journey.status}'."
            )

        journey.status = "active"
        journey.grace_expires_at = None
        journey.next_checkin_due_at = ts + timedelta(minutes=journey.checkin_interval_minutes)
        journey.updated_at = ts

        if req.latitude is not None and req.longitude is not None:
            journey.last_lat = req.latitude
            journey.last_lng = req.longitude
            journey.last_accuracy_m = req.accuracy_m
            journey.last_location_at = ts

        db.add(
            JourneyCheckin(
                journey_id=journey.id,
                status="ok",
                note=req.note.strip() if req.note else None,
                latitude=req.latitude,
                longitude=req.longitude,
                accuracy_m=req.accuracy_m,
                recorded_at=ts,
            )
        )
        await db.commit()
        return await GuardianService.get_journey(db, user_id, journey_id)

    @staticmethod
    async def extend_journey(
        db: AsyncSession,
        user_id: uuid.UUID,
        journey_id: uuid.UUID,
        extend_minutes: int,
        now: datetime | None = None,
    ) -> Journey:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        journey = await GuardianService.get_journey(db, user_id, journey_id)
        if journey.status not in JOURNEY_ACTIVE_STATES:
            raise ValidationException(
                f"Cannot extend journey when status is '{journey.status}'."
            )

        base_due = ensure_utc(journey.next_checkin_due_at) or ts
        journey.next_checkin_due_at = max(base_due, ts) + timedelta(minutes=extend_minutes)
        if journey.eta_at:
            base_eta = ensure_utc(journey.eta_at) or ts
            journey.eta_at = max(base_eta, ts) + timedelta(minutes=extend_minutes)
        journey.status = "active"
        journey.grace_expires_at = None
        journey.updated_at = ts
        await db.commit()
        return await GuardianService.get_journey(db, user_id, journey_id)

    @staticmethod
    async def end_journey(
        db: AsyncSession,
        user_id: uuid.UUID,
        journey_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Journey:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        journey = await GuardianService.get_journey(db, user_id, journey_id)
        validate_journey_transition(journey.status, "completed")
        journey.status = "completed"
        journey.completed_at = ts
        journey.grace_expires_at = None
        journey.updated_at = ts
        await db.commit()
        return await GuardianService.get_journey(db, user_id, journey_id)

    @staticmethod
    async def cancel_journey(
        db: AsyncSession,
        user_id: uuid.UUID,
        journey_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Journey:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        journey = await GuardianService.get_journey(db, user_id, journey_id)
        validate_journey_transition(journey.status, "cancelled")
        journey.status = "cancelled"
        journey.cancelled_at = ts
        journey.grace_expires_at = None
        journey.updated_at = ts
        await db.commit()
        return await GuardianService.get_journey(db, user_id, journey_id)

    # ── Safety Timers ─────────────────────────────────────────────────────────

    @staticmethod
    async def create_timer(
        db: AsyncSession,
        user: User,
        req: SafetyTimerCreateRequest,
        now: datetime | None = None,
    ) -> SafetyTimer:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        contacts = await GuardianService._load_owned_contacts(db, user.id, req.contact_ids)

        reminder_lead = min(req.reminder_minutes_before, max(0, req.duration_minutes - 1))
        timer = SafetyTimer(
            user_id=user.id,
            label=req.label.strip(),
            note=req.note.strip() if req.note else None,
            duration_minutes=req.duration_minutes,
            reminder_minutes_before=reminder_lead,
            grace_window_minutes=req.grace_window_minutes,
            status="running",
            expires_at=ts + timedelta(minutes=req.duration_minutes),
            created_at=ts,
            updated_at=ts,
        )
        db.add(timer)
        await db.flush()

        for contact in contacts:
            db.add(SafetyTimerContact(timer_id=timer.id, contact_id=contact.id))

        await db.commit()
        return await GuardianService.get_timer(db, user.id, timer.id)

    @staticmethod
    async def list_timers(db: AsyncSession, user_id: uuid.UUID) -> list[SafetyTimer]:
        res = await db.execute(
            select(SafetyTimer)
            .where(SafetyTimer.user_id == user_id)
            .options(selectinload(SafetyTimer.contacts))
            .order_by(SafetyTimer.created_at.desc())
            .limit(50)
        )
        return list(res.scalars().all())

    @staticmethod
    async def get_timer(
        db: AsyncSession, user_id: uuid.UUID, timer_id: uuid.UUID
    ) -> SafetyTimer:
        res = await db.execute(
            select(SafetyTimer)
            .where(SafetyTimer.id == timer_id, SafetyTimer.user_id == user_id)
            .options(selectinload(SafetyTimer.contacts))
        )
        timer = res.scalar_one_or_none()
        if not timer:
            raise NotFoundException("Safety timer not found")
        return timer

    @staticmethod
    async def extend_timer(
        db: AsyncSession,
        user_id: uuid.UUID,
        timer_id: uuid.UUID,
        extend_minutes: int,
        now: datetime | None = None,
    ) -> SafetyTimer:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        timer = await GuardianService.get_timer(db, user_id, timer_id)
        if timer.status not in TIMER_ACTIVE_STATES:
            raise ValidationException(
                f"Cannot extend timer when status is '{timer.status}'."
            )

        base = ensure_utc(timer.expires_at) or ts
        timer.expires_at = max(base, ts) + timedelta(minutes=extend_minutes)
        timer.duration_minutes += extend_minutes
        timer.status = "running"
        timer.reminder_sent_at = None
        timer.grace_expires_at = None
        timer.updated_at = ts
        await db.commit()
        return await GuardianService.get_timer(db, user_id, timer_id)

    @staticmethod
    async def confirm_timer_safe(
        db: AsyncSession,
        user_id: uuid.UUID,
        timer_id: uuid.UUID,
        now: datetime | None = None,
    ) -> SafetyTimer:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        timer = await GuardianService.get_timer(db, user_id, timer_id)
        validate_timer_transition(timer.status, "confirmed_safe")
        timer.status = "confirmed_safe"
        timer.confirmed_safe_at = ts
        timer.grace_expires_at = None
        timer.updated_at = ts
        await db.commit()
        return await GuardianService.get_timer(db, user_id, timer_id)

    @staticmethod
    async def cancel_timer(
        db: AsyncSession,
        user_id: uuid.UUID,
        timer_id: uuid.UUID,
        now: datetime | None = None,
    ) -> SafetyTimer:
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        timer = await GuardianService.get_timer(db, user_id, timer_id)
        validate_timer_transition(timer.status, "cancelled")
        timer.status = "cancelled"
        timer.cancelled_at = ts
        timer.grace_expires_at = None
        timer.updated_at = ts
        await db.commit()
        return await GuardianService.get_timer(db, user_id, timer_id)

    # ── Server-Side Monitor & Single-Shot Escalation Processor ────────────────

    @staticmethod
    async def process_due_events(
        db: AsyncSession,
        now: datetime | None = None,
    ) -> GuardianTickResult:
        """
        Evaluates overdue journeys and safety timers server-side.
        Designed to be invoked by a scheduled worker (or admin trigger in dev)
        and is completely idempotent across repeated invocations.
        """
        ts = ensure_utc(now) or datetime.now(timezone.utc)
        stats = GuardianTickResult(checked_at=ts)

        # 1. Journeys overdue -> prompt user FIRST (no contact alert yet!)
        active_journeys_res = await db.execute(
            select(Journey)
            .where(Journey.status == "active")
            .options(selectinload(Journey.participants))
        )
        for journey in active_journeys_res.scalars().all():
            due_at = ensure_utc(journey.next_checkin_due_at)
            if due_at and due_at <= ts:
                journey.status = "awaiting_checkin_response"
                journey.grace_expires_at = ts + timedelta(minutes=journey.grace_window_minutes)
                journey.updated_at = ts
                db.add(
                    JourneyCheckin(
                        journey_id=journey.id,
                        status="prompt_sent",
                        note="Missed check-in detected. Waiting for user 'Are you OK?' confirmation before alerting contacts.",
                        recorded_at=ts,
                    )
                )
                stats.journey_prompts_sent += 1

        # 2. Journeys past grace window -> single-shot escalation
        grace_journeys_res = await db.execute(
            select(Journey)
            .where(
                Journey.status == "awaiting_checkin_response",
                Journey.escalated_at.is_(None),
            )
            .options(selectinload(Journey.participants))
        )
        for journey in grace_journeys_res.scalars().all():
            grace_until = ensure_utc(journey.grace_expires_at)
            if grace_until and grace_until <= ts:
                failures = await GuardianService._escalate_journey(db, journey, ts)
                stats.journeys_escalated += 1
                stats.dispatch_failures += failures

        # 3. Safety Timers: reminder & expiry prompt-first transition
        active_timers_res = await db.execute(
            select(SafetyTimer)
            .where(SafetyTimer.status.in_(("running", "reminder_sent")))
            .options(selectinload(SafetyTimer.contacts))
        )
        for timer in active_timers_res.scalars().all():
            expires_at = ensure_utc(timer.expires_at)
            if not expires_at:
                continue

            if expires_at <= ts:
                timer.status = "expired_grace"
                timer.grace_expires_at = ts + timedelta(minutes=timer.grace_window_minutes)
                timer.updated_at = ts
                stats.timers_prompted += 1
            elif (
                timer.status == "running"
                and timer.reminder_minutes_before > 0
                and timer.reminder_sent_at is None
                and (expires_at - timedelta(minutes=timer.reminder_minutes_before)) <= ts
            ):
                timer.status = "reminder_sent"
                timer.reminder_sent_at = ts
                timer.updated_at = ts
                stats.timer_reminders_sent += 1

        # 4. Safety Timers past grace window -> single-shot escalation
        grace_timers_res = await db.execute(
            select(SafetyTimer)
            .where(
                SafetyTimer.status == "expired_grace",
                SafetyTimer.escalated_at.is_(None),
            )
            .options(selectinload(SafetyTimer.contacts))
        )
        for timer in grace_timers_res.scalars().all():
            grace_until = ensure_utc(timer.grace_expires_at)
            if grace_until and grace_until <= ts:
                failures = await GuardianService._escalate_timer(db, timer, ts)
                stats.timers_escalated += 1
                stats.dispatch_failures += failures

        await db.commit()
        return stats

    @staticmethod
    async def _escalate_journey(
        db: AsyncSession, journey: Journey, ts: datetime
    ) -> int:
        # Durable single-shot guard
        journey.status = "escalated"
        journey.escalated_at = ts
        journey.escalation_reason = (
            f"Missed check-in on journey '{journey.title}' to '{journey.destination_label}' "
            f"and no confirmation received within {journey.grace_window_minutes}-minute grace window."
        )
        journey.updated_at = ts
        db.add(
            JourneyCheckin(
                journey_id=journey.id,
                status="escalated",
                note=journey.escalation_reason,
                latitude=journey.last_lat,
                longitude=journey.last_lng,
                accuracy_m=journey.last_accuracy_m,
                recorded_at=ts,
            )
        )

        profile_res = await db.execute(
            select(UserProfile.preferred_language).where(UserProfile.user_id == journey.user_id)
        )
        pref_lang = profile_res.scalar_one_or_none() or "en"

        failures = 0
        sent_ok = 0
        for part in journey.participants:
            contact_res = await db.execute(
                select(EmergencyContact).where(EmergencyContact.id == part.contact_id)
            )
            contact = contact_res.scalar_one_or_none()
            if not contact or not contact.is_active or not contact.is_verified:
                part.delivery_status = "skipped_unverified"
                part.failure_reason = "Contact inactive or not yet verified"
                continue

            # STRICT CONSENT SCOPE: Only include coordinates if explicitly permitted for journeys/always
            allow_loc = (
                part.share_location
                and contact.location_permission in JOURNEY_ALLOWED_LOCATION_SCOPES
                and journey.last_lat is not None
                and journey.last_lng is not None
            )
            loc_fragment = ""
            maps_url = None
            loc_time_str = None
            if allow_loc:
                loc_ts = ensure_utc(journey.last_location_at)
                loc_time_str = loc_ts.isoformat() if loc_ts else "unknown"
                maps_url = f"https://www.google.com/maps/search/?api=1&query={journey.last_lat},{journey.last_lng}"
                loc_fragment = (
                    f" Last known location (NOT guaranteed live; recorded {loc_time_str}): "
                    f"{maps_url}"
                )

            message = (
                f"SAFEHER CHECK-IN WARNING: Missed check-in for journey '{journey.title}' "
                f"(destination: {journey.destination_label}). This is a warning signal, not proof of an emergency."
                f"{loc_fragment} Please try calling them or 112 if unreachable."
            )
            rendered_email = render_email_template(
                "journey_missed_checkin",
                {
                    "journey_title": journey.title,
                    "destination_label": journey.destination_label,
                    "maps_url": maps_url,
                    "last_location_at": loc_time_str,
                },
                language=pref_lang,
            )

            result = await notification_router.dispatch_alert(
                recipient_phone=contact.phone_number,
                message=message,
                recipient_email=contact.email,
                email_subject=rendered_email.subject,
                email_html_body=rendered_email.html_body,
            )
            part.notified_at = ts
            if result.get("success"):
                part.delivery_status = result.get("status", "sent")
                sent_ok += 1
            else:
                part.delivery_status = "failed"
                part.failure_reason = result.get("error_message", "Notification dispatch failed")
                failures += 1

        if not journey.participants:
            journey.escalation_dispatch_status = "no_contacts_configured"
        elif failures and sent_ok == 0:
            journey.escalation_dispatch_status = "all_failed"
        elif failures:
            journey.escalation_dispatch_status = "partial_failure"
        else:
            journey.escalation_dispatch_status = "sent"

        logger.warning(f"[JOURNEY ESCALATED] id={journey.id} dispatch={journey.escalation_dispatch_status}")
        return failures

    @staticmethod
    async def _escalate_timer(
        db: AsyncSession, timer: SafetyTimer, ts: datetime
    ) -> int:
        timer.status = "escalated"
        timer.escalated_at = ts
        timer.escalation_reason = (
            f"Safety timer '{timer.label}' expired with no safe confirmation "
            f"within the {timer.grace_window_minutes}-minute grace window."
        )
        timer.updated_at = ts

        profile_res = await db.execute(
            select(UserProfile.preferred_language).where(UserProfile.user_id == timer.user_id)
        )
        pref_lang = profile_res.scalar_one_or_none() or "en"

        failures = 0
        sent_ok = 0
        for tc in timer.contacts:
            contact_res = await db.execute(
                select(EmergencyContact).where(EmergencyContact.id == tc.contact_id)
            )
            contact = contact_res.scalar_one_or_none()
            if not contact or not contact.is_active or not contact.is_verified:
                tc.delivery_status = "skipped_unverified"
                tc.failure_reason = "Contact inactive or not yet verified"
                continue

            message = (
                f"SAFEHER TIMER WARNING: Safety timer '{timer.label}' expired without check-in confirmation. "
                f"This is a warning signal, not proof of an emergency. Please check on them or call 112 if unreachable."
            )
            rendered_email = render_email_template(
                "safety_timer_expired",
                {"timer_label": timer.label},
                language=pref_lang,
            )
            result = await notification_router.dispatch_alert(
                recipient_phone=contact.phone_number,
                message=message,
                recipient_email=contact.email,
                email_subject=rendered_email.subject,
                email_html_body=rendered_email.html_body,
            )
            tc.notified_at = ts
            if result.get("success"):
                tc.delivery_status = result.get("status", "sent")
                sent_ok += 1
            else:
                tc.delivery_status = "failed"
                tc.failure_reason = result.get("error_message", "Notification dispatch failed")
                failures += 1

        if not timer.contacts:
            timer.escalation_dispatch_status = "no_contacts_configured"
        elif failures and sent_ok == 0:
            timer.escalation_dispatch_status = "all_failed"
        elif failures:
            timer.escalation_dispatch_status = "partial_failure"
        else:
            timer.escalation_dispatch_status = "sent"

        logger.warning(f"[TIMER ESCALATED] id={timer.id} dispatch={timer.escalation_dispatch_status}")
        return failures
