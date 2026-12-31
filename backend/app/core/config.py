import json

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_KEY = "insecure-dev-secret-key-change-in-production-min-32-chars-long"
_DEV_WEBHOOK_SECRET = "default-insecure-webhook-secret-change-in-prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "SafeHer"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = Field(
        default=_DEV_SECRET_KEY,
        min_length=32,
    )
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    # CORS
    ALLOWED_ORIGINS: list[str] | str = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Database
    DATABASE_URL: str = (
        "postgresql+asyncpg://safeher_user:safeher_password@localhost:5432/safeher_db"
    )

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security & Tokens
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ALGORITHM: str = "HS256"

    # Providers
    SMS_PROVIDER: str = "mock"
    WHATSAPP_PROVIDER: str = "mock"  # mock | meta_cloud
    PUSH_PROVIDER: str = "mock"
    EMAIL_PROVIDER: str = "mock"
    MAPS_PROVIDER: str = "mock"
    PAYMENTS_PROVIDER: str = "mock"
    LLM_PROVIDER: str = "mock"

    # Meta WhatsApp Business Cloud API (backend-only secrets; never exposed to frontend)
    WHATSAPP_ACCESS_TOKEN: str | None = None
    WHATSAPP_PHONE_NUMBER_ID: str | None = None
    WHATSAPP_API_VERSION: str = "v21.0"
    WHATSAPP_TEMPLATE_NAME: str | None = None
    WHATSAPP_TEMPLATE_LANG: str = "en"
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: str | None = None
    WHATSAPP_APP_SECRET: str | None = None

    # SMS & DLT Credentials (India)
    SMS_DLT_SENDER_ID: str = "SAFEHR"
    FAST2SMS_API_KEY: str | None = None
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = None
    TWILIO_FROM_PHONE: str | None = None

    # SMTP / Transactional Emergency Email
    EMAIL_FROM_NAME: str = "SafeHer Emergency Alerts"
    EMAIL_FROM_ADDRESS: str | None = None
    EMAIL_REPLY_TO: str | None = None
    EMAIL_MAX_RETRIES: int = 3
    EMAIL_RATE_LIMIT_PER_HOUR: int = 10
    EMAIL_WEBHOOK_SECRET: str | None = None

    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str = "emergency@safeher.internal"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False

    # Resend API
    RESEND_API_KEY: str | None = None

    # AWS SES v2 (pure stdlib SigV4 signing)
    AWS_SES_REGION: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None

    # Web Push (VAPID)
    VAPID_PUBLIC_KEY: str | None = None
    VAPID_PRIVATE_KEY: str | None = None

    # Webhook Security
    WEBHOOK_SECRET: str = _DEV_WEBHOOK_SECRET

    # Emergency Primary Contact
    EMERGENCY_NUMBER_PRIMARY: str = "112"

    # Optional authorized Safety Officer / HQ email notified on every activated SOS
    # (NOT a substitute for 112 and NOT direct police dispatch)
    SAFETY_OFFICER_EMAIL: str | None = None

    # Optional Google Maps / Geolocation API (server-side proxy only — never exposed to browser JS)
    GOOGLE_MAPS_API_KEY: str | None = None
    GOOGLE_GEOLOCATION_API_KEY: str | None = None

    # Optional OSRM routing provider for Module 13 (defaults to honest corridor estimate [MOCK])
    ROUTING_PROVIDER: str = "corridor_mock"
    OSRM_BASE_URL: str | None = None
    ROUTING_TIMEOUT_SECONDS: float = 6.0

    # Opt-in server-side background scheduler for Journey Guardian / Safety Timer
    ENABLE_GUARDIAN_SCHEDULER: bool = False
    GUARDIAN_POLL_INTERVAL_SECONDS: int = 30

    # LLM Safety Assistant (optional; uses [MOCK] when absent)
    LLM_API_KEY: str | None = None
    LLM_API_BASE_URL: str | None = None
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: float = 8.0

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            if self.SECRET_KEY == _DEV_SECRET_KEY:
                raise ValueError("SECRET_KEY must be overridden with a secure random value in production.")
            if self.WEBHOOK_SECRET == _DEV_WEBHOOK_SECRET:
                raise ValueError("WEBHOOK_SECRET must be overridden with a secure random value in production.")
            if self.DEBUG:
                raise ValueError("DEBUG must be false in production.")
            provider = self.EMAIL_PROVIDER.lower()
            if provider == "smtp" and not self.SMTP_HOST:
                raise ValueError("SMTP_HOST is required when EMAIL_PROVIDER=smtp in production.")
            if provider == "resend" and not self.RESEND_API_KEY:
                raise ValueError("RESEND_API_KEY is required when EMAIL_PROVIDER=resend in production.")
            if provider == "ses" and not (
                self.AWS_SES_REGION and self.AWS_ACCESS_KEY_ID and self.AWS_SECRET_ACCESS_KEY
            ):
                raise ValueError(
                    "AWS_SES_REGION, AWS_ACCESS_KEY_ID, and AWS_SECRET_ACCESS_KEY are required when EMAIL_PROVIDER=ses in production."
                )
        return self

    @property
    def effective_email_from(self) -> str:
        return self.EMAIL_FROM_ADDRESS or self.SMTP_FROM_EMAIL

    @property
    def effective_email_webhook_secret(self) -> str:
        return self.EMAIL_WEBHOOK_SECRET or self.WEBHOOK_SECRET

    @property
    def effective_google_geo_key(self) -> str | None:
        return self.GOOGLE_GEOLOCATION_API_KEY or self.GOOGLE_MAPS_API_KEY


settings = Settings()
