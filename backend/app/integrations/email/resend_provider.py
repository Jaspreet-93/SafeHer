from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.integrations.base import BaseEmailProvider, EmailResult


class ResendEmailProvider(BaseEmailProvider):
    """
    Resend REST API adapter (uses existing httpx dependency).
    Supports Idempotency-Key header and returns honest status="accepted" until webhook confirms delivery.
    """

    provider_name = "RESEND"
    API_URL = "https://api.resend.com/emails"

    def __init__(
        self,
        api_key: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.RESEND_API_KEY
        self.from_email = from_email or settings.effective_email_from
        self.from_name = from_name or settings.EMAIL_FROM_NAME
        self.timeout = timeout
        self.transport = transport

    async def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str | None = None,
        *,
        from_email: str | None = None,
        reply_to: str | None = None,
        idempotency_key: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> EmailResult:
        if not self.api_key:
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="MISSING_CONFIG",
                error_message="RESEND_API_KEY is not configured for EMAIL_PROVIDER=resend.",
                retryable=False,
            )

        sender = from_email or self.from_email
        payload: dict[str, Any] = {
            "from": f"{self.from_name} <{sender}>",
            "to": [to_email],
            "subject": subject,
            "html": html_body,
        }
        if text_body:
            payload["text"] = text_body
        if reply_to or settings.EMAIL_REPLY_TO:
            payload["reply_to"] = reply_to or settings.EMAIL_REPLY_TO
        if headers:
            payload["headers"] = headers

        req_headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            req_headers["Idempotency-Key"] = idempotency_key[:256]

        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                res = await client.post(self.API_URL, json=payload, headers=req_headers)

            if 200 <= res.status_code < 300:
                data = res.json()
                msg_id = str(data.get("id", "")) or None
                logger.info(f"[RESEND EMAIL ACCEPTED] ID: {msg_id} | To: {to_email}")
                return EmailResult(
                    success=True,
                    provider=self.provider_name,
                    message_id=msg_id,
                    status="accepted",
                )

            retryable = res.status_code == 429 or res.status_code >= 500
            err_detail = res.text[:300]
            logger.error(f"[RESEND EMAIL ERROR] HTTP {res.status_code}: {err_detail}")
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code=f"HTTP_{res.status_code}",
                error_message=f"Resend API error (HTTP {res.status_code}): {err_detail}",
                retryable=retryable,
            )
        except Exception as exc:
            logger.error(f"[RESEND NETWORK ERROR] {exc}")
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="NETWORK_ERROR",
                error_message=str(exc),
                retryable=True,
            )
