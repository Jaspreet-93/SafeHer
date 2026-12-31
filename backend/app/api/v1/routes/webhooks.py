import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import logger
from app.models.incident import EmergencyNotification

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class DLRWebhookPayload(BaseModel):
    message_id: str = Field(description="Carrier message identifier")
    status: str = Field(description="Carrier delivery status (delivered, failed, etc.)")
    phone_number: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    timestamp: datetime | None = None


def verify_webhook_hmac(body_bytes: bytes, signature_header: str | None) -> bool:
    """Verifies SHA-256 HMAC signature against raw payload bytes."""
    if not signature_header:
        return False
    expected_sig = hmac.new(
        settings.WEBHOOK_SECRET.encode("utf-8"),
        body_bytes,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_sig, signature_header)


@router.post("/sms/dlr")
async def handle_sms_dlr_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_webhook_signature: str | None = Header(None, alias="X-Webhook-Signature"),
) -> dict[str, Any]:
    """
    Carrier Delivery Receipt (DLR) Webhook.
    Verifies HMAC-SHA256 signature to protect against spoofing/tampering.
    Updates outbox notification status to delivered/failed.
    """
    raw_body = await request.body()
    if not verify_webhook_hmac(raw_body, x_webhook_signature):
        logger.warning("[DLR WEBHOOK FORGERY ATTEMPT] Webhook signature invalid or missing.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook signature",
        )

    try:
        data = json.loads(raw_body)
        payload = DLRWebhookPayload.model_validate(data)
    except Exception as e:
        logger.error(f"[DLR WEBHOOK INVALID PAYLOAD] {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Malformed webhook payload: {e}",
        ) from e

    # Lookup EmergencyNotification by provider_message_id
    query = select(EmergencyNotification).where(
        EmergencyNotification.provider_message_id == payload.message_id
    )
    result = await db.execute(query)
    notif = result.scalar_one_or_none()

    if not notif:
        logger.warning(
            f"[DLR WEBHOOK] Notification with provider_message_id {payload.message_id} not found."
        )
        return {
            "status": "ignored",
            "reason": "notification_not_found",
            "message_id": payload.message_id,
        }

    normalized_status = payload.status.lower()
    now = datetime.now(timezone.utc)

    if normalized_status in ("delivered", "delivrd", "success"):
        notif.status = "delivered"
        notif.delivered_at = payload.timestamp or now
    elif normalized_status in ("failed", "undeliv", "undelivered", "rejected"):
        notif.status = "failed"
        notif.failure_reason = payload.error_message or payload.error_code or "Carrier delivery failed"
    else:
        # e.g., "sent", "buffered", "enroute"
        notif.status = "sent"

    await db.commit()
    await db.refresh(notif)
    logger.info(
        f"[DLR WEBHOOK PROCESSED] Notification {notif.id} updated to {notif.status} (Provider Msg ID: {payload.message_id})"
    )

    return {
        "status": "processed",
        "notification_id": str(notif.id),
        "new_status": notif.status,
    }


def _verify_meta_signature(body_bytes: bytes, signature_header: str | None) -> bool:
    """Verifies Meta X-Hub-Signature-256 ('sha256=<hex>') using WHATSAPP_APP_SECRET."""
    secret = settings.WHATSAPP_APP_SECRET
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    provided = signature_header.removeprefix("sha256=").strip().lower()
    expected = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest().lower()
    return hmac.compare_digest(expected, provided)


@router.get("/whatsapp", response_class=PlainTextResponse)
async def verify_whatsapp_webhook(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
) -> PlainTextResponse:
    """Meta WhatsApp Cloud API webhook verification handshake."""
    configured = settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN
    if (
        not configured
        or hub_mode != "subscribe"
        or not hub_verify_token
        or not hmac.compare_digest(configured, hub_verify_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook verification failed.",
        )
    return PlainTextResponse(content=hub_challenge or "", status_code=200)


@router.post("/whatsapp")
async def handle_whatsapp_status_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
) -> dict[str, Any]:
    """
    Meta WhatsApp Cloud API delivery status webhook.
    Updates EmergencyNotification status only when Meta confirms delivered/read/failed.
    Strictly fails closed if WHATSAPP_APP_SECRET is missing or signature is invalid.
    """
    raw_body = await request.body()
    if not _verify_meta_signature(raw_body, x_hub_signature_256):
        logger.warning("[WHATSAPP WEBHOOK FORGERY ATTEMPT] Invalid or missing X-Hub-Signature-256.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Meta webhook signature.",
        )

    try:
        payload = json.loads(raw_body)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Malformed JSON payload: {exc}",
        ) from exc

    updated = 0
    now = datetime.now(timezone.utc)
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for st in value.get("statuses") or []:
                wamid = st.get("id")
                state = str(st.get("status") or "").lower()
                if not wamid:
                    continue
                res = await db.execute(
                    select(EmergencyNotification).where(
                        EmergencyNotification.provider_message_id == wamid
                    )
                )
                notif = res.scalar_one_or_none()
                if not notif:
                    continue
                if state in ("delivered", "read"):
                    notif.status = "delivered"
                    notif.delivered_at = notif.delivered_at or now
                    updated += 1
                elif state == "failed":
                    errors = st.get("errors") or []
                    err_detail = (
                        errors[0].get("title") or errors[0].get("message")
                        if errors and isinstance(errors[0], dict)
                        else "Meta WhatsApp delivery failed"
                    )
                    notif.status = "failed"
                    notif.failure_reason = str(err_detail)[:500]
                    updated += 1
                elif state == "sent" and notif.status == "queued":
                    notif.status = "sent"
                    notif.sent_at = notif.sent_at or now
                    updated += 1

    if updated:
        await db.commit()
    return {"status": "ok", "updated": updated}
