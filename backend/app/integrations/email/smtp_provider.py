import asyncio
import smtplib
import uuid
from email.message import EmailMessage
from email.utils import formataddr

from app.core.config import settings
from app.core.logging import logger
from app.integrations.base import BaseEmailProvider, EmailResult


class SmtpEmailProvider(BaseEmailProvider):
    """
    Provider-independent SMTP transactional email adapter (stdlib smtplib).
    Runs blocking socket I/O inside asyncio.to_thread to avoid blocking FastAPI's event loop.
    Fails loudly when SMTP_HOST is missing — never silently fakes delivery.
    """

    provider_name = "SMTP"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        use_tls: bool | None = None,
        use_ssl: bool | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.host = host if host is not None else settings.SMTP_HOST
        self.port = port if port is not None else settings.SMTP_PORT
        self.user = user if user is not None else settings.SMTP_USER
        self.password = password if password is not None else settings.SMTP_PASSWORD
        self.from_email = from_email or settings.effective_email_from
        self.from_name = from_name or settings.EMAIL_FROM_NAME
        self.use_tls = settings.SMTP_USE_TLS if use_tls is None else use_tls
        self.use_ssl = settings.SMTP_USE_SSL if use_ssl is None else use_ssl
        self.timeout = timeout

    def _build_message(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str | None,
        from_email: str | None,
        reply_to: str | None,
        headers: dict[str, str] | None,
    ) -> tuple[EmailMessage, str]:
        msg = EmailMessage()
        msg_id = f"<{uuid.uuid4()}@{(from_email or self.from_email).split('@')[-1]}>"
        msg["Message-ID"] = msg_id
        msg["Subject"] = subject
        msg["From"] = formataddr((self.from_name, from_email or self.from_email))
        msg["To"] = to_email
        if reply_to or settings.EMAIL_REPLY_TO:
            msg["Reply-To"] = reply_to or settings.EMAIL_REPLY_TO  # type: ignore[assignment]
        msg["Auto-Submitted"] = "auto-generated"
        for k, v in (headers or {}).items():
            # Prevent header injection via CR/LF
            clean_v = str(v).replace("\r", " ").replace("\n", " ")
            if k not in msg:
                msg[k] = clean_v

        msg.set_content(text_body or "Please view this alert in an HTML-capable email client.")
        msg.add_alternative(html_body, subtype="html")
        return msg, msg_id.strip("<>")

    def _send_sync(self, msg: EmailMessage) -> None:
        if not self.host:
            raise RuntimeError("SMTP_HOST is not configured.")
        if self.use_ssl:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as server:
                if self.user and self.password:
                    server.login(self.user, self.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as server:
                server.ehlo()
                if self.use_tls:
                    server.starttls()
                    server.ehlo()
                if self.user and self.password:
                    server.login(self.user, self.password)
                server.send_message(msg)

    async def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str | None = None,
        *,
        from_email: str | None = None,
        reply_to: str | None = None,
        idempotency_key: str | None = None,  # noqa: ARG002
        headers: dict[str, str] | None = None,
    ) -> EmailResult:
        if not self.host:
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="MISSING_CONFIG",
                error_message="SMTP_HOST is not configured for EMAIL_PROVIDER=smtp.",
                retryable=False,
            )

        msg, message_id = self._build_message(
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            from_email=from_email,
            reply_to=reply_to,
            headers=headers,
        )

        try:
            await asyncio.to_thread(self._send_sync, msg)
            logger.info(f"[SMTP EMAIL SENT] ID: {message_id} | To: {to_email}")
            return EmailResult(
                success=True,
                provider=self.provider_name,
                message_id=message_id,
                # SMTP acceptance never proves inbox delivery
                status="sent",
            )
        except smtplib.SMTPRecipientsRefused as exc:
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="RECIPIENT_REFUSED",
                error_message=str(exc),
                retryable=False,
            )
        except smtplib.SMTPAuthenticationError as exc:
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="AUTH_FAILED",
                error_message=f"SMTP authentication failed (code {exc.smtp_code}).",
                retryable=False,
            )
        except Exception as exc:
            logger.error(f"[SMTP EMAIL ERROR] {exc}")
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="SMTP_ERROR",
                error_message=str(exc),
                retryable=True,
            )
