"""Tests for companion knowledge and industry-standard offline replies."""

from __future__ import annotations

from girlfriend.ai_models.companion_knowledge import try_knowledge_answer
from girlfriend.ai_models.language_detect import prefers_bangla_reply
from girlfriend.ai_models.local_offline_responder import is_user_facing_reply, offline_reply


def test_tomar_name_ki_gets_aura_identity() -> None:
    msg = "tomar name ki?"
    text = offline_reply(msg, user_name="Shamim")
    assert "AURA" in text
    assert "যেতে চাও" not in text
    assert "খেতে" not in text
    assert is_user_facing_reply(text)


def test_coxs_bazar_banglish_gets_travel_answer() -> None:
    msg = "cox's bazar kivabe jabo?"
    assert prefers_bangla_reply(msg)
    text = offline_reply(msg, user_name="Shamim")
    assert is_user_facing_reply(text)
    assert "RULES" not in text
    assert "cloud brain" not in text.lower()
    assert "কক্সবাজার" in text or "বিমান" in text or "বাস" in text


def test_knowledge_coxs_bazar_direct() -> None:
    ans = try_knowledge_answer("cox's bazar kivabe jabo", bangla=True, name="Shamim")
    assert ans
    assert "কক্সবাজার" in ans or "বিমান" in ans


def test_no_system_prompt_leak() -> None:
    text = offline_reply(
        "tell me something",
        user_name="Shamim",
        memory_facts=["RULES:", "Be concise: Keep responses short"],
    )
    assert "RULES" not in text
    assert "concise" not in text.lower()
