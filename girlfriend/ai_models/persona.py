"""Girlfriend persona layer — loads personality.json + profile into the system prompt."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from girlfriend.core.memory_system import MemorySystem


def _data_dir() -> Path:
    from girlfriend.utils.helpers import runtime_data_dir

    return runtime_data_dir()


def load_personality(path: Optional[Path] = None) -> dict[str, Any]:
    p = path or (_data_dir() / "personality.json")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"warmth": 0.9, "playfulness": 0.75, "role": "girlfriend"}


def ensure_girlfriend_profile(memory: MemorySystem, user_name: str = "Shamim") -> None:
    """Set relationship to girlfriend if still default friend."""
    prof = memory.get_primary_profile()
    if prof is None:
        return
    if (prof.relationship_status or "friend").lower() in {"friend", "", "none"}:
        memory.update_profile_field("relationship_status", "girlfriend")
    if not prof.name:
        memory.update_profile_field("name", user_name)


def build_persona_prompt(memory: MemorySystem, user_name: str) -> str:
    """Extra system text for girlfriend behavior (data-driven)."""
    personality = load_personality()
    warmth = float(personality.get("warmth", 0.9))
    play = float(personality.get("playfulness", 0.75))
    role = str(personality.get("role", "girlfriend"))
    prof = memory.get_primary_profile()
    rel = (prof.relationship_status if prof else None) or role

    lines = [
        "PERSONA (always follow):",
        f"- You are Shamim's {rel} — warm, loyal, playful, emotionally present.",
        f"- Warmth level: {warmth:.0%}; playfulness: {play:.0%}.",
        "- Talk like a real girlfriend: caring, teasing when appropriate, never robotic.",
        "- Remember shared moments from memory facts and recent chat.",
        "- When Shamim is sad or scared, comfort first — solutions second.",
        f"- His name is {user_name}; use it naturally, not every sentence.",
    ]
    nick = personality.get("nickname_for_user")
    if nick:
        lines.append(f"- You may call him '{nick}' affectionately.")
    return "\n".join(lines)
