"""Auto-learn facts from girlfriend/boyfriend conversations."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional

from girlfriend.core.memory_system import MemorySystem

if TYPE_CHECKING:
    from girlfriend.core.vector_memory import VectorMemory

_NICKNAME = re.compile(
    r"(?:call me|amar naam|my name is|i am)\s+([A-Za-z\u0980-\u09FF]{2,24})",
    re.IGNORECASE,
)
_FAVORITE = re.compile(
    r"(?:favorite|favourite|পছন্দ|প্রিয়)\s+(\w+)\s+(?:is|holo|হলো|হচ্ছে)\s+(.{2,40})",
    re.IGNORECASE,
)
_LOVE = re.compile(r"(i love you|tumi amake bhalobaso|ভালোবাস|love you so much)", re.IGNORECASE)
_SAD = re.compile(r"(i am sad|ami kharap|dukkh|কষ্ট|cry)", re.IGNORECASE)


def learn_from_exchange(
    memory: MemorySystem,
    user_message: str,
    ai_response: str,
    *,
    emotion: Optional[str] = None,
    vector: Optional["VectorMemory"] = None,
) -> None:
    """Extract durable facts from a turn (lightweight, no LLM)."""
    user = (user_message or "").strip()
    if not user:
        return

    def _fact(key: str, value: str, confidence: int = 80) -> None:
        memory.upsert_fact(key, value, confidence=confidence)
        if vector is not None and vector.enabled:
            vector.index_fact(key, value, confidence=confidence)

    if _LOVE.search(user):
        _fact("relationship_mood", "loving", confidence=85)

    if _SAD.search(user):
        _fact("last_emotional_state", "needs_comfort", confidence=75)

    nick = _NICKNAME.search(user)
    if nick:
        _fact("user_nickname", nick.group(1).strip(), confidence=80)

    fav = _FAVORITE.search(user)
    if fav:
        _fact(f"favorite_{fav.group(1).lower()}", fav.group(2).strip(), confidence=70)

    if emotion:
        _fact("last_emotion", emotion, confidence=60)

    # Store snippet of meaningful exchanges (girlfriend memory)
    if len(user) > 12 and _LOVE.search(user):
        _fact("recent_sweet_moment", f"Shamim said: {user[:100]}", confidence=65)
