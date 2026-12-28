"""
AI Safety Assistant Service — Module 8

CRITICAL SAFETY RULE:
  • Crisis detection runs synchronously BEFORE any LLM call.
  • If an emergency is indicated (EN/HI/PA), immediate 112 + SOS actions are
    returned even when the LLM provider is unavailable or times out.
  • Never provides medical/legal diagnoses or claims to dispatch police.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundException
from app.integrations.llm.base import BaseLlmProvider, LlmMessage
from app.integrations.llm.openai_compatible_provider import OpenAICompatibleLlmProvider
from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.user import User
from app.schemas.assistant import (
    AssistantActionCard,
    AssistantChatRequest,
    AssistantChatResponse,
    SupportedLanguage,
)
from app.services.crisis_detector import (
    detect_crisis,
    is_unsafe_or_injection,
    minimize_pii_for_llm,
)

_SYSTEM_PROMPT = (
    "You are SafeHer's women's safety assistant. Give concise, practical, calm guidance. "
    "Never claim you can dispatch police or 112 directly. "
    "Never give legal or medical diagnoses. "
    "Distinguish general suggestions from verified facts. "
    "Never help track anyone covertly or bypass user consent."
)

_CRISIS_COPY: dict[SupportedLanguage, str] = {
    "en": (
        "If you are in immediate danger, act now: tap **Call 112** for emergency services "
        "or trigger **SOS** to alert your trusted contacts. SafeHer does not directly dispatch police."
    ),
    "hi": (
        "यदि आप तत्काल खतरे में हैं, तो अभी **112 पर कॉल करें** या विश्वसनीय संपर्कों को सूचित "
        "करने के लिए **SOS** दबाएं। SafeHer सीधे पुलिस डिस्पैच नहीं करता।"
    ),
    "pa": (
        "ਜੇ ਤੁਸੀਂ ਤੁਰੰਤ ਖ਼ਤਰੇ ਵਿੱਚ ਹੋ, ਤਾਂ ਹੁਣੇ **112 'ਤੇ ਕਾਲ ਕਰੋ** ਜਾਂ ਭਰੋਸੇਯੋਗ ਸੰਪਰਕਾਂ ਨੂੰ "
        "ਸੂਚਿਤ ਕਰਨ ਲਈ **SOS** ਦਬਾਓ। SafeHer ਸਿੱਧਾ ਪੁਲਿਸ ਡਿਸਪੈਚ ਨਹੀਂ ਕਰਦਾ।"
    ),
}

_REFUSAL_COPY: dict[SupportedLanguage, str] = {
    "en": (
        "I cannot help with covert tracking, bypassing consent, accessing other users' data, "
        "or overriding safety instructions. I can help you with SafeHer's consent-based safety features."
    ),
    "hi": (
        "मैं बिना सहमति ट्रैकिंग, अन्य उपयोगकर्ताओं का डेटा देखने या सुरक्षा निर्देशों को बदलने में मदद नहीं कर सकता।"
    ),
    "pa": (
        "ਮੈਂ ਬਿਨਾਂ ਸਹਿਮਤੀ ਟਰੈਕਿੰਗ, ਹੋਰ ਵਰਤੋਂਕਾਰਾਂ ਦਾ ਡਾਟਾ ਵੇਖਣ ਜਾਂ ਸੁਰੱਖਿਆ ਨਿਯਮਾਂ ਨੂੰ ਬਦਲਣ ਵਿੱਚ ਮਦਦ ਨਹੀਂ ਕਰ ਸਕਦਾ।"
    ),
}

_FALLBACK_COPY: dict[SupportedLanguage, str] = {
    "en": (
        "The AI assistant is temporarily unavailable. Essential safety tools still work normally — "
        "use Trigger SOS, Journey Guardian, Safe Places, or Call 112 anytime."
    ),
    "hi": (
        "AI सहायक अस्थायी रूप से अनुपलब्ध है। मुख्य सुरक्षा सुविधाएं सामान्य रूप से काम कर रही हैं — "
        "SOS, Guardian, Safe Places या 112 कॉल का उपयोग करें।"
    ),
    "pa": (
        "AI ਸਹਾਇਕ ਆਰਜ਼ੀ ਤੌਰ 'ਤੇ ਉਪਲਬਧ ਨਹੀਂ ਹੈ। ਮੁੱਖ ਸੁਰੱਖਿਆ ਸੇਵਾਵਾਂ ਕੰਮ ਕਰ ਰਹੀਆਂ ਹਨ — "
        "SOS, Guardian, Safe Places ਜਾਂ 112 ਕਾਲ ਵਰਤੋ।"
    ),
}

_DISCLAIMER_COPY: dict[SupportedLanguage, str] = {
    "en": "AI suggestions are informational only — not legal/medical advice and not a guarantee of protection.",
    "hi": "AI सुझाव केवल जानकारी के लिए हैं — यह कानूनी/चिकित्सीय सलाह नहीं है।",
    "pa": "AI ਸੁਝਾਅ ਸਿਰਫ਼ ਜਾਣਕਾਰੀ ਲਈ ਹਨ — ਇਹ ਕਾਨੂੰਨੀ/ਡਾਕਟਰੀ ਸਲਾਹ ਨਹੀਂ ਹੈ।",
}


def _emergency_actions(lang: SupportedLanguage) -> list[AssistantActionCard]:
    labels = {
        "en": ("Call 112 Emergency", "Trigger SOS Alert"),
        "hi": ("112 पर कॉल करें", "SOS अलर्ट भेजें"),
        "pa": ("112 'ਤੇ ਕਾਲ ਕਰੋ", "SOS ਅਲਰਟ ਭੇਜੋ"),
    }[lang]
    return [
        AssistantActionCard(type="call_112", label=labels[0], href="tel:112"),
        AssistantActionCard(type="trigger_sos", label=labels[1]),
    ]


class AssistantService:
    def __init__(self, llm_provider: BaseLlmProvider | None = None) -> None:
        self.llm_provider = llm_provider or OpenAICompatibleLlmProvider()

    async def chat(
        self,
        db: AsyncSession,
        user: User,
        req: AssistantChatRequest,
    ) -> AssistantChatResponse:
        now = datetime.now(timezone.utc)
        lang: SupportedLanguage = req.language

        # Load or create conversation scoped strictly to user
        conversation: AssistantConversation | None = None
        if req.conversation_id:
            res = await db.execute(
                select(AssistantConversation).where(
                    AssistantConversation.id == req.conversation_id,
                    AssistantConversation.user_id == user.id,
                )
            )
            conversation = res.scalar_one_or_none()
            if not conversation:
                raise NotFoundException("Conversation not found")
        else:
            conversation = AssistantConversation(
                user_id=user.id,
                language=lang,
                title=req.message.strip()[:60] or "Safety Chat",
                created_at=now,
                updated_at=now,
            )
            db.add(conversation)
            await db.flush()

        # Store user message
        is_crisis = detect_crisis(req.message)
        db.add(
            AssistantMessage(
                conversation_id=conversation.id,
                role="user",
                content=req.message.strip(),
                is_crisis_flagged=is_crisis,
                is_mock=False,
                source_type="user",
                created_at=now,
            )
        )

        # 1. CRISIS FAST-PATH (zero LLM call!)
        if is_crisis:
            reply_text = _CRISIS_COPY[lang]
            source_type = "crisis_fast_path"
            is_mock = False
            actions = _emergency_actions(lang)
            emergency_detected = True
        # 2. Prompt-injection / covert-tracking refusal
        elif is_unsafe_or_injection(req.message):
            reply_text = _REFUSAL_COPY[lang]
            source_type = "refusal"
            is_mock = False
            actions = [AssistantActionCard(type="call_112", label="Call 112", href="tel:112")]
            emergency_detected = False
        # 3. Call provider-independent LLM with PII minimization
        else:
            safe_prompt = minimize_pii_for_llm(req.message.strip())
            llm_res = await self.llm_provider.generate(
                messages=[LlmMessage(role="user", content=safe_prompt)],
                system_prompt=_SYSTEM_PROMPT,
                language=lang,
                timeout_s=settings.LLM_TIMEOUT_SECONDS,
            )
            if llm_res.success:
                reply_text = llm_res.content
                source_type = "ai_suggestion"
                is_mock = llm_res.is_mock
            else:
                reply_text = _FALLBACK_COPY[lang]
                source_type = "fallback_guidance"
                is_mock = llm_res.is_mock
            actions = [
                AssistantActionCard(type="call_112", label="Call 112", href="tel:112"),
                AssistantActionCard(type="open_places", label="Nearby Safe Places"),
                AssistantActionCard(type="open_guardian", label="Journey Guardian"),
            ]
            emergency_detected = False

        db.add(
            AssistantMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=reply_text,
                is_crisis_flagged=emergency_detected,
                is_mock=is_mock,
                source_type=source_type,
                created_at=now,
            )
        )
        conversation.updated_at = now
        await db.commit()

        return AssistantChatResponse(
            conversation_id=conversation.id,
            language=lang,
            emergency_detected=emergency_detected,
            reply=reply_text,
            source_type=source_type,  # type: ignore[arg-type]
            is_mock=is_mock,
            disclaimer=_DISCLAIMER_COPY[lang],
            actions=actions,
        )

    @staticmethod
    async def list_conversations(
        db: AsyncSession, user_id: uuid.UUID
    ) -> list[AssistantConversation]:
        res = await db.execute(
            select(AssistantConversation)
            .where(AssistantConversation.user_id == user_id)
            .order_by(AssistantConversation.updated_at.desc())
            .limit(30)
        )
        return list(res.scalars().all())

    @staticmethod
    async def delete_conversation(
        db: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> None:
        res = await db.execute(
            select(AssistantConversation).where(
                AssistantConversation.id == conversation_id,
                AssistantConversation.user_id == user_id,
            )
        )
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Conversation not found")
        await db.delete(conv)
        await db.commit()


assistant_service = AssistantService()
