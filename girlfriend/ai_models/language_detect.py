"""Lightweight Bengali / Banglish detection for reply language selection."""

from __future__ import annotations

import re

_BENGALI_SCRIPT = re.compile(r"[\u0980-\u09FF]")

# Common romanized Bengali tokens (Banglish)
_BANGLISH_TOKEN = re.compile(
    r"\b("
    r"ami|amr|amar|amake|amk|amake|tumi|tomar|tomake|tmk|"
    r"kemon|kothay|keno|ki|kisu|kichu|kivabe|kemon kore|"
    r"valo|bhalo|bhal|vallo|"
    r"voi|bhoi|bhoy|dar|"
    r"chere|chere|cole|choli|geco|gechi|gesi|gelo|"
    r"bhab|bhabci|vab|vabci|mone|"
    r"bol|bolo|bolci|koro|korcho|korchi|"
    r"ache|achi|aso|asho|jao|jabo|"
    r"onek|khub|tahole|ektu|shudhu|sudhu|"
    r"ami toh|tumi toh|ar|o\b"
    r")\b",
    re.IGNORECASE,
)


def has_bengali_script(text: str) -> bool:
    return bool(_BENGALI_SCRIPT.search(text or ""))


def banglish_score(text: str) -> int:
    """Higher score ⇒ more likely Banglish."""
    if not text:
        return 0
    return len(_BANGLISH_TOKEN.findall(text))


def prefers_bangla_reply(text: str) -> bool:
    """True when the user likely expects a Bangla reply (script or Banglish)."""
    if has_bengali_script(text):
        return True
    t = (text or "").lower()
    if re.search(r"\b(kivabe|kemon kore|jabo|jete|kothay|keno|ami|tumi|kemon)\b", t):
        return True
    return banglish_score(text) >= 1
