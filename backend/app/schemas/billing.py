import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PlanCode = Literal["free", "premium", "organization"]


class PlanInfo(BaseModel):
    code: PlanCode
    name: str
    price_inr_monthly: int
    amount_paise: int
    features: list[str]
    emergency_features_included: bool = True


class CheckoutRequest(BaseModel):
    plan_code: Literal["premium", "organization"]


class CheckoutResponse(BaseModel):
    order_id: str
    provider: str
    plan_code: str
    amount_paise: int
    currency: str
    is_mock: bool


class SubscriptionResponse(BaseModel):
    plan_code: str
    status: str
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    entitlements: dict[str, bool]
    never_gated_features: list[str]


class PaymentEventResponse(BaseModel):
    id: uuid.UUID
    provider: str
    provider_event_id: str
    plan_code: str
    amount_paise: int
    currency: str
    status: str
    is_mock: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentWebhookPayload(BaseModel):
    provider_event_id: str = Field(min_length=4, max_length=128)
    user_id: uuid.UUID
    plan_code: Literal["premium", "organization"]
    amount_paise: int = Field(gt=0)
    currency: str = "INR"
    status: Literal["succeeded", "failed", "refunded"]
