import hashlib
import hmac
import uuid

from app.core.config import settings
from app.core.logging import logger
from app.integrations.payments.base import BasePaymentProvider, CheckoutOrder


class MockRazorpayProvider(BasePaymentProvider):
    """
    [MOCK] Razorpay adapter for local dev & tests (Rule 5).
    Uses HMAC-SHA256 verification against settings.WEBHOOK_SECRET.
    """

    provider_name = "mock_razorpay"

    async def create_order(self, user_id: str, plan_code: str, amount_paise: int) -> CheckoutOrder:
        order_id = f"mock_order_{uuid.uuid4().hex[:16]}"
        logger.info(
            f"[MOCK RAZORPAY] Created order {order_id} for user={user_id} plan={plan_code} amount={amount_paise}"
        )
        return CheckoutOrder(
            order_id=order_id,
            provider=self.provider_name,
            amount_paise=amount_paise,
            currency="INR",
            plan_code=plan_code,
            is_mock=True,
        )

    def verify_webhook_signature(self, raw_body: bytes, signature_header: str | None) -> bool:
        if not signature_header:
            return False
        expected = hmac.new(
            settings.WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature_header)


mock_razorpay_provider = MockRazorpayProvider()
