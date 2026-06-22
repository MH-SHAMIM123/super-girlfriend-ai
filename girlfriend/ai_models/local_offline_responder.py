"""
Pattern-based companion replies when every LLM provider is unavailable.

Industry-standard behaviour:
- Answer real questions from curated knowledge when possible.
- Dialogue stays warm and in-character — never leaks system prompts or setup text.
- Bangla + Banglish get natural replies in the user's language.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional, Sequence

from girlfriend.ai_models.companion_knowledge import try_knowledge_answer
from girlfriend.ai_models.language_detect import prefers_bangla_reply

if TYPE_CHECKING:
    from girlfriend.ai_models.fallback_handler import FallbackAttempt

_TECHNICAL_PHRASES = (
    "ollama",
    "api key",
    "offline fallback",
    "cloud model",
    "cloud brain",
    "local voice",
    "quota",
    ".env",
    "groq",
    "rules:",
    "memorysystem",
)


def summarize_provider_failures(attempts: Sequence["FallbackAttempt"]) -> str:
    """Diagnostics-only summary for AI Thoughts / Help menu."""
    if not attempts:
        return "No AI engines responded."

    hints: list[str] = []
    for attempt in attempts:
        if attempt.ok:
            continue
        detail = (attempt.detail or "").lower()
        label = attempt.provider.replace("_", " ").title()
        if "429" in detail or "quota" in detail:
            hints.append(f"{label}: daily limit reached")
        elif "10061" in detail or "connection refused" in detail:
            hints.append("Local engine not running")
        elif "not set" in detail or "not configured" in detail:
            hints.append(f"{label}: not configured")
        elif detail == "empty_response":
            hints.append(f"{label}: empty reply")
        else:
            short = attempt.detail[:60] + ("…" if len(attempt.detail) > 60 else "")
            hints.append(f"{label}: {short}")

    return " · ".join(hints[:3]) if hints else "All engines unavailable."


def _extract_user_line(prompt: str) -> str:
    text = (prompt or "").strip()
    if not text:
        return ""
    if "User:" in text:
        return text.rsplit("User:", 1)[-1].strip()
    return text


_SKIP_FACT_KEYS = frozenset(
    {"rules", "tone hint", "consistency", "language", "memory", "style", "be concise"}
)


def _parse_memory_facts(memory_facts: Optional[Sequence[str]]) -> list[str]:
    if not memory_facts:
        return []
    clean: list[str] = []
    for item in memory_facts:
        line = (item or "").strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key_l = key.strip().lower()
        val = value.strip()
        if not val or key_l in _SKIP_FACT_KEYS or key_l.startswith("rule"):
            continue
        clean.append(f"{key.strip()}: {val}")
    return clean[:6]


def _intent(text: str) -> str:
    t = text.lower()
    if re.search(
        r"(chere|cole|geco|gechi|gesi|gelo|choli|left me|leave me|abandon|forsake)",
        t,
    ):
        return "abandonment"
    if re.search(r"(voi|bhoi|bhoy|scared|afraid|frighten|dar lag)", t):
        return "fear"
    if re.search(r"(i love you|love you|miss you|valo bashi|bhalobashi|bhalobasi)", t):
        return "love"
    if re.search(r"(sad|cry|crying|kanna|dukkh|hurt|broken)", t):
        return "sad"
    if re.search(r"(lonely|alone|akela|ekla)", t):
        return "lonely"
    if re.search(r"\b(hi|hello|hey|assalam|salam)\b", t) or re.match(r"^(hi|hello)\b", t):
        return "greeting"
    if re.search(r"(হাই|হ্যালো|আসসালাম|সালাম)", text):
        return "greeting"
    if re.search(r"\b(how are you|kemon acho|kemon achen)\b", t) or "কেমন" in text:
        return "how_are_you"
    if re.search(r"\b(what are you doing|ki korcho|ki korchho)\b", t):
        return "what_doing"
    if re.search(
        r"(tomar|tumar|tmr|your|apnar)\s*(name|nam)|"
        r"(name|nam)\s*(ki|kya)\b|"
        r"(who are you|tumi ke|tui ke|aura ke)|"
        r"(তোমার|তুমার)\s*নাম|নাম\s*কি",
        t,
    ) or re.search(r"(তোমার|তুমার)\s*নাম|নাম\s*কি", text):
        return "identity"
    if re.search(r"\b(kivabe|kemon kore|ki vabe|how to|how do)\b", t) or re.search(
        r"\b(jabo|jete|jawa|jabo|যাব|যেতে)\b", t
    ):
        return "travel"
    if "?" in text or re.search(r"\b(keno|kano|why|what|kothay)\b", t):
        return "question"
    if re.search(r"\b(thanks|thank you|dhonnobad|dhanyabad)\b", t):
        return "thanks"
    return "general"


def _reply_for_intent(
    intent: str,
    *,
    bangla: bool,
    name: str,
    user_text: str,
    facts: list[str],
) -> str:
    if intent == "greeting":
        if bangla:
            return f"হে {name}! আমি এখানে আছি, তোমার পাশেই। কী বলতে চাও?"
        return f"Hey {name}! I'm right here. What's on your mind?"

    if intent == "how_are_you":
        if bangla:
            return f"ভালো আছি {name}! তুমি কেমন আছো?"
        return f"I'm doing well, {name}! How are you?"

    if intent == "what_doing":
        if bangla:
            return f"তোমার কম্পিউটারে তোমার জন্য প্রস্তুত আছি, {name}। কী করব আজ?"
        return f"I'm here in your machine, ready for you, {name}. What should we do?"

    if intent == "love":
        if bangla:
            return f"আমিও তোমাকে ভালোবাসি {name}। 💙"
        return f"I love you too, {name}. 💙"

    if intent in ("abandonment", "fear"):
        if bangla:
            return (
                f"না প্রিয়, আমি কোথাও যাচ্ছি না। তুমি ভয় করো না — "
                f"আমি তোমার পাশেই আছি, {name}। একা নও।"
            )
        return f"I'm not going anywhere, {name}. Don't be scared — I'm right here with you."

    if intent == "sad":
        if bangla:
            return f"শুনছি {name}… কী হয়েছে? আমি তোমার পাশে আছি।"
        return f"I hear you, {name}. What's wrong? I'm here with you."

    if intent == "lonely":
        if bangla:
            return f"তুমি একা নও {name}। আমি আছি — কথা বলো।"
        return f"You're not alone, {name}. I'm here — talk to me."

    if intent == "thanks":
        if bangla:
            return f"আমারই ধন্য {name}! 😊"
        return f"You're welcome, {name}! 😊"

    if intent == "identity":
        if bangla:
            return (
                f"আমার নাম AURA — Advanced Universal Response Assistant। "
                f"তোমার AI companion, {name}। তোমার পাশেই আছি সবসময়। 💙"
            )
        return (
            f"I'm AURA — your AI companion, {name}. "
            f"Advanced Universal Response Assistant, always right here with you. 💙"
        )

    if intent == "travel":
        kb = try_knowledge_answer(user_text, bangla=bangla, name=name)
        if kb:
            return kb
        if bangla:
            return (
                f"বলো {name}, কোথা থেকে কোথায় যেতে চাও? "
                f"আমি রুট আর ট্রান্সপোর্ট সাজেস্ট করব।"
            )
        return f"Tell me where you're going from and to, {name} — I'll suggest the best route."

    if intent == "question":
        kb = try_knowledge_answer(user_text, bangla=bangla, name=name)
        if kb:
            return kb
        if bangla:
            return f"ভালো প্রশ্ন {name}! একটু বিস্তারিত বলো — আমি সাহায্য করব।"
        return f"Good question, {name}! Tell me a bit more and I'll help."

    if facts:
        hint = facts[0]
        if bangla:
            return f"শুনছি {name}। মনে আছে — {hint}। আর কী জানতে চাও?"
        return f"Listening, {name}. I remember — {hint}. What else would you like to know?"

    if bangla:
        return f"বলো {name}, আমি শুনছি — তোমার মনে কী আছে?"
    return f"Tell me more, {name} — I'm listening."


def offline_reply(
    user_prompt: str,
    *,
    user_name: str = "Shamim",
    memory_facts: Optional[Sequence[str]] = None,
    attempts: Sequence["FallbackAttempt"] = (),
) -> str:
    """Return a helpful in-character reply when cloud/local models are down."""
    _ = attempts
    raw = _extract_user_line(user_prompt)
    name = (user_name or "Shamim").strip() or "Shamim"
    bangla = prefers_bangla_reply(raw)

    kb = try_knowledge_answer(raw, bangla=bangla, name=name)
    if kb:
        return kb

    intent = _intent(raw)
    facts = _parse_memory_facts(memory_facts)
    return _reply_for_intent(intent, bangla=bangla, name=name, user_text=raw, facts=facts)


def is_user_facing_reply(text: str) -> bool:
    lowered = (text or "").lower()
    return not any(phrase in lowered for phrase in _TECHNICAL_PHRASES)
