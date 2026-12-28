import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.integrations.payments.mock_razorpay import mock_razorpay_provider
from app.models.user import User
from app.schemas.billing import (
    CheckoutRequest,
    CheckoutResponse,
    PaymentEventResponse,
    PaymentWebhookPayload,
    PlanInfo,
    SubscriptionResponse,
)
from app.services.billing_service import PLAN_CATALOG, BillingService

billing_router = APIRouter(prefix="/billing", tags=["Subscriptions & Billing"])
payment_webhook_router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@billing_router.get("/plans", response_model=list[PlanInfo])
async def get_plans() -> list[PlanInfo]:
    """Public plan catalog. Essential emergency features are free on all plans."""
    return PLAN_CATALOG


@billing_router.get("/me", response_model=SubscriptionResponse)
async def get_my_subscription(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    return await BillingService.get_or_default_subscription(db, current_user.id)


@billing_router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    req: CheckoutRequest,
    current_user: User = Depends(get_current_active_user),
) -> CheckoutResponse:
    return await BillingService.create_checkout(current_user.id, req.plan_code)


@billing_router.post("/cancel", response_model=SubscriptionResponse)
async def cancel_subscription(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    return await BillingService.cancel_subscription(db, current_user.id)


@billing_router.get("/history", response_model=list[PaymentEventResponse])
async def get_billing_history(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[PaymentEventResponse]:
    events = await BillingService.list_history(db, current_user.id)
    return [PaymentEventResponse.model_validate(e) for e in events]


@payment_webhook_router.post("/payments")
async def handle_payment_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_webhook_signature: str | None = Header(None, alias="X-Webhook-Signature"),
) -> dict[str, str]:
    raw_body = await request.body()
    if not mock_razorpay_provider.verify_webhook_signature(raw_body, x_webhook_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing payment webhook signature.",
        )
    try:
        payload = PaymentWebhookPayload.model_validate(json.loads(raw_body))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Malformed payment webhook payload: {exc}",
        ) from exc

    return await BillingService.process_payment_webhook(db, payload)
