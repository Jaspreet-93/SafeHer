from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field


class LlmMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LlmResponse(BaseModel):
    success: bool
    provider: str
    content: str = ""
    is_mock: bool = False
    error_message: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class BaseLlmProvider(ABC):
    """
    Provider-independent LLM interface.
    SOS and emergency calling MUST NEVER depend on implementations of this interface.
    """

    @abstractmethod
    async def generate(
        self,
        messages: list[LlmMessage],
        system_prompt: str,
        language: str = "en",
        timeout_s: float = 8.0,
    ) -> LlmResponse:
        raise NotImplementedError
