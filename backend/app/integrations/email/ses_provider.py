import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.integrations.base import BaseEmailProvider, EmailResult


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def sign_aws_sigv4(
    *,
    method: str,
    host: str,
    canonical_uri: str,
    payload_bytes: bytes,
    region: str,
    service: str,
    access_key: str,
    secret_key: str,
    amz_date: str | None = None,
) -> dict[str, str]:
    """Pure-stdlib AWS Signature Version 4 header signer (no boto3 dependency)."""
    now = datetime.now(timezone.utc)
    amz_dt = amz_date or now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = amz_dt[:8]
    payload_hash = hashlib.sha256(payload_bytes).hexdigest()

    canonical_headers = (
        f"content-type:application/json\n"
        f"host:{host}\n"
        f"x-amz-date:{amz_dt}\n"
    )
    signed_headers = "content-type;host;x-amz-date"
    canonical_request = "\n".join(
        [method, canonical_uri, "", canonical_headers, signed_headers, payload_hash]
    )

    algorithm = "AWS4-HMAC-SHA256"
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            algorithm,
            amz_dt,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )

    k_date = _hmac_sha256(f"AWS4{secret_key}".encode(), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth_header = (
        f"{algorithm} Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return {
        "Content-Type": "application/json",
        "Host": host,
        "X-Amz-Date": amz_dt,
        "Authorization": auth_header,
    }


class SesEmailProvider(BaseEmailProvider):
    """
    AWS SES v2 REST API adapter with pure-stdlib SigV4 signing (zero boto3 dependency).
    Returns honest status="accepted" until SNS/SES event webhook confirms delivery or bounce.
    """

    provider_name = "AWS_SES"

    def __init__(
        self,
        region: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.region = region if region is not None else settings.AWS_SES_REGION
        self.access_key = access_key if access_key is not None else settings.AWS_ACCESS_KEY_ID
        self.secret_key = secret_key if secret_key is not None else settings.AWS_SECRET_ACCESS_KEY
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
        idempotency_key: str | None = None,  # noqa: ARG002
        headers: dict[str, str] | None = None,  # noqa: ARG002
    ) -> EmailResult:
        if not (self.region and self.access_key and self.secret_key):
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="MISSING_CONFIG",
                error_message="AWS_SES_REGION, AWS_ACCESS_KEY_ID, and AWS_SECRET_ACCESS_KEY are required for EMAIL_PROVIDER=ses.",
                retryable=False,
            )

        host = f"email.{self.region}.amazonaws.com"
        canonical_uri = "/v2/email/outbound-emails"
        sender = from_email or self.from_email
        body: dict[str, Any] = {
            "FromEmailAddress": f"{self.from_name} <{sender}>",
            "Destination": {"ToAddresses": [to_email]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": {
                        "Html": {"Data": html_body, "Charset": "UTF-8"},
                        "Text": {"Data": text_body or subject, "Charset": "UTF-8"},
                    },
                }
            },
        }
        if reply_to or settings.EMAIL_REPLY_TO:
            body["ReplyToAddresses"] = [reply_to or settings.EMAIL_REPLY_TO]

        payload_bytes = json.dumps(body, separators=(",", ":")).encode("utf-8")
        req_headers = sign_aws_sigv4(
            method="POST",
            host=host,
            canonical_uri=canonical_uri,
            payload_bytes=payload_bytes,
            region=self.region,
            service="ses",
            access_key=self.access_key,
            secret_key=self.secret_key,
        )

        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                res = await client.post(
                    f"https://{host}{canonical_uri}",
                    content=payload_bytes,
                    headers=req_headers,
                )

            if 200 <= res.status_code < 300:
                data = res.json()
                msg_id = str(data.get("MessageId", "")) or None
                logger.info(f"[AWS SES ACCEPTED] ID: {msg_id} | To: {to_email}")
                return EmailResult(
                    success=True,
                    provider=self.provider_name,
                    message_id=msg_id,
                    status="accepted",
                )

            retryable = res.status_code == 429 or res.status_code >= 500
            err_detail = res.text[:300]
            logger.error(f"[AWS SES ERROR] HTTP {res.status_code}: {err_detail}")
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code=f"HTTP_{res.status_code}",
                error_message=f"AWS SES error (HTTP {res.status_code}): {err_detail}",
                retryable=retryable,
            )
        except Exception as exc:
            logger.error(f"[AWS SES NETWORK ERROR] {exc}")
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="NETWORK_ERROR",
                error_message=str(exc),
                retryable=True,
            )
