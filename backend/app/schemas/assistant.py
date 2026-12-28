import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SupportedLanguage = Literal["en", "hi", "pa"]

AutomationTrigger = Literal[
    "sos_activated",
    "journey_started",
    "journey_checkin_missed",
    "timer_expired",
    "location_sharing_started",
    "location_sharing_stopped",
]

AutomationAction = Literal[
    "notify_contacts",
    "send_email",
    "send_push",
    "record_event",
    "request_checkin",
]


class AssistantActionCard(BaseModel):
    type: Literal["call_112", "trigger_sos", "open_places", "open_guardian"]
    label: str
    href: str | None = None


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: SupportedLanguage = "en"
    conversation_id: uuid.UUID | None = None


class AssistantChatResponse(BaseModel):
    conversation_id: uuid.UUID
    language: SupportedLanguage
    emergency_detected: bool
    reply: str
    source_type: Literal["crisis_fast_path", "ai_suggestion", "fallback_guidance", "refusal"]
    is_mock: bool
    disclaimer: str
    actions: list[AssistantActionCard] = []


class AssistantConversationSummary(BaseModel):
    id: uuid.UUID
    language: str
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AutomationRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    trigger_event: AutomationTrigger
    action_type: AutomationAction
    condition_note: str | None = Field(default=None, max_length=255)
    consent_granted: bool = False
    is_enabled: bool = False
    max_retries: int = Field(default=2, ge=0, le=3)


class AutomationRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    condition_note: str | None = Field(default=None, max_length=255)
    consent_granted: bool | None = None
    is_enabled: bool | None = None


class AutomationRuleResponse(BaseModel):
    id: uuid.UUID
    name: str
    trigger_event: str
    action_type: str
    condition_note: str | None
    consent_granted: bool
    consent_granted_at: datetime | None
    is_enabled: bool
    max_retries: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AutomationExecutionResponse(BaseModel):
    id: uuid.UUID
    rule_id: uuid.UUID
    trigger_event: str
    action_type: str
    status: str
    attempts: int
    details: str | None
    error_message: str | None
    executed_at: datetime

    model_config = {"from_attributes": True}
