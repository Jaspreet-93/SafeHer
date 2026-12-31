import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import NotFoundException, SafeHerException, ValidationException
from app.core.logging import logger
from app.core.security import hash_token
from app.models.contact import EmergencyContact
from app.models.location_share import LocationShareAccessLog, LocationSharingSession
from app.models.user import User
from app.schemas.location_share import (
    LocationShareCreatedResponse,
    LocationShareCreateRequest,
    LocationSharePingRequest,
    LocationShareSummary,
    SharedLocationViewResponse,
)
from app.services.email_service import EmailService

STALE_AFTER_SECONDS = 120

_DURATION_MAP: dict[str, int] = {
    "15m": 15,
    "30m": 30,
    "1h": 60,
}


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_active(session: LocationSharingSession, now: datetime) -> bool:
    if session.revoked_at is not None:
        return False
    exp = _ensure_utc(session.expires_at)
    return exp is None or exp > now


def _to_summary(session: LocationSharingSession, now: datetime) -> LocationShareSummary:
    return LocationShareSummary(
        id=session.id,
        label=session.label,
        message=session.message,
        duration_mode=session.duration_mode,
        expires_at=session.expires_at,
        revoked_at=session.revoked_at,
        is_active=_is_active(session, now),
        last_location_at=session.last_location_at,
        last_accuracy_m=session.last_accuracy_m,
        view_count=session.view_count,
        created_at=session.created_at,
    )


class LocationShareService:
    @staticmethod
    async def create_session(
        db: AsyncSession,
        user: User,
        req: LocationShareCreateRequest,
        now: datetime | None = None,
    ) -> LocationShareCreatedResponse:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)

        if req.duration_mode == "manual":
            expires_at = None
        elif req.duration_mode == "custom":
            if not req.custom_minutes:
                raise ValidationException("custom_minutes is required when duration_mode is 'custom'.")
            expires_at = ts + timedelta(minutes=req.custom_minutes)
        else:
            expires_at = ts + timedelta(minutes=_DURATION_MAP[req.duration_mode])

        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        has_coords = req.latitude is not None and req.longitude is not None
        clean_message = req.message.strip() if req.message and req.message.strip() else None
        session = LocationSharingSession(
            user_id=user.id,
            label=req.label.strip(),
            message=clean_message,
            token_hash=token_hash,
            duration_mode=req.duration_mode,
            expires_at=expires_at,
            last_lat=req.latitude,
            last_lng=req.longitude,
            last_accuracy_m=req.accuracy_m,
            last_location_at=ts if has_coords else None,
            created_at=ts,
        )
        db.add(session)
        await db.commit()
        await db.refresh(session)

        share_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/shared/{raw_token}"
        emailed_recipients: list[str] = []
        email_failures: list[str] = []

        if req.notify_contacts or req.notify_officer:
            recipients: list[str] = []
            seen: set[str] = set()
            if req.notify_contacts:
                contacts_res = await db.execute(
                    select(EmergencyContact).where(
                        EmergencyContact.user_id == user.id,
                        EmergencyContact.is_active.is_(True),
                        EmergencyContact.location_permission != "none",
                        EmergencyContact.email.is_not(None),
                    )
                )
                for contact in contacts_res.scalars().all():
                    em = (contact.email or "").strip().lower()
                    if em and em not in seen:
                        seen.add(em)
                        recipients.append(em)
            if req.notify_officer and settings.SAFETY_OFFICER_EMAIL:
                officer_em = settings.SAFETY_OFFICER_EMAIL.strip().lower()
                if officer_em and officer_em not in seen:
                    seen.add(officer_em)
                    recipients.append(officer_em)

            if recipients:
                user_res = await db.execute(
                    select(User).where(User.id == user.id).options(selectinload(User.profile))
                )
                loaded_user = user_res.scalar_one_or_none()
                user_name = (
                    loaded_user.profile.full_name
                    if loaded_user and loaded_user.profile and loaded_user.profile.full_name
                    else user.email.split("@")[0]
                )
                lang = (
                    loaded_user.profile.preferred_language
                    if loaded_user and loaded_user.profile
                    else "en"
                )
                ctx = {
                    "user_name": user_name,
                    "label": session.label,
                    "message": session.message,
                    "share_url": share_url,
                    "expires_at": session.expires_at.isoformat() if session.expires_at else None,
                    "last_location_at": (
                        session.last_location_at.isoformat() if session.last_location_at else None
                    ),
                    "accuracy_m": session.last_accuracy_m,
                }
                for rcpt in recipients:
                    try:
                        log = await EmailService.send_templated_email(
                            db,
                            to_email=rcpt,
                            template_key="location_share",
                            context=ctx,
                            idempotency_key=f"loc-share-{session.id}-{rcpt}",
                            language=lang,
                            related_entity_type="location_share",
                            related_entity_id=str(session.id),
                        )
                        if log.status in ("sent", "delivered"):
                            emailed_recipients.append(rcpt)
                        else:
                            email_failures.append(f"{rcpt} ({log.status})")
                    except Exception as exc:
                        logger.warning(f"[LOCATION SHARE EMAIL ERROR] to={rcpt} err={exc}")
                        email_failures.append(f"{rcpt} (error)")

        summary = _to_summary(session, ts)
        return LocationShareCreatedResponse(
            **summary.model_dump(),
            share_token=raw_token,
            share_url=share_url,
            emailed_recipients=emailed_recipients,
            email_failures=email_failures,
        )

    @staticmethod
    async def list_sessions(
        db: AsyncSession, user_id: uuid.UUID, now: datetime | None = None
    ) -> list[LocationShareSummary]:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(LocationSharingSession)
            .where(LocationSharingSession.user_id == user_id)
            .order_by(LocationSharingSession.created_at.desc())
            .limit(50)
        )
        return [_to_summary(s, ts) for s in res.scalars().all()]

    @staticmethod
    async def push_ping(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        req: LocationSharePingRequest,
        now: datetime | None = None,
    ) -> LocationShareSummary:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(LocationSharingSession).where(
                LocationSharingSession.id == session_id,
                LocationSharingSession.user_id == user_id,
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise NotFoundException("Location sharing session not found.")
        if not _is_active(session, ts):
            raise SafeHerException(
                message="Location sharing session has expired or been revoked.",
                error_code="SESSION_INACTIVE",
                status_code=status.HTTP_410_GONE,
            )

        session.last_lat = req.latitude
        session.last_lng = req.longitude
        session.last_accuracy_m = req.accuracy_m
        session.last_location_at = ts
        await db.commit()
        await db.refresh(session)
        return _to_summary(session, ts)

    @staticmethod
    async def revoke_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        now: datetime | None = None,
    ) -> LocationShareSummary:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(LocationSharingSession).where(
                LocationSharingSession.id == session_id,
                LocationSharingSession.user_id == user_id,
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise NotFoundException("Location sharing session not found.")
        session.revoked_at = ts
        await db.commit()
        await db.refresh(session)
        return _to_summary(session, ts)

    @staticmethod
    async def stop_all(
        db: AsyncSession, user_id: uuid.UUID, now: datetime | None = None
    ) -> int:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        res = await db.execute(
            select(LocationSharingSession).where(
                LocationSharingSession.user_id == user_id,
                LocationSharingSession.revoked_at.is_(None),
            )
        )
        count = 0
        for session in res.scalars().all():
            session.revoked_at = ts
            count += 1
        await db.commit()
        return count

    @staticmethod
    async def view_shared(
        db: AsyncSession,
        raw_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
        now: datetime | None = None,
    ) -> SharedLocationViewResponse:
        ts = _ensure_utc(now) or datetime.now(timezone.utc)
        token_hash = hash_token(raw_token)
        res = await db.execute(
            select(LocationSharingSession).where(
                LocationSharingSession.token_hash == token_hash
            )
        )
        session = res.scalar_one_or_none()
        if not session:
            raise NotFoundException("Share link not found.")
        if not _is_active(session, ts):
            raise SafeHerException(
                message="This location sharing link has expired or was revoked.",
                error_code="SHARE_LINK_GONE",
                status_code=status.HTTP_410_GONE,
            )

        # Log authorized viewer access
        session.view_count += 1
        db.add(
            LocationShareAccessLog(
                session_id=session.id,
                ip_address=ip_address,
                user_agent=(user_agent or "")[:512] or None,
                accessed_at=ts,
            )
        )
        await db.commit()

        loc_at = _ensure_utc(session.last_location_at)
        age_seconds: int | None = None
        is_stale = False
        if loc_at is None:
            status_notice = "Waiting for initial GPS fix."
        else:
            age_seconds = max(0, int((ts - loc_at).total_seconds()))
            is_stale = age_seconds > STALE_AFTER_SECONDS
            status_notice = (
                f"STALE LOCATION — last updated {age_seconds}s ago (NOT guaranteed live)."
                if is_stale
                else f"Updated {age_seconds}s ago."
            )

        return SharedLocationViewResponse(
            label=session.label,
            message=session.message,
            latitude=session.last_lat,
            longitude=session.last_lng,
            accuracy_m=session.last_accuracy_m,
            last_location_at=session.last_location_at,
            age_seconds=age_seconds,
            is_stale=is_stale,
            expires_at=session.expires_at,
            status_notice=status_notice,
        )
