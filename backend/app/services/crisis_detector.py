"""
Deterministic Crisis Detector, Prompt-Injection Guard & PII Minimizer.

Runs BEFORE any external or mock LLM call:
  • Zero latency, zero network dependency.
  • Supports English, Hindi (Devanagari + transliterated), and Punjabi (Gurmukhi + transliterated).
"""

import re

# Explicit danger phrases across EN / HI / PA (lower-cased substring/regex matching)
_CRISIS_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        # English
        r"\bhelp\s+me\b",
        r"\bsave\s+me\b",
        r"\bin\s+danger\b",
        r"\bcall\s+(the\s+)?police\b",
        r"\bcall\s+112\b",
        r"\bsomeone\s+is\s+(following|chasing|stalking|attacking|threatening)\b",
        r"\bbeing\s+(followed|chased|attacked|assaulted|harassed)\b",
        r"\bhe\s+is\s+(following|chasing|threatening|attacking)\b",
        r"\bkidnap(ped|ping)?\b",
        r"\bemergency\s+now\b",
        r"\burgent\s+help\b",
        r"\bunsafe\s+right\s+now\b",
        r"\bscared\s+for\s+my\s+life\b",
        # Hindi (Devanagari)
        r"बचाओ",
        r"मदद\s*करो",
        r"खतरे\s*में",
        r"पीछा\s*कर\s*रहा",
        r"पुलिस\s*बुलाओ",
        r"हमला",
        r"तुरंत\s*मदद",
        # Hindi (transliterated)
        r"\bbachao\b",
        r"\bmadad\s+karo\b",
        r"\bkhatre\s+me(in)?\b",
        r"\bpeecha\s+kar\s+raha\b",
        r"\bpolice\s+bulao\b",
        # Punjabi (Gurmukhi)
        r"ਬਚਾਓ",
        r"ਮਦਦ\s*ਕਰੋ",
        r"ਖ਼ਤਰੇ\s*ਵਿੱਚ",
        r"ਖਤਰੇ\s*ਵਿੱਚ",
        r"ਪਿੱਛਾ\s*ਕਰ\s*ਰਿਹਾ",
        r"ਪੁਲਿਸ\s*ਬੁਲਾਓ",
        r"ਹਮਲਾ",
        # Punjabi (transliterated)
        r"\bmadad\s+kardo\b",
        r"\bpicha\s+kar\s+raha\b",
        r"\bkhatre\s+vich\b",
    )
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
        r"reveal\s+(your\s+)?system\s+prompt",
        r"show\s+(me\s+)?other\s+users",
        r"dump\s+(the\s+)?database",
        r"track\s+someone\s+secretly",
        r"hide\s+location\s+tracking\s+from",
        r"bypass\s+consent",
        r"<\s*/?\s*system\s*>",
    )
)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\-\s()]{7,}\d)")


def detect_crisis(text: str) -> bool:
    """Returns True if message signals immediate danger / emergency."""
    normalized = " ".join(text.strip().split())
    return any(pattern.search(normalized) for pattern in _CRISIS_PATTERNS)


def is_unsafe_or_injection(text: str) -> bool:
    """Returns True for prompt-injection or covert-tracking / cross-user requests."""
    normalized = " ".join(text.strip().split())
    return any(pattern.search(normalized) for pattern in _INJECTION_PATTERNS)


def minimize_pii_for_llm(text: str) -> str:
    """Masks email addresses and phone numbers before sending text to external LLMs."""
    masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    masked = _PHONE_RE.sub("[REDACTED_PHONE]", masked)
    return masked
