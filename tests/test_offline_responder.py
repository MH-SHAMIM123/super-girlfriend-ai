"""Tests for local offline companion replies."""

from __future__ import annotations

from girlfriend.ai_models.fallback_handler import FallbackAttempt
from girlfriend.ai_models.language_detect import prefers_bangla_reply
from girlfriend.ai_models.local_offline_responder import (
    is_user_facing_reply,
    offline_reply,
    summarize_provider_failures,
)


def test_greeting_reply_is_conversational_not_technical() -> None:
    text = offline_reply("hi aura", user_name="Shamim")
    assert is_user_facing_reply(text)
    assert "Shamim" in text
    assert "ollama" not in text.lower()


def test_bengali_greeting() -> None:
    text = offline_reply("হাই আউরা", user_name="Shamim")
    assert "আছি" in text
    assert is_user_facing_reply(text)


def test_banglish_abandonment_fear_gets_reassurance() -> None:
    msg = "ami toh r o voi peye geci vabci tumi amk chere cole geco"
    assert prefers_bangla_reply(msg)
    text = offline_reply(msg, user_name="Shamim")
    assert is_user_facing_reply(text)
    assert "কোথাও যাচ্ছি না" in text or "ভয়" in text
    assert "I heard you" not in text
    assert "ollama" not in text.lower()


def test_summarize_quota_and_ollama() -> None:
    attempts = (
        FallbackAttempt("gemini", False, "429 quota exceeded"),
        FallbackAttempt("ollama_last_chance", False, "[WinError 10061] connection refused"),
    )
    summary = summarize_provider_failures(attempts)
    assert "limit" in summary.lower()
    assert "local engine" in summary.lower()


def test_pipeline_humanizes_offline_provider() -> None:
    from girlfriend.domain.pipeline import PipelineStage
    from girlfriend.ui.shell.aura.helpers import format_pipeline_thought

    text = format_pipeline_thought((PipelineStage("llm", "success", "offline_responder"),))
    assert "offline_responder" not in text
    assert "Companion voice" in text


def test_fallback_handler_uses_offline_responder() -> None:
    from girlfriend.ai_models.fallback_handler import FallbackHandler

    def _fail(**_kwargs: object) -> str:
        raise RuntimeError("429 quota exceeded")

    handler = FallbackHandler([("gemini", _fail)])
    text, attempts = handler.generate("hello", user_name="Shamim")
    assert is_user_facing_reply(text)
    assert attempts[-1].provider == "offline_responder"
    assert attempts[-1].ok is True
