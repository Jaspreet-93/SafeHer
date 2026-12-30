from app.core.config import settings
from app.integrations.base import BaseEmailProvider
from app.integrations.email.resend_provider import ResendEmailProvider
from app.integrations.email.ses_provider import SesEmailProvider
from app.integrations.email.smtp_provider import SmtpEmailProvider
from app.integrations.mock.email import mock_email_provider


def get_email_provider(provider_name: str | None = None) -> BaseEmailProvider:
    """
    Factory returning the configured transactional email provider.
    Never falls back silently to mock when a real provider is explicitly requested.
    """
    name = (provider_name or settings.EMAIL_PROVIDER or "mock").strip().lower()
    if name == "smtp":
        return SmtpEmailProvider()
    if name == "resend":
        return ResendEmailProvider()
    if name == "ses":
        return SesEmailProvider()
    if name == "mock":
        return mock_email_provider
    raise ValueError(f"Unsupported EMAIL_PROVIDER: '{name}'. Expected one of: mock, smtp, resend, ses.")


def get_email_provider_health() -> dict[str, object]:
    """Returns non-secret readiness metadata for the configured email provider."""
    name = (settings.EMAIL_PROVIDER or "mock").strip().lower()
    is_mock = name == "mock"
    if name == "smtp":
        configured = bool(settings.SMTP_HOST)
        missing = [] if settings.SMTP_HOST else ["SMTP_HOST"]
    elif name == "resend":
        configured = bool(settings.RESEND_API_KEY)
        missing = [] if settings.RESEND_API_KEY else ["RESEND_API_KEY"]
    elif name == "ses":
        missing = [
            k
            for k, v in (
                ("AWS_SES_REGION", settings.AWS_SES_REGION),
                ("AWS_ACCESS_KEY_ID", settings.AWS_ACCESS_KEY_ID),
                ("AWS_SECRET_ACCESS_KEY", settings.AWS_SECRET_ACCESS_KEY),
            )
            if not v
        ]
        configured = len(missing) == 0
    else:
        configured = True
        missing = []

    return {
        "provider": name,
        "is_mock": is_mock,
        "credentials_configured": configured,
        "missing_env_vars": missing,
        "from_address": settings.effective_email_from,
        "from_name": settings.EMAIL_FROM_NAME,
    }


__all__ = [
    "BaseEmailProvider",
    "ResendEmailProvider",
    "SesEmailProvider",
    "SmtpEmailProvider",
    "get_email_provider",
    "get_email_provider_health",
]
