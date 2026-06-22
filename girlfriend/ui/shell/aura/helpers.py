"""Shared formatting helpers for AURA dashboard panels."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from girlfriend.domain.pipeline import PipelineStage

_STAGE_LABELS = {
    "self-learner": "Learning from context",
    "self_learner": "Learning from context",
    "plugins": "Checking plugins",
    "commands": "Running system commands",
    "llm": "Generating response",
    "memory": "Searching memory",
    "voice": "Processing voice",
}


_PROVIDER_LABELS = {
    "offline_responder": "Companion voice",
    "ollama": "Ollama",
    "ollama_last_chance": "Ollama",
    "groq": "Groq",
    "gemini": "Gemini",
    "openai": "OpenAI",
    "openai_complex": "OpenAI",
    "claude": "Claude",
    "claude_romantic": "Claude",
}


def _humanize_provider(detail: str) -> str:
    key = (detail or "").strip().lower()
    return _PROVIDER_LABELS.get(key, detail.replace("_", " ").title() if detail else "")


def format_pipeline_thought(stages: tuple[PipelineStage, ...] | None) -> str:
    if not stages:
        return (
            "I analyzed your system performance. Everything looks optimized. "
            "Would you like me to free up more memory or clean temporary files?"
        )
    parts: list[str] = []
    for stage in stages[-5:]:
        name = getattr(stage, "name", str(stage))
        label = _STAGE_LABELS.get(name, name.replace("_", " ").title())
        status = getattr(stage, "status", "")
        if status == "skip":
            continue
        detail = getattr(stage, "detail", "") or ""
        if name == "llm" and detail:
            detail = _humanize_provider(detail)
        if detail:
            parts.append(f"{label}: {detail[:60]}")
        else:
            parts.append(label)
    return " → ".join(parts) if parts else "Analyzing context and preparing response…"


def relative_time(ts: Any) -> str:
    if ts is None:
        return "recently"
    try:
        if isinstance(ts, str):
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        else:
            dt = ts
        now = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        delta = now - dt
        secs = int(delta.total_seconds())
        if secs < 60:
            return "just now"
        hours = secs // 3600
        if hours < 24:
            return f"{hours}h ago"
        days = hours // 24
        if days == 1:
            return "Yesterday"
        return f"{days} days ago"
    except (ValueError, TypeError):
        return "recently"
