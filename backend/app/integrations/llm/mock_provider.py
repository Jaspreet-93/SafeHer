import asyncio

from app.core.logging import logger
from app.integrations.llm.base import BaseLlmProvider, LlmMessage, LlmResponse

_RESPONSES: dict[str, dict[str, str]] = {
    "en": {
        "sos": (
            "[MOCK] To alert trusted contacts, tap the red Trigger SOS button on Home. "
            "You have a 5-second cancel window before alerts go out. "
            "For immediate emergency response, tap Call 112 directly (SafeHer does not dispatch police)."
        ),
        "journey": (
            "[MOCK] Open the Guardian tab to start a monitored journey with check-in intervals and a grace window. "
            "If you miss a check-in, SafeHer asks 'Are you OK?' first before notifying selected contacts."
        ),
        "report": (
            "[MOCK] Draft outline for your incident report: (1) Date & approximate time, "
            "(2) Location or landmark, (3) Category (e.g., lighting, harassment, transport), "
            "(4) Factual sequence of events without sharing private PII publicly. "
            "Use the Community tab for moderated public issues."
        ),
        "default": (
            "[MOCK] General safety suggestion: share your trip via Journey Guardian, keep trusted contacts verified, "
            "stay near well-lit public places, and review nearby verified police stations/hospitals under Safe Places. "
            "For immediate danger, always call 112 or trigger SOS."
        ),
    },
    "hi": {
        "sos": (
            "[MOCK] विश्वसनीय संपर्कों को सूचित करने के लिए होम स्क्रीन पर लाल Trigger SOS बटन दबाएं। "
            "तत्काल आपातकालीन सहायता के लिए सीधे 112 पर कॉल करें (SafeHer सीधे पुलिस डिस्पैच नहीं करता)।"
        ),
        "journey": (
            "[MOCK] Guardian टैब खोलें और चेक-इन अंतराल के साथ मॉनिटर की गई यात्रा शुरू करें। "
            "चेक-इन छूटने पर SafeHer पहले आपसे पूछता है 'Are you OK?', फिर ही संपर्कों को सूचित करता है।"
        ),
        "report": (
            "[MOCK] रिपोर्ट का प्रारूप: (1) तारीख और अनुमानित समय, (2) स्थान/लैंडमार्क, "
            "(3) श्रेणी, (4) तथ्यात्मक विवरण (सार्वजनिक रूप से निजी जानकारी साझा न करें)।"
        ),
        "default": (
            "[MOCK] सामान्य सुरक्षा सुझाव: यात्रा से पहले Guardian शुरू करें, भरोसेमंद संपर्क सत्यापित रखें, "
            "रोशनी वाले सार्वजनिक स्थानों के पास रहें और Safe Places में नज़दीकी पुलिस स्टेशन/अस्पताल देखें। "
            "तत्काल खतरे में सीधे 112 कॉल करें।"
        ),
    },
    "pa": {
        "sos": (
            "[MOCK] ਭਰੋਸੇਯੋਗ ਸੰਪਰਕਾਂ ਨੂੰ ਅਲਰਟ ਭੇਜਣ ਲਈ ਹੋਮ ਸਕ੍ਰੀਨ 'ਤੇ ਲਾਲ Trigger SOS ਬਟਨ ਦਬਾਓ। "
            "ਤੁਰੰਤ ਮਦਦ ਲਈ ਸਿੱਧਾ 112 'ਤੇ ਕਾਲ ਕਰੋ (SafeHer ਸਿੱਧਾ ਪੁਲਿਸ ਡਿਸਪੈਚ ਨਹੀਂ ਕਰਦਾ)।"
        ),
        "journey": (
            "[MOCK] Guardian ਟੈਬ ਖੋਲ੍ਹੋ ਅਤੇ ਚੈੱਕ-ਇਨ ਸਮੇਂ ਨਾਲ ਯਾਤਰਾ ਸ਼ੁਰੂ ਕਰੋ। "
            "ਚੈੱਕ-ਇਨ ਮਿਸ ਹੋਣ 'ਤੇ SafeHer ਪਹਿਲਾਂ ਤੁਹਾਨੂੰ ਪੁੱਛਦਾ ਹੈ, ਫਿਰ ਹੀ ਸੰਪਰਕਾਂ ਨੂੰ ਸੂਚਿਤ ਕਰਦਾ ਹੈ।"
        ),
        "report": (
            "[MOCK] ਰਿਪੋਰਟ ਲਈ ਰੂਪ-ਰੇਖਾ: (1) ਮਿਤੀ ਅਤੇ ਸਮਾਂ, (2) ਥਾਂ/ਲੈਂਡਮਾਰਕ, "
            "(3) ਸ਼੍ਰੇਣੀ, (4) ਤੱਥ-ਆਧਾਰਿਤ ਵੇਰਵਾ (ਨਿੱਜੀ ਜਾਣਕਾਰੀ ਜਨਤਕ ਨਾ ਕਰੋ)।"
        ),
        "default": (
            "[MOCK] ਆਮ ਸੁਰੱਖਿਆ ਸੁਝਾਅ: ਯਾਤਰਾ ਦੌਰਾਨ Guardian ਵਰਤੋ, ਸੰਪਰਕ ਵੈਰੀਫਾਈ ਰੱਖੋ, "
            "ਰੋਸ਼ਨੀ ਵਾਲੀਆਂ ਥਾਵਾਂ ਨੇੜੇ ਰਹੋ ਅਤੇ Safe Places ਵਿੱਚ ਨੇੜਲੇ ਹਸਪਤਾਲ/ਥਾਣੇ ਵੇਖੋ। "
            "ਤੁਰੰਤ ਖ਼ਤਰੇ ਵਿੱਚ 112 'ਤੇ ਕਾਲ ਕਰੋ।"
        ),
    },
}


class MockLlmProvider(BaseLlmProvider):
    """
    Deterministic [MOCK] LLM adapter for development and testing (Rule 5).
    Provides controllable failure/timeout fault injection.
    """

    def __init__(self) -> None:
        self.provider_name = "MOCK_LLM_PROVIDER"
        self.simulate_failure: bool = False
        self.simulate_timeout: bool = False
        self.call_count: int = 0

    def reset(self) -> None:
        self.simulate_failure = False
        self.simulate_timeout = False
        self.call_count = 0

    async def generate(
        self,
        messages: list[LlmMessage],
        system_prompt: str,  # noqa: ARG002
        language: str = "en",
        timeout_s: float = 8.0,  # noqa: ARG002
    ) -> LlmResponse:
        self.call_count += 1
        if self.simulate_timeout:
            logger.warning("[MOCK LLM TIMEOUT] Simulating upstream LLM timeout")
            await asyncio.sleep(0)
            return LlmResponse(
                success=False,
                provider=self.provider_name,
                is_mock=True,
                error_message="Simulated LLM timeout",
            )
        if self.simulate_failure:
            logger.warning("[MOCK LLM FAILURE] Simulating upstream LLM outage")
            return LlmResponse(
                success=False,
                provider=self.provider_name,
                is_mock=True,
                error_message="Simulated LLM provider outage",
            )

        lang_bucket = _RESPONSES.get(language, _RESPONSES["en"])
        user_text = messages[-1].content.lower() if messages else ""

        if any(k in user_text for k in ("sos", "alert", "panic", "अलर्ट", "ਅਲਰਟ")):
            reply = lang_bucket["sos"]
        elif any(k in user_text for k in ("journey", "timer", "commute", "यात्रा", "ਯਾਤਰਾ")):
            reply = lang_bucket["journey"]
        elif any(k in user_text for k in ("report", "incident", "draft", "रिपोर्ट", "ਰਿਪੋਰਟ")):
            reply = lang_bucket["report"]
        else:
            reply = lang_bucket["default"]

        return LlmResponse(
            success=True,
            provider=self.provider_name,
            content=reply,
            is_mock=True,
            metadata={"language": language, "mock": "true"},
        )


mock_llm_provider = MockLlmProvider()
