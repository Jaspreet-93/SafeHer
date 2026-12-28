import httpx

from app.core.config import settings
from app.core.logging import logger
from app.integrations.llm.base import BaseLlmProvider, LlmMessage, LlmResponse
from app.integrations.llm.mock_provider import mock_llm_provider


class OpenAICompatibleLlmProvider(BaseLlmProvider):
    """
    Provider-independent adapter for OpenAI-compatible chat completion APIs.
    Falls back to MockLlmProvider ONLY when API credentials are not configured.
    When credentials ARE configured, network/API errors fail loudly and honestly.
    """

    def __init__(self) -> None:
        self.api_key = settings.LLM_API_KEY
        self.base_url = (settings.LLM_API_BASE_URL or "").rstrip("/")
        self.model = settings.LLM_MODEL
        self.provider_name = "OPENAI_COMPATIBLE_LLM"

    async def generate(
        self,
        messages: list[LlmMessage],
        system_prompt: str,
        language: str = "en",
        timeout_s: float = 8.0,
    ) -> LlmResponse:
        if not self.api_key or not self.base_url:
            return await mock_llm_provider.generate(
                messages=messages,
                system_prompt=system_prompt,
                language=language,
                timeout_s=timeout_s,
            )

        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system_prompt}]
            + [m.model_dump() for m in messages],
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        endpoint = f"{self.base_url}/chat/completions"

        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                res = await client.post(endpoint, json=payload, headers=headers)
                if res.status_code != 200:
                    logger.error(f"[LLM HTTP ERROR] status={res.status_code}")
                    return LlmResponse(
                        success=False,
                        provider=self.provider_name,
                        error_message=f"LLM provider returned HTTP {res.status_code}",
                    )
                data = res.json()
                text = data["choices"][0]["message"]["content"]
                return LlmResponse(
                    success=True,
                    provider=self.provider_name,
                    content=text,
                    is_mock=False,
                    metadata={"model": self.model, "language": language},
                )
        except httpx.TimeoutException:
            return LlmResponse(
                success=False,
                provider=self.provider_name,
                error_message="LLM request timed out",
            )
        except Exception as exc:
            logger.error(f"[LLM ERROR] {type(exc).__name__}: {exc}")
            return LlmResponse(
                success=False,
                provider=self.provider_name,
                error_message="LLM provider unavailable",
            )
