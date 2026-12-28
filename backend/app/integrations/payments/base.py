from abc import ABC, abstractmethod

from pydantic import BaseModel


class CheckoutOrder(BaseModel):
    order_id: str
    provider: str
    amount_paise: int
    currency: str
    plan_code: str
    is_mock: bool


class BasePaymentProvider(ABC):
    @abstractmethod
    async def create_order(self, user_id: str, plan_code: str, amount_paise: int) -> CheckoutOrder:
        raise NotImplementedError

    @abstractmethod
    def verify_webhook_signature(self, raw_body: bytes, signature_header: str | None) -> bool:
        raise NotImplementedError
