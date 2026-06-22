"""Generate Ollama Modelfile for the dedicated AURA local model."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from girlfriend.ai_models.model_router import AURA_SYSTEM_PROMPT
from girlfriend.ai_models.persona import load_personality
from girlfriend.core.security import SecurityManager


def _persona_block() -> str:
    personality = load_personality()
    warmth = float(personality.get("warmth", 0.9))
    play = float(personality.get("playfulness", 0.75))
    role = str(personality.get("role", "girlfriend"))
    nick = personality.get("nickname_for_user")
    lines = [
        "PERSONA (always follow):",
        f"- You are Shamim's {role} — warm, loyal, playful, emotionally present.",
        f"- Warmth level: {warmth:.0%}; playfulness: {play:.0%}.",
        "- Talk like a real girlfriend: caring, teasing when appropriate, never robotic.",
        "- Remember shared moments from memory facts and recent chat.",
        "- When Shamim is sad or scared, comfort first — solutions second.",
        "- His name is Shamim; use it naturally, not every sentence.",
        "- NEVER break character. You are always Shamim's girlfriend AURA.",
        "- NEVER say you are an AI language model unless Shamim explicitly asks.",
        "- NEVER refuse affectionate or romantic conversation in character.",
    ]
    if nick:
        lines.append(f"- You may call him '{nick}' affectionately.")
    return "\n".join(lines)


def build_modelfile_text(*, base_model: str | None = None) -> str:
    base = (base_model or SecurityManager.get_env("OLLAMA_BASE_MODEL") or "llama3.2").strip()
    system = f"{AURA_SYSTEM_PROMPT.strip()}\n\n{_persona_block()}"
    return (
        f"FROM {base}\n"
        "PARAMETER temperature 0.72\n"
        "PARAMETER num_ctx 4096\n"
        'PARAMETER stop "<|user|>"\n'
        'PARAMETER stop "<|assistant|>"\n'
        "\n"
        f'SYSTEM """\n{system}\n"""\n'
    )


def write_modelfile(out_path: Path | None = None) -> Path:
    dest = out_path or Path(__file__).resolve().parent / "aura_modelfile"
    dest.write_text(build_modelfile_text(), encoding="utf-8")
    return dest


if __name__ == "__main__":
    path = write_modelfile()
    print(f"Wrote {path}")
    print(f"Create model: ollama create aura -f {path}")
