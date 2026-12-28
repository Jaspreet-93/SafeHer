import uuid
from datetime import datetime

from pydantic import BaseModel, Field

# ─── Journey Guardian DTOs ────────────────────────────────────────────────────

class JourneyCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    origin_label: str | None = Field(default=None, max_length=255)
    origin_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    origin_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    destination_label: str = Field(min_length=2, max_length=255)
    destination_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    destination_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    eta_minutes: int | None = Field(default=None, ge=5, le=1440)
    checkin_interval_minutes: int = Field(default=15, ge=1, le=240)
    grace_window_minutes: int = Field(default=5, ge=1, le=30)
    contact_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class JourneyCheckinRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)


class JourneyExtendRequest(BaseModel):
    extend_minutes: int = Field(ge=1, le=240)


class JourneyParticipantResponse(BaseModel):
    id: uuid.UUID
    contact_id: uuid.UUID
    share_location: bool
    notified_at: datetime | None
    delivery_status: str | None
    failure_reason: str | None

    model_config = {"from_attributes": True}


class JourneyCheckinResponse(BaseModel):
    id: uuid.UUID
    status: str
    note: str | None
    latitude: float | None
    longitude: float | None
    accuracy_m: float | None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class JourneyResponse(BaseModel):
    id: uuid.UUID
    title: str
    origin_label: str | None
    destination_label: str
    status: str
    eta_at: datetime | None
    checkin_interval_minutes: int
    next_checkin_due_at: datetime
    grace_window_minutes: int
    grace_expires_at: datetime | None
    last_lat: float | None
    last_lng: float | None
    last_accuracy_m: float | None
    last_location_at: datetime | None
    escalation_reason: str | None
    escalation_dispatch_status: str | None
    escalated_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    participants: list[JourneyParticipantResponse] = []
    checkins: list[JourneyCheckinResponse] = []

    model_config = {"from_attributes": True}


# ─── Safety Timer DTOs ────────────────────────────────────────────────────────

class SafetyTimerCreateRequest(BaseModel):
    label: str = Field(min_length=2, max_length=160)
    note: str | None = Field(default=None, max_length=500)
    duration_minutes: int = Field(ge=1, le=1440)
    reminder_minutes_before: int = Field(default=5, ge=0, le=120)
    grace_window_minutes: int = Field(default=5, ge=1, le=30)
    contact_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class SafetyTimerExtendRequest(BaseModel):
    extend_minutes: int = Field(ge=1, le=240)


class SafetyTimerContactResponse(BaseModel):
    id: uuid.UUID
    contact_id: uuid.UUID
    notified_at: datetime | None
    delivery_status: str | None
    failure_reason: str | None

    model_config = {"from_attributes": True}


class SafetyTimerResponse(BaseModel):
    id: uuid.UUID
    label: str
    note: str | None
    duration_minutes: int
    reminder_minutes_before: int
    grace_window_minutes: int
    status: str
    expires_at: datetime
    reminder_sent_at: datetime | None
    grace_expires_at: datetime | None
    escalation_reason: str | None
    escalation_dispatch_status: str | None
    escalated_at: datetime | None
    confirmed_safe_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    contacts: list[SafetyTimerContactResponse] = []

    model_config = {"from_attributes": True}


# ─── Server-Side Processor DTO ────────────────────────────────────────────────

class GuardianTickResult(BaseModel):
    checked_at: datetime
    journey_prompts_sent: int = 0
    journeys_escalated: int = 0
    timer_reminders_sent: int = 0
    timers_prompted: int = 0
    timers_escalated: int = 0
    dispatch_failures: int = 0
