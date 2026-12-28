import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.payments.mock_razorpay import mock_razorpay_provider
from app.models.billing import PaymentEvent, Subscription
from app.schemas.billing import (
    CheckoutResponse,
    PaymentWebhookPayload,
    PlanInfo,
    SubscriptionResponse,
)
from app.services.entitlement_service import NEVER_GATED_FEATURES, EntitlementService

PLAN_CATALOG: list[PlanInfo] = [
    PlanInfo(
        code="free",
        name="Free (Essential Safety)",
        price_inr_monthly=0,
        amount_paise=0,
        features=[
            "Unlimited Smart SOS & 112 calling",
            "Trusted contacts & verification",
            "Emergency notifications & basic live location",
            "Safe Places nearby & Community reports",
        ],
    ),
    PlanInfo(
        code="premium",
        name="Premium Personal",
        price_inr_monthly=199,
        amount_paise=19900,
        features=[
            "Everything in Free (emergency features never paywalled)",
            "Extended incident & journey history",
            "Advanced personal safety insights",
            "Priority support",
        ],
    ),
    PlanInfo(
        code="organization",
        name="Organization / Campus",
        price_inr_monthly=4999,
        amount_paise=499900,
        features=[
            "Everything in Premium",
            "Multi-tenant organization dashboard",
            "Member management & cohort-safe aggregate analytics",
            "Onboarding support",
        ],
    ),
]

_PLAN_PRICES = {p.code: p.amount_paise for p in PLAN_CATALOG}


class BillingService:
    @staticmethod
    async def get_or_default_subscription(
        db: AsyncSession, user_id: uuid.UUID
    ) -> SubscriptionResponse:
        res = await db.execute(select(Subscription).where(Subscription.user_id == user_id))
        sub = res.scalar_one_or_none()
        plan_code = sub.plan_code if sub else "free"
        status_val = sub.status if sub else "active"
        return SubscriptionResponse(
            plan_code=plan_code,
            status=status_val,
            current_period_start=sub.current_period_start if sub else None,
            current_period_end=sub.current_period_end if sub else None,
            cancel_at_period_end=sub.cancel_at_period_end if sub else False,
            entitlements=EntitlementService.effective_map(plan_code, status_val),
            never_gated_features=sorted(NEVER_GATED_FEATURES),
        )

    @staticmethod
    async def create_checkout(user_id: uuid.UUID, plan_code: str) -> CheckoutResponse:
        amount_paise = _PLAN_PRICES[plan_code]
        order = await mock_razorpay_provider.create_order(
            user_id=str(user_id), plan_code=plan_code, amount_paise=amount_paise
        )
        return CheckoutResponse(
            order_id=order.order_id,
            provider=order.provider,
            plan_code=order.plan_code,
            amount_paise=order.amount_paise,
            currency=order.currency,
            is_mock=order.is_mock,
        )

    @staticmethod
    async def process_payment_webhook(
        db: AsyncSession, payload: PaymentWebhookPayload
    ) -> dict[str, str]:
        # Idempotency check: duplicate provider_event_id is a safe no-op
        dup = await db.execute(
            select(PaymentEvent).where(
                PaymentEvent.provider_event_id == payload.provider_event_id
            )
        )
        if dup.scalar_one_or_none():
            return {"status": "ignored_duplicate", "provider_event_id": payload.provider_event_id}

        now = datetime.now(timezone.utc)
        sub_res = await db.execute(
            select(Subscription).where(Subscription.user_id == payload.user_id)
        )
        sub = sub_res.scalar_one_or_none()

        if payload.status == "succeeded":
            if not sub:
                sub = Subscription(
                    user_id=payload.user_id,
                    plan_code=payload.plan_code,
                    status="active",
                    current_period_start=now,
                    current_period_end=now + timedelta(days=30),
                    cancel_at_period_end=False,
                )
                db.add(sub)
                await db.flush()
            else:
                sub.plan_code = payload.plan_code
                sub.status = "active"
                sub.current_period_start = now
                sub.current_period_end = now + timedelta(days=30)
                sub.cancel_at_period_end = False
        elif payload.status == "failed" and sub:
            sub.status = "past_due"

        event = PaymentEvent(
            user_id=payload.user_id,
            subscription_id=sub.id if sub else None,
            provider=mock_razorpay_provider.provider_name,
            provider_event_id=payload.provider_event_id,
            plan_code=payload.plan_code,
            amount_paise=payload.amount_paise,
            currency=payload.currency,
            status=payload.status,
            is_mock=True,
            created_at=now,
        )
        db.add(event)
        await db.commit()
        return {"status": "processed", "provider_event_id": payload.provider_event_id}

    @staticmethod
    async def cancel_subscription(
        db: AsyncSession, user_id: uuid.UUID
    ) -> SubscriptionResponse:
        res = await db.execute(select(Subscription).where(Subscription.user_id == user_id))
        sub = res.scalar_one_or_none()
        if sub:
            sub.cancel_at_period_end = True
            await db.commit()
        return await BillingService.get_or_default_subscription(db, user_id)

    @staticmethod
    async def list_history(db: AsyncSession, user_id: uuid.UUID) -> list[PaymentEvent]:
        res = await db.execute(
            select(PaymentEvent)
            .where(PaymentEvent.user_id == user_id)
            .order_by(PaymentEvent.created_at.desc())
            .limit(50)
        )
        return list(res.scalars().all())
