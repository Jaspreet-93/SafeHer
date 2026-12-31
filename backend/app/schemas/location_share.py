import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ShareDurationMode = Literal["15m", "30m", "1h", "custom", "manual"]


class LocationShareCreateRequest(BaseModel):
    label: str = Field(default="Temporary Share", min_length=2, max_length=120)
    message: str | None = Field(default=None, max_length=500)
    duration_mode: ShareDurationMode = "30m"
    custom_minutes: int | None = Field(default=None, ge=1, le=1440)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)
    notify_contacts: bool = False
    notify_officer: bool = False


class LocationSharePingRequest(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)


class LocationShareSummary(BaseModel):
    id: uuid.UUID
    label: str
    message: str | None = None
    duration_mode: str
    expires_at: datetime | None
    revoked_at: datetime | None
    is_active: bool
    last_location_at: datetime | None
    last_accuracy_m: float | None
    view_count: int
    created_at: datetime


class LocationShareCreatedResponse(LocationShareSummary):
    # Raw token is returned ONCE on creation — only SHA-256 hash is stored in DB
    share_token: str
    share_url: str
    emailed_recipients: list[str] = Field(default_factory=list)
    email_failures: list[str] = Field(default_factory=list)


class SharedLocationViewResponse(BaseModel):
    label: str
    message: str | None = None
    latitude: float | None
    longitude: float | None
    accuracy_m: float | None
    last_location_at: datetime | None
    age_seconds: int | None
    is_stale: bool
    expires_at: datetime | None
    status_notice: str
