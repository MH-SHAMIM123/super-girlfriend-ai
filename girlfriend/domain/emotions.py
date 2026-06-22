"""Avatar emotion constants and classification (UI-agnostic)."""

from __future__ import annotations

EMOTION_NEUTRAL = "neutral"
EMOTION_HAPPY = "happy"
EMOTION_BLUSHING = "blushing"
EMOTION_LISTENING = "listening"
EMOTION_THINKING = "thinking"
EMOTION_LOVING = "loving"
EMOTION_SAD = "sad"
EMOTION_PLAYFUL = "playful"

HAPPY_EMOTIONS = frozenset(
    {
        EMOTION_HAPPY,
        EMOTION_LOVING,
        EMOTION_PLAYFUL,
        EMOTION_BLUSHING,
    }
)


def classify_user_message(text: str) -> str:
    """Maps free-form user text to a recommended avatar emotion."""
    t = text.lower().strip()
    if not t:
        return EMOTION_NEUTRAL
    if any(k in t for k in ("i love you", "love you so much", "you mean everything")):
        return EMOTION_LOVING
    if any(
        k in t
        for k in (
            "valo bashi",
            "bhalobashi",
            "bhalobasi",
            "tomake bhal",
            "tumi amk chere",
            "chere cole",
        )
    ):
        return EMOTION_LOVING
    if any(k in t for k in ("beautiful", "gorgeous", "pretty", "cute", "hot")):
        return EMOTION_BLUSHING
    if any(k in t for k in ("hug", "hold me", "cuddle")):
        return EMOTION_HAPPY
    if any(
        k in t
        for k in (
            "sad",
            "cry",
            "depressed",
            "hurt me",
            "angry at you",
            "voi",
            "bhoi",
            "scared",
            "chere cole",
            "chere geco",
        )
    ):
        return EMOTION_SAD
    if any(k in t for k in ("joke", "funny", "make me laugh")):
        return EMOTION_PLAYFUL
    if "?" in t and any(k in t for k in ("why", "how", "explain", "think")):
        return EMOTION_THINKING
    if any(k in t for k in ("listen", "hear me", "i need to tell you")):
        return EMOTION_LISTENING
    return EMOTION_NEUTRAL


def emotion_for_outcome(kind: str) -> str:
    mapping = {
        "compliment": EMOTION_BLUSHING,
        "affection": EMOTION_LOVING,
        "comfort": EMOTION_HAPPY,
        "joke": EMOTION_PLAYFUL,
        "story": EMOTION_LOVING,
        "listening": EMOTION_LISTENING,
        "thinking": EMOTION_THINKING,
        "sad": EMOTION_SAD,
        "neutral": EMOTION_NEUTRAL,
    }
    return mapping.get(kind.lower(), EMOTION_NEUTRAL)
