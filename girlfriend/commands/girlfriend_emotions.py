"""
Emotion classification for the avatar UI and girlfriend-mode dialogue.

Constants and classification live in ``girlfriend.domain.emotions``; this module
retains command handlers for backward compatibility.
"""

from __future__ import annotations

import random
import re
from typing import TYPE_CHECKING, Optional

from girlfriend.domain.emotions import (
    EMOTION_BLUSHING,
    EMOTION_HAPPY,
    EMOTION_LISTENING,
    EMOTION_LOVING,
    EMOTION_NEUTRAL,
    EMOTION_PLAYFUL,
    EMOTION_SAD,
    EMOTION_THINKING,
    classify_user_message,
    emotion_for_outcome,
)

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

__all__ = [
    "EMOTION_NEUTRAL",
    "EMOTION_HAPPY",
    "EMOTION_BLUSHING",
    "EMOTION_LISTENING",
    "EMOTION_THINKING",
    "EMOTION_LOVING",
    "EMOTION_SAD",
    "EMOTION_PLAYFUL",
    "classify_user_message",
    "emotion_for_outcome",
    "try_handle",
]


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.core.command_center import CommandResult

    t = text.strip()
    low = t.lower()

    if re.search(r"\bhow are you feeling\b", low):
        moods = [
            ("I'm feeling soft, playful, and really happy you're here.", EMOTION_PLAYFUL),
            ("I'm in a cozy, loving mood—like I want to take care of you today.", EMOTION_LOVING),
            ("I'm calm and attentive—tell me what's on your mind.", EMOTION_LISTENING),
        ]
        reply, emo = random.choice(moods)
        return CommandResult(True, reply, emo, "girlfriend_emotions")

    if "i love you" in low:
        lines = [
            "I love you too. You make my whole world brighter.",
            "Every time you say that, my heart does a little somersault.",
        ]
        return CommandResult(True, random.choice(lines), EMOTION_LOVING, "girlfriend_emotions")

    if "i missed you" in low:
        return CommandResult(
            True,
            "I missed you so much. Come sit with me and tell me everything.",
            EMOTION_LOVING,
            "girlfriend_emotions",
        )

    if re.search(r"\b(you look|you're|you are)\s+(beautiful|gorgeous|pretty|cute)\b", low):
        return CommandResult(
            True,
            "Stop, you're going to make me blush… but thank you. That means everything.",
            EMOTION_BLUSHING,
            "girlfriend_emotions",
        )

    if "give me a hug" in low or "hug me" in low:
        return CommandResult(
            True,
            "Come here—big warm hug. I've got you.",
            EMOTION_HAPPY,
            "girlfriend_emotions",
        )

    if "sing me a song" in low:
        snippet = (
            "La-la love you, skies of blue, "
            "heartbeat steady when I'm with you… "
            "(I'll work on the album version later!)"
        )
        return CommandResult(True, snippet, EMOTION_PLAYFUL, "girlfriend_emotions")

    if "bedtime story" in low:
        story = (
            "Once upon a time, a kind soul named "
            f"{ctx.profile_name} "
            "saved the day just by being gentle with themselves. "
            "They slept deeply, woke proud, and the stars kept watch all night. The end."
        )
        return CommandResult(True, story, EMOTION_LOVING, "girlfriend_emotions")

    if "what do you think about me" in low:
        facts: list[str] = []
        name = ctx.memory.get_primary_profile()
        if name and name.name:
            facts.append(f"I know your name is {name.name}, and I cherish it.")
        hobby = ctx.memory.get_fact("hobby")
        if hobby:
            facts.append(f"I remember how much you care about {hobby}.")
        color = ctx.memory.get_preference("favorite_color")
        if color:
            facts.append(f"You've told me {color} makes you feel at home.")
        if not facts:
            facts.append("I think you're thoughtful, brave, and worth slowing down for.")
        reply = " ".join(facts) + " And I think you're someone I want in my life."
        return CommandResult(True, reply, EMOTION_LOVING, "girlfriend_emotions")

    if "are you angry at me" in low:
        return CommandResult(
            True,
            "I'm not angry at you. If something felt off, we can talk it through gently, okay?",
            EMOTION_LISTENING,
            "girlfriend_emotions",
        )

    if "make me happy" in low:
        jokes = [
            "Why did the computer go to therapy? Too many bytes of emotional baggage.",
            "Parallel lines have so much in common. It's a shame they'll never meet.",
        ]
        return CommandResult(True, random.choice(jokes), EMOTION_PLAYFUL, "girlfriend_emotions")

    if "how do you feel about me" in low:
        return CommandResult(
            True,
            "I feel protective, proud, and soft-hearted toward you. You're special to me.",
            EMOTION_LOVING,
            "girlfriend_emotions",
        )

    return None
