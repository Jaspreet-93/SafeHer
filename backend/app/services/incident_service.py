import asyncio
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import NotFoundException, ValidationException
from app.core.logging import logger
from app.models.contact import EmergencyContact
from app.models.incident import EmergencyIncident, EmergencyNotification
from app.models.user import User
from app.schemas.incident import (
    ContactAckResponse,
    IncidentDetailResponse,
    NotificationStatusResponse,
    SOSCancelRequest,
    SOSResolveRequest,
    SOSTriggerRequest,
)
from app.services.email_service import EmailService
from app.services.outbox_service import OutboxService


class IncidentService:
    @staticmethod
    async def trigger_sos(
        db: AsyncSession,
        user: User,
        req: SOSTriggerRequest,
        idempotency_key: str,
    ) -> EmergencyIncident:
        """
        Idempotent SOS trigger. If the idempotency key was already processed,
        returns the existing incident without creating duplicates or redundant notifications.
        """
        now = datetime.now(timezone.utc)

        # 1. Idempotency Check
        existing_res = await db.execute(
            select(EmergencyIncident)
            .where(EmergencyIncident.idempotency_key == idempotency_key)
            .options(
                selectinload(EmergencyIncident.notifications).selectinload(
                    EmergencyNotification.contact
                )
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            logger.info(f"[IDEMPOTENCY HIT] Re-returning existing incident: {existing.id}")
            return existing

        # 2. Create Incident Record
        incident = EmergencyIncident(
            user_id=user.id,
            status="created",
            idempotency_key=idempotency_key,
            latitude=req.latitude,
            longitude=req.longitude,
            accuracy_meters=req.accuracy_meters,
            location_timestamp=req.location_timestamp or now,
            grace_period_seconds=req.grace_period_seconds,
            triggered_at=now,
        )
        try:
            db.add(incident)
            await db.commit()
        except Exception:
            await db.rollback()
            for _ in range(5):
                existing_res = await db.execute(
                    select(EmergencyIncident)
                    .where(EmergencyIncident.idempotency_key == idempotency_key)
                    .options(
                        selectinload(EmergencyIncident.notifications).selectinload(
                            EmergencyNotification.contact
                        )
                    )
                )
                existing = existing_res.scalar_one_or_none()
                if existing:
                    logger.info(
                        f"[CONCURRENT IDEMPOTENCY RESOLVED] Returning existing incident: {existing.id}"
                    )
                    return existing
                await asyncio.sleep(0.05)
            raise

        logger.info(
            f"[SOS CREATED] User: {user.id} | Incident: {incident.id} | Grace: {req.grace_period_seconds}s"
        )

        # If zero grace period configured, activate immediately
        if req.grace_period_seconds == 0:
            return await IncidentService.activate_incident(db, user, incident.id)

        return incident

    @staticmethod
    async def activate_incident(
        db: AsyncSession,
        user: User,
        incident_id: uuid.UUID,
    ) -> EmergencyIncident:
        """
        Transitions incident state: created -> active.
        Generates Transactional Outbox notifications for trusted contacts and triggers dispatch.
        """
        now = datetime.now(timezone.utc)
        query = select(EmergencyIncident).where(
            EmergencyIncident.id == incident_id,
            EmergencyIncident.user_id == user.id,
        )
        res = await db.execute(query)
        incident = res.scalar_one_or_none()
        if not incident:
            raise NotFoundException("Emergency incident not found")

        if incident.status == "cancelled":
            raise ValidationException("Cannot activate an incident that was already cancelled.")

        incident.status = "active"
        incident.activated_at = now

        # Fetch eligible emergency contacts
        # Only contacts with location_permission != "none" receive coordinates
        contacts_query = (
            select(EmergencyContact)
            .where(
                EmergencyContact.user_id == user.id,
                EmergencyContact.is_active.is_(True),
            )
            .order_by(EmergencyContact.priority)
        )
        contacts_res = await db.execute(contacts_query)
        contacts = list(contacts_res.scalars().all())

        user_res = await db.execute(
            select(User).where(User.id == user.id).options(selectinload(User.profile))
        )
        loaded_user = user_res.scalar_one_or_none()
        user_display_name = user.email.split("@")[0]
        if loaded_user and loaded_user.profile and loaded_user.profile.full_name:
            user_display_name = loaded_user.profile.full_name

        # Atomically populate Transactional Outbox
        for contact in contacts:
            if contact.location_permission == "none":
                # Contact requested zero location telemetry
                continue

            ack_token = secrets.token_urlsafe(32)
            base_url = settings.FRONTEND_BASE_URL.rstrip("/")
            ack_url = f"{base_url}/emergency/ack/{ack_token}"
            track_url = f"{base_url}/track?incident={incident.id}&token={incident.share_token}"
            maps_url = f"https://www.google.com/maps/search/?api=1&query={incident.latitude},{incident.longitude}"

            sms_body = (
                f"SAFEHER SOS ALERT: {user_display_name} has triggered an emergency alert! "
                f"Location: {maps_url} . Live track: {track_url} . "
                f"Tap to view and acknowledge: {ack_url} or call 112."
            )

            notif = EmergencyNotification(
                incident_id=incident.id,
                contact_id=contact.id,
                channel="sms",
                status="queued",
                recipient_address=contact.phone_number,
                message_body=sms_body,
                secure_ack_token=ack_token,
            )
            db.add(notif)

            if settings.WHATSAPP_PROVIDER.lower() == "meta_cloud":
                wa_ack_token = secrets.token_urlsafe(32)
                wa_body = (
                    f"EMERGENCY SOS — {user_display_name}\n"
                    f"Incident Ref: #{str(incident.id).split('-')[0].upper()}\n"
                    f"Time (UTC): {incident.location_timestamp.isoformat()}\n"
                    f"Coordinates: {incident.latitude:.5f}, {incident.longitude:.5f}\n"
                    f"Google Maps: {maps_url}\n"
                    f"Live Tracking: {track_url}\n"
                    f"Acknowledge: {base_url}/emergency/ack/{wa_ack_token}\n"
                    f"If unreachable, dial 112 (India emergency)."
                )
                db.add(
                    EmergencyNotification(
                        incident_id=incident.id,
                        contact_id=contact.id,
                        channel="whatsapp",
                        status="queued",
                        recipient_address=contact.phone_number,
                        message_body=wa_body,
                        secure_ack_token=wa_ack_token,
                    )
                )

        await db.commit()

        # Immediately dispatch queued items through Outbox Engine
        await OutboxService.process_queued_notifications(db)

        # Notify configured Safety Officer + active platform admins (never blocks SOS, never claims police dispatch)
        base_url = settings.FRONTEND_BASE_URL.rstrip("/")
        track_url = f"{base_url}/track?incident={incident.id}&token={incident.share_token}"
        maps_url = (
            f"https://www.google.com/maps/search/?api=1&query="
            f"{incident.latitude},{incident.longitude}"
        )
        pref_lang = (
            loaded_user.profile.preferred_language
            if loaded_user and loaded_user.profile
            else "en"
        )
        family_contacts_summary = [
            {
                "name": c.name,
                "relationship": c.relationship,
                "phone_number": c.phone_number,
                "email": c.email,
            }
            for c in contacts
        ]
        await IncidentService._notify_officers_and_admins(
            db,
            incident=incident,
            triggering_email=user.email,
            template_key="sos_alert",
            context={
                "incident_id": str(incident.id),
                "user_name": user_display_name,
                "user_phone": loaded_user.phone_number if loaded_user else user.phone_number,
                "blood_group": (
                    loaded_user.profile.blood_group
                    if loaded_user and loaded_user.profile
                    else None
                ),
                "emergency_notes": (
                    loaded_user.profile.emergency_notes
                    if loaded_user and loaded_user.profile
                    else None
                ),
                "family_contacts": family_contacts_summary,
                "location_timestamp": incident.location_timestamp.isoformat(),
                "accuracy_meters": incident.accuracy_meters,
                "maps_url": maps_url,
                "tracking_url": track_url,
                "is_stale": False,
            },
            key_prefix="sos-officer",
            language=pref_lang,
        )

        # Refresh incident with notifications
        refreshed_res = await db.execute(
            select(EmergencyIncident)
            .where(EmergencyIncident.id == incident.id)
            .options(
                selectinload(EmergencyIncident.notifications).selectinload(
                    EmergencyNotification.contact
                )
            )
        )
        return refreshed_res.scalar_one()

    @staticmethod
    async def cancel_incident(
        db: AsyncSession,
        user: User,
        incident_id: uuid.UUID,
        req: SOSCancelRequest,
    ) -> EmergencyIncident:
        """
        Cancels incident (typically within grace window countdown).
        Aborts any pending notifications in outbox so zero external alerts are dispatched.
        """
        now = datetime.now(timezone.utc)
        query = select(EmergencyIncident).where(
            EmergencyIncident.id == incident_id,
            EmergencyIncident.user_id == user.id,
        )
        res = await db.execute(query)
        incident = res.scalar_one_or_none()
        if not incident:
            raise NotFoundException("Emergency incident not found")

        was_active = incident.status == "active"
        incident.status = "cancelled"
        incident.cancelled_at = now
        incident.cancel_reason = req.cancel_reason

        # Abort any queued notifications that haven't been picked up
        notifs_res = await db.execute(
            select(EmergencyNotification).where(
                EmergencyNotification.incident_id == incident.id,
                EmergencyNotification.status == "queued",
            )
        )
        for notif in notifs_res.scalars().all():
            notif.status = "failed"
            notif.failure_reason = "Incident cancelled by user within grace window"

        await db.commit()
        await db.refresh(incident)

        # Only send cancellation update if an SOS alert had actually been activated
        if was_active:
            user_name, pref_lang = await IncidentService._get_user_display(db, user)
            await IncidentService._notify_officers_and_admins(
                db,
                incident=incident,
                triggering_email=user.email,
                template_key="sos_safe_update",
                context={
                    "user_name": user_name,
                    "incident_id": str(incident.id),
                    "outcome": "cancelled",
                    "notes": req.cancel_reason or "Cancelled by user",
                    "timestamp": now.isoformat(),
                },
                key_prefix="sos-cancel",
                language=pref_lang,
            )

        logger.info(f"[SOS CANCELLED] Incident: {incident.id} | Reason: {req.cancel_reason}")
        return incident

    @staticmethod
    async def resolve_incident(
        db: AsyncSession,
        user: User,
        incident_id: uuid.UUID,
        req: SOSResolveRequest,
    ) -> EmergencyIncident:
        """Resolves active incident when user or responder confirms safety."""
        now = datetime.now(timezone.utc)
        query = select(EmergencyIncident).where(
            EmergencyIncident.id == incident_id,
            EmergencyIncident.user_id == user.id,
        )
        res = await db.execute(query)
        incident = res.scalar_one_or_none()
        if not incident:
            raise NotFoundException("Emergency incident not found")

        incident.status = "resolved"
        incident.resolved_at = now
        incident.resolution_notes = req.resolution_notes
        await db.commit()
        await db.refresh(incident)

        user_name, pref_lang = await IncidentService._get_user_display(db, user)
        await IncidentService._notify_officers_and_admins(
            db,
            incident=incident,
            triggering_email=user.email,
            template_key="sos_safe_update",
            context={
                "user_name": user_name,
                "incident_id": str(incident.id),
                "outcome": "marked_safe",
                "notes": req.resolution_notes or "User marked themselves safe.",
                "timestamp": now.isoformat(),
            },
            key_prefix="sos-safe",
            language=pref_lang,
        )
        return incident

    @staticmethod
    async def _get_user_display(db: AsyncSession, user: User) -> tuple[str, str]:
        res = await db.execute(
            select(User).where(User.id == user.id).options(selectinload(User.profile))
        )
        loaded = res.scalar_one_or_none()
        name = user.email.split("@")[0]
        lang = "en"
        if loaded and loaded.profile:
            if loaded.profile.full_name:
                name = loaded.profile.full_name
            if loaded.profile.preferred_language:
                lang = loaded.profile.preferred_language
        return name, lang

    @staticmethod
    async def _notify_officers_and_admins(
        db: AsyncSession,
        *,
        incident: EmergencyIncident,
        triggering_email: str,
        template_key: str,
        context: dict,
        key_prefix: str,
        language: str = "en",
    ) -> None:
        """
        Dispatches independent email alerts (SOS / I'm Safe / active cancel) to:
        - Configured SAFETY_OFFICER_EMAIL
        - Active platform admin accounts
        - Active trusted contacts of the user who have an email and location_permission != 'none'
        Never blocks SOS or claims direct police dispatch.
        """
        recipients: set[str] = set()
        if settings.SAFETY_OFFICER_EMAIL:
            recipients.add(settings.SAFETY_OFFICER_EMAIL.strip().lower())

        admin_res = await db.execute(
            select(User.email).where(User.role == "admin", User.is_active.is_(True))
        )
        for addr in admin_res.scalars().all():
            if addr:
                recipients.add(addr.strip().lower())

        # Independent email channel for trusted contacts with consent != 'none'
        contact_res = await db.execute(
            select(EmergencyContact.email).where(
                EmergencyContact.user_id == incident.user_id,
                EmergencyContact.is_active.is_(True),
                EmergencyContact.location_permission != "none",
                EmergencyContact.email.is_not(None),
            )
        )
        for addr in contact_res.scalars().all():
            if addr and addr.strip():
                recipients.add(addr.strip().lower())

        # Avoid self-emailing if an admin tests SOS from their own account
        recipients.discard(triggering_email.strip().lower())

        for recipient in sorted(recipients):
            try:
                await EmailService.send_templated_email(
                    db,
                    to_email=recipient,
                    template_key=template_key,
                    context=context,
                    idempotency_key=f"{key_prefix}-{incident.id}-{recipient}",
                    language=language,
                    related_entity_type="emergency_incident",
                    related_entity_id=str(incident.id),
                )
            except Exception as exc:
                logger.error(
                    f"[OFFICER/ADMIN EMAIL ERROR] incident={incident.id} to={recipient} err={exc}"
                )

    @staticmethod
    async def acknowledge_alert(
        db: AsyncSession,
        ack_token: str,
    ) -> ContactAckResponse:
        """Public contact acknowledgement endpoint when opening the secure SMS emergency link."""
        now = datetime.now(timezone.utc)
        query = (
            select(EmergencyNotification)
            .where(EmergencyNotification.secure_ack_token == ack_token)
            .options(
                selectinload(EmergencyNotification.incident)
                .selectinload(EmergencyIncident.user)
                .selectinload(User.profile),
                selectinload(EmergencyNotification.contact),
            )
        )
        res = await db.execute(query)
        notif = res.scalar_one_or_none()
        if not notif:
            raise NotFoundException("Invalid or expired emergency acknowledgement token")

        notif.status = "acknowledged"
        notif.acknowledged_at = now
        await db.commit()

        incident = notif.incident
        sharer = incident.user
        sharer_name = sharer.profile.full_name if sharer.profile else sharer.email

        maps_link = f"https://www.google.com/maps/search/?api=1&query={incident.latitude},{incident.longitude}"

        return ContactAckResponse(
            incident_id=incident.id,
            user_name=sharer_name,
            contact_name=notif.contact.name,
            status="acknowledged",
            latitude=incident.latitude,
            longitude=incident.longitude,
            accuracy_meters=incident.accuracy_meters,
            triggered_at=incident.triggered_at,
            acknowledged_at=now,
            emergency_fallback_number="112",
            map_deep_link=maps_link,
        )

    @staticmethod
    async def get_incident_status(
        db: AsyncSession,
        user: User,
        incident_id: uuid.UUID,
    ) -> IncidentDetailResponse:
        """Returns the complete incident status and per-contact delivery receipts."""
        query = (
            select(EmergencyIncident)
            .where(
                EmergencyIncident.id == incident_id,
                EmergencyIncident.user_id == user.id,
            )
            .options(
                selectinload(EmergencyIncident.notifications).selectinload(
                    EmergencyNotification.contact
                )
            )
        )
        res = await db.execute(query)
        incident = res.scalar_one_or_none()
        if not incident:
            raise NotFoundException("Incident not found")

        notification_dtos = [
            NotificationStatusResponse(
                id=n.id,
                contact_id=n.contact_id,
                contact_name=n.contact.name if n.contact else "Unknown",
                recipient_address=n.recipient_address,
                channel=n.channel,
                status=n.status,
                provider_message_id=n.provider_message_id,
                sent_at=n.sent_at,
                delivered_at=n.delivered_at,
                acknowledged_at=n.acknowledged_at,
                failure_reason=n.failure_reason,
            )
            for n in incident.notifications
        ]

        return IncidentDetailResponse(
            id=incident.id,
            user_id=incident.user_id,
            status=incident.status,
            idempotency_key=incident.idempotency_key,
            latitude=incident.latitude,
            longitude=incident.longitude,
            accuracy_meters=incident.accuracy_meters,
            grace_period_seconds=incident.grace_period_seconds,
            triggered_at=incident.triggered_at,
            activated_at=incident.activated_at,
            cancelled_at=incident.cancelled_at,
            resolved_at=incident.resolved_at,
            cancel_reason=incident.cancel_reason,
            resolution_notes=incident.resolution_notes,
            share_token=incident.share_token,
            notifications=notification_dtos,
        )
