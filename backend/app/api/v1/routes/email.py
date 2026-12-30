import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import logger
from app.core.security import require_role
from app.integrations.email import get_email_provider_health
from app.models.email import EmailDeliveryLog, EmailSuppression
from app.models.organization import AuditLog
from app.models.user import User
from app.schemas.email import (
    EmailDeliveryLogResponse,
    EmailHealthResponse,
    EmailSuppressionResponse,
    EmailWebhookPayload,
    LiftSuppressionRequest,
)
from app.services.email_service import EmailService

email_webhook_router = APIRouter(prefix="/webhooks/email", tags=["email-webhooks"])
email_admin_router = APIRouter(prefix="/admin/email", tags=["admin-email"])


def verify_email_webhook_hmac(body_bytes: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    expected = hmac.new(
        settings.effective_email_webhook_secret.encode("utf-8"),
        body_bytes,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@email_webhook_router.post("/events")
async def handle_email_webhook_event(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_webhook_signature: str | None = Header(None, alias="X-Webhook-Signature"),
) -> dict[str, Any]:
    """
    HMAC-SHA256 verified, idempotent ESP webhook endpoint.
    Handles delivered, hard_bounce, soft_bounce, complaint, and failed events.
    """
    raw_body = await request.body()
    if not verify_email_webhook_hmac(raw_body, x_webhook_signature):
        logger.warning("[EMAIL WEBHOOK FORGERY ATTEMPT] Invalid or missing signature.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook signature",
        )

    try:
        data = json.loads(raw_body)
        payload = EmailWebhookPayload.model_validate(data)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Malformed email webhook payload: {exc}",
        ) from exc

    return await EmailService.process_webhook_event(
        db,
        provider=payload.provider,
        provider_event_id=payload.event_id,
        event_type=payload.event_type,
        provider_message_id=payload.message_id,
        recipient_email=payload.recipient_email,
        error_message=payload.error_message,
        event_timestamp=payload.timestamp,
        raw_payload=data,
    )


@email_admin_router.get("/health", response_model=EmailHealthResponse)
async def get_admin_email_health(
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> EmailHealthResponse:
    meta = get_email_provider_health()
    counts_res = await db.execute(
        select(EmailDeliveryLog.status, func.count(EmailDeliveryLog.id)).group_by(
            EmailDeliveryLog.status
        )
    )
    status_counts = {str(st): int(cnt) for st, cnt in counts_res.all()}
    sup_res = await db.execute(
        select(func.count(EmailSuppression.id)).where(EmailSuppression.lifted_at.is_(None))
    )
    return EmailHealthResponse(
        provider=str(meta["provider"]),
        is_mock=bool(meta["is_mock"]),
        credentials_configured=bool(meta["credentials_configured"]),
        missing_env_vars=list(meta["missing_env_vars"]),  # type: ignore[arg-type]
        from_address=str(meta["from_address"]),
        from_name=str(meta["from_name"]),
        status_counts=status_counts,
        active_suppressions=int(sup_res.scalar() or 0),
    )


@email_admin_router.get("/logs", response_model=list[EmailDeliveryLogResponse])
async def list_admin_email_logs(
    status_filter: str | None = Query(None, alias="status"),
    template_key: str | None = Query(None),
    recipient_email: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[EmailDeliveryLog]:
    stmt = select(EmailDeliveryLog).order_by(EmailDeliveryLog.created_at.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(EmailDeliveryLog.status == status_filter.strip().lower())
    if template_key:
        stmt = stmt.where(EmailDeliveryLog.template_key == template_key.strip().lower())
    if recipient_email:
        stmt = stmt.where(EmailDeliveryLog.recipient_email == recipient_email.strip().lower())
    res = await db.execute(stmt)
    return list(res.scalars().all())


@email_admin_router.get("/suppressions", response_model=list[EmailSuppressionResponse])
async def list_admin_email_suppressions(
    include_lifted: bool = Query(False),
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[EmailSuppression]:
    stmt = select(EmailSuppression).order_by(EmailSuppression.created_at.desc()).limit(200)
    if not include_lifted:
        stmt = stmt.where(EmailSuppression.lifted_at.is_(None))
    res = await db.execute(stmt)
    return list(res.scalars().all())


@email_admin_router.delete("/suppressions/{email}")
async def lift_email_suppression(
    email: str,
    body: LiftSuppressionRequest | None = None,
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    normalized = email.strip().lower()
    res = await db.execute(
        select(EmailSuppression).where(EmailSuppression.email == normalized)
    )
    record = res.scalar_one_or_none()
    if not record or record.lifted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active suppression not found for this email address.",
        )

    reason = body.reason if body else "Verified mailbox by admin"
    record.lifted_at = datetime.now(timezone.utc)
    record.lifted_reason = reason

    db.add(
        AuditLog(
            actor_id=admin.id,
            action="email_suppression_lifted",
            target_type="email_suppression",
            target_id=str(record.id),
            reason=f"{normalized}: {reason}",
        )
    )
    await db.commit()
    return {"status": "lifted", "email": normalized}


@email_admin_router.post("/process-retries")
async def trigger_email_retries(
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    return await EmailService.retry_due_emails(db, max_batch_size=50)
