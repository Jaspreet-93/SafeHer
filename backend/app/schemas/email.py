import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class EmailWebhookPayload(BaseModel):
    provider: str = Field(default="esp", max_length=64)
    event_id: str = Field(..., min_length=1, max_length=192)
    event_type: str = Field(..., min_length=1, max_length=32)
    message_id: str | None = Field(default=None, max_length=192)
    recipient_email: str | None = Field(default=None, max_length=255)
    error_message: str | None = None
    timestamp: datetime | None = None


class EmailDeliveryLogResponse(BaseModel):
    id: uuid.UUID
    idempotency_key: str
    template_key: str
    language: str
    provider: str
    provider_message_id: str | None = None
    recipient_email: str
    subject: str
    status: str
    bounce_type: str | None = None
    retry_count: int
    max_retries: int
    next_retry_at: datetime | None = None
    last_error: str | None = None
    sent_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class EmailSuppressionResponse(BaseModel):
    id: uuid.UUID
    email: str
    reason: str
    source_provider: str | None = None
    source_event_id: str | None = None
    created_at: datetime
    lifted_at: datetime | None = None
    lifted_reason: str | None = None

    model_config = {"from_attributes": True}


class LiftSuppressionRequest(BaseModel):
    reason: str = Field(default="Verified mailbox by admin", min_length=3, max_length=255)


class EmailHealthResponse(BaseModel):
    provider: str
    is_mock: bool
    credentials_configured: bool
    missing_env_vars: list[str]
    from_address: str
    from_name: str
    status_counts: dict[str, int]
    active_suppressions: int
