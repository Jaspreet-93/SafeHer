import json
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.integrations.base import BaseEmailProvider
from app.integrations.email import get_email_provider
from app.models.email import EmailDeliveryLog, EmailSuppression, EmailWebhookEvent
from app.models.incident import EmergencyNotification
from app.services.email_templates import render_email_template

EMERGENCY_TEMPLATES = frozenset({"sos_alert"})


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def build_frontend_link(path: str, params: dict[str, str] | None = None) -> str:
    """Builds safe links strictly against FRONTEND_BASE_URL (prevents open redirects)."""
    base = settings.FRONTEND_BASE_URL.rstrip("/")
    clean_path = path if path.startswith("/") else f"/{path}"
    if params:
        return f"{base}{clean_path}?{urlencode(params)}"
    return f"{base}{clean_path}"


def _backoff_seconds(retry_count: int) -> int:
    # Exponential backoff: 60s, 120s, 240s, ... capped at 1 hour
    return min(3600, 60 * (2 ** max(0, retry_count - 1)))


class EmailService:
    """
    Provider-independent transactional emergency email service.
    Guarantees:
    - Idempotency by idempotency_key
    - Active suppression enforcement (hard_bounce / complaint)
    - Non-SOS rate limiting isolated from emergency sos_alert sends
    - Honest status tracking (accepted/sent != delivered until verified webhook)
    - Exponential backoff retries + permanent-failure dead-lettering
    """

    @staticmethod
    async def is_suppressed(db: AsyncSession, email: str) -> EmailSuppression | None:
        normalized = _normalize_email(email)
        res = await db.execute(
            select(EmailSuppression).where(
                EmailSuppression.email == normalized,
                EmailSuppression.lifted_at.is_(None),
            )
        )
        return res.scalar_one_or_none()

    @staticmethod
    async def _is_rate_limited(
        db: AsyncSession, recipient_email: str, template_key: str, now: datetime
    ) -> bool:
        # Never let non-SOS mail rate limits starve an emergency SOS alert
        if template_key in EMERGENCY_TEMPLATES:
            return False
        limit = max(1, settings.EMAIL_RATE_LIMIT_PER_HOUR)
        window_start = now - timedelta(hours=1)
        res = await db.execute(
            select(func.count(EmailDeliveryLog.id)).where(
                EmailDeliveryLog.recipient_email == recipient_email,
                EmailDeliveryLog.template_key == template_key,
                EmailDeliveryLog.created_at >= window_start,
                EmailDeliveryLog.status.in_(("queued", "accepted", "sent", "delivered")),
            )
        )
        count = int(res.scalar() or 0)
        return count >= limit

    @staticmethod
    async def send_templated_email(
        db: AsyncSession,
        *,
        to_email: str,
        template_key: str,
        context: dict[str, Any],
        idempotency_key: str,
        language: str | None = "en",
        related_entity_type: str | None = None,
        related_entity_id: str | None = None,
        provider: BaseEmailProvider | None = None,
        now: datetime | None = None,
    ) -> EmailDeliveryLog:
        ts = now or datetime.now(timezone.utc)
        recipient = _normalize_email(to_email)

        # 1. Idempotency check
        existing_res = await db.execute(
            select(EmailDeliveryLog).where(EmailDeliveryLog.idempotency_key == idempotency_key)
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            logger.info(f"[EMAIL IDEMPOTENT HIT] key={idempotency_key} status={existing.status}")
            return existing

        rendered = render_email_template(template_key, context, language=language)
        active_provider = provider or get_email_provider()
        provider_label = getattr(active_provider, "provider_name", settings.EMAIL_PROVIDER.upper())

        log = EmailDeliveryLog(
            idempotency_key=idempotency_key,
            template_key=rendered.template_key,
            language=rendered.language,
            provider=provider_label,
            recipient_email=recipient,
            subject=rendered.subject[:255],
            html_body=rendered.html_body,
            text_body=rendered.text_body,
            status="queued",
            max_retries=max(0, settings.EMAIL_MAX_RETRIES),
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            created_at=ts,
            updated_at=ts,
        )
        db.add(log)

        # 2. Suppression check
        suppression = await EmailService.is_suppressed(db, recipient)
        if suppression:
            log.status = "suppressed"
            log.last_error = f"Recipient suppressed ({suppression.reason})"
            await db.commit()
            await db.refresh(log)
            logger.warning(f"[EMAIL SUPPRESSED] to={recipient} reason={suppression.reason}")
            return log

        # 3. Rate limit check (non-SOS only)
        if await EmailService._is_rate_limited(db, recipient, rendered.template_key, ts):
            log.status = "failed"
            log.last_error = (
                f"Rate limit exceeded ({settings.EMAIL_RATE_LIMIT_PER_HOUR}/hour) for template '{rendered.template_key}'."
            )
            log.next_retry_at = None
            await db.commit()
            await db.refresh(log)
            logger.warning(f"[EMAIL RATE LIMITED] to={recipient} template={rendered.template_key}")
            return log

        await db.flush()
        await EmailService._dispatch_log(log, active_provider, ts)
        await db.commit()
        await db.refresh(log)
        return log

    @staticmethod
    async def _dispatch_log(
        log: EmailDeliveryLog, provider: BaseEmailProvider, ts: datetime
    ) -> None:
        result = await provider.send_email(
            to_email=log.recipient_email,
            subject=log.subject,
            html_body=log.html_body,
            text_body=log.text_body,
            from_email=settings.effective_email_from,
            reply_to=settings.EMAIL_REPLY_TO,
            idempotency_key=log.idempotency_key,
            headers={"X-SafeHer-Template": log.template_key},
        )
        log.provider = result.provider
        log.updated_at = ts

        if result.success:
            # Never mark delivered from send acceptance; webhook promotes to delivered
            log.status = "accepted" if result.status == "accepted" else "sent"
            log.provider_message_id = result.message_id
            log.sent_at = ts
            log.last_error = None
            log.next_retry_at = None
            return

        log.last_error = (result.error_message or "Email dispatch failed")[:500]
        if result.retryable and log.retry_count < log.max_retries:
            log.retry_count += 1
            log.status = "queued"
            log.next_retry_at = ts + timedelta(seconds=_backoff_seconds(log.retry_count))
        else:
            log.status = "failed"
            log.next_retry_at = None

    @staticmethod
    async def retry_due_emails(
        db: AsyncSession,
        *,
        max_batch_size: int = 50,
        provider: BaseEmailProvider | None = None,
        now: datetime | None = None,
    ) -> dict[str, int]:
        ts = now or datetime.now(timezone.utc)
        res = await db.execute(
            select(EmailDeliveryLog)
            .where(
                EmailDeliveryLog.status == "queued",
                EmailDeliveryLog.next_retry_at.is_not(None),
                EmailDeliveryLog.next_retry_at <= ts,
            )
            .order_by(EmailDeliveryLog.next_retry_at.asc())
            .limit(max_batch_size)
        )
        due_logs = list(res.scalars().all())
        active_provider = provider or get_email_provider()

        sent_ok = 0
        requeued = 0
        dead_lettered = 0

        for log in due_logs:
            # Re-check suppression before retrying
            suppression = await EmailService.is_suppressed(db, log.recipient_email)
            if suppression:
                log.status = "suppressed"
                log.next_retry_at = None
                log.last_error = f"Recipient suppressed ({suppression.reason})"
                dead_lettered += 1
                continue

            await EmailService._dispatch_log(log, active_provider, ts)
            if log.status in ("sent", "accepted"):
                sent_ok += 1
            elif log.status == "queued":
                requeued += 1
            else:
                dead_lettered += 1

        await db.commit()
        return {
            "processed": len(due_logs),
            "sent": sent_ok,
            "requeued": requeued,
            "dead_lettered": dead_lettered,
        }

    @staticmethod
    async def upsert_suppression(
        db: AsyncSession,
        *,
        email: str,
        reason: str,
        source_provider: str | None = None,
        source_event_id: str | None = None,
    ) -> EmailSuppression:
        normalized = _normalize_email(email)
        res = await db.execute(
            select(EmailSuppression).where(EmailSuppression.email == normalized)
        )
        existing = res.scalar_one_or_none()
        if existing:
            existing.reason = reason
            existing.source_provider = source_provider
            existing.source_event_id = source_event_id
            existing.lifted_at = None
            existing.lifted_reason = None
            return existing

        record = EmailSuppression(
            email=normalized,
            reason=reason,
            source_provider=source_provider,
            source_event_id=source_event_id,
        )
        db.add(record)
        return record

    @staticmethod
    async def process_webhook_event(
        db: AsyncSession,
        *,
        provider: str,
        provider_event_id: str,
        event_type: str,
        provider_message_id: str | None = None,
        recipient_email: str | None = None,
        error_message: str | None = None,
        event_timestamp: datetime | None = None,
        raw_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ts = event_timestamp or datetime.now(timezone.utc)

        # 1. Idempotency check on provider_event_id
        dup_res = await db.execute(
            select(EmailWebhookEvent).where(
                EmailWebhookEvent.provider_event_id == provider_event_id
            )
        )
        if dup_res.scalar_one_or_none():
            return {"status": "duplicate", "provider_event_id": provider_event_id}

        normalized_event = event_type.strip().lower()
        normalized_email = _normalize_email(recipient_email) if recipient_email else None

        db.add(
            EmailWebhookEvent(
                provider=provider,
                provider_event_id=provider_event_id,
                event_type=normalized_event,
                recipient_email=normalized_email,
                provider_message_id=provider_message_id,
                payload_json=json.dumps(raw_payload)[:4000] if raw_payload else None,
                processed_at=ts,
            )
        )

        # 2. Update EmailDeliveryLog if matched
        delivery_log: EmailDeliveryLog | None = None
        if provider_message_id:
            log_res = await db.execute(
                select(EmailDeliveryLog).where(
                    EmailDeliveryLog.provider_message_id == provider_message_id
                )
            )
            delivery_log = log_res.scalar_one_or_none()

        suppressed = False
        new_status: str | None = None

        if normalized_event in ("delivered", "delivery"):
            new_status = "delivered"
            if delivery_log:
                delivery_log.status = "delivered"
                delivery_log.delivered_at = ts
                delivery_log.updated_at = ts
        elif normalized_event in ("hard_bounce", "bounced", "permanent_bounce"):
            new_status = "bounced"
            if delivery_log:
                delivery_log.status = "bounced"
                delivery_log.bounce_type = "hard"
                delivery_log.last_error = (error_message or "Hard bounce")[:500]
                delivery_log.next_retry_at = None
                delivery_log.updated_at = ts
            target_email = normalized_email or (delivery_log.recipient_email if delivery_log else None)
            if target_email:
                await EmailService.upsert_suppression(
                    db,
                    email=target_email,
                    reason="hard_bounce",
                    source_provider=provider,
                    source_event_id=provider_event_id,
                )
                suppressed = True
        elif normalized_event in ("soft_bounce", "deferred", "transient_bounce"):
            new_status = "bounced"
            if delivery_log:
                delivery_log.status = "bounced"
                delivery_log.bounce_type = "soft"
                delivery_log.last_error = (error_message or "Soft bounce / deferred")[:500]
                delivery_log.updated_at = ts
        elif normalized_event in ("complaint", "complained", "spam"):
            new_status = "complained"
            if delivery_log:
                delivery_log.status = "complained"
                delivery_log.last_error = (error_message or "Recipient marked message as spam")[:500]
                delivery_log.next_retry_at = None
                delivery_log.updated_at = ts
            target_email = normalized_email or (delivery_log.recipient_email if delivery_log else None)
            if target_email:
                await EmailService.upsert_suppression(
                    db,
                    email=target_email,
                    reason="complaint",
                    source_provider=provider,
                    source_event_id=provider_event_id,
                )
                suppressed = True
        elif normalized_event in ("failed", "rejected", "dropped"):
            new_status = "failed"
            if delivery_log:
                delivery_log.status = "failed"
                delivery_log.last_error = (error_message or "Provider rejected email")[:500]
                delivery_log.next_retry_at = None
                delivery_log.updated_at = ts
        elif normalized_event in ("sent", "accepted"):
            new_status = "accepted" if normalized_event == "accepted" else "sent"
            if delivery_log and delivery_log.status not in ("delivered", "bounced", "complained"):
                delivery_log.status = new_status
                delivery_log.updated_at = ts
        else:
            new_status = "unknown"

        # 3. Sync matching EmergencyNotification (if SOS fell back to email)
        synced_notification_id: str | None = None
        if provider_message_id:
            notif_res = await db.execute(
                select(EmergencyNotification).where(
                    EmergencyNotification.provider_message_id == provider_message_id
                )
            )
            notif = notif_res.scalar_one_or_none()
            if notif:
                if new_status == "delivered":
                    notif.status = "delivered"
                    notif.delivered_at = ts
                elif new_status in ("bounced", "complained", "failed"):
                    notif.status = "failed"
                    notif.failure_reason = (error_message or f"Email {new_status}")[:500]
                synced_notification_id = str(notif.id)

        await db.commit()
        return {
            "status": "processed",
            "provider_event_id": provider_event_id,
            "new_status": new_status,
            "suppressed": suppressed,
            "delivery_log_id": str(delivery_log.id) if delivery_log else None,
            "synced_notification_id": synced_notification_id,
        }
