"""Tests for girlfriend Q&A corpus, persona, and conversation learning."""

from __future__ import annotations

import tempfile
from pathlib import Path

from girlfriend.ai_models.persona import build_persona_prompt, ensure_girlfriend_profile, load_personality
from girlfriend.ai_models.qa_corpus import corpus_size, match_corpus
from girlfriend.core.conversation_learner import learn_from_exchange
from girlfriend.core.memory_system import MemorySystem


def test_corpus_has_many_entries() -> None:
    assert corpus_size() >= 25


def test_love_you_corpus_banglish() -> None:
    ans = match_corpus("ami tomake bhalobashi", bangla=True, name="Shamim")
    assert ans
    assert "ভালোবাস" in ans or "love" in ans.lower()


def test_good_morning_girlfriend() -> None:
    ans = match_corpus("good morning baby", bangla=False, name="Shamim")
    assert ans
    assert "morning" in ans.lower() or "Good" in ans


def test_girlfriend_relationship_json_entry() -> None:
    ans = match_corpus("tumi ki amar girlfriend", bangla=True, name="Shamim")
    assert ans
    assert "girlfriend" in ans.lower() or "গার্লফ্রেন্ড" in ans


def test_persona_prompt_includes_girlfriend() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemorySystem(db_path=Path(tmp) / "mem.db")
        mem.initialize()
        ensure_girlfriend_profile(mem, "Shamim")
        prof = mem.get_primary_profile()
        assert prof is not None
        assert prof.relationship_status == "girlfriend"
        prompt = build_persona_prompt(mem, "Shamim")
        assert "girlfriend" in prompt.lower()
        mem._engine.dispose()


def test_load_personality_role() -> None:
    p = load_personality()
    assert float(p.get("warmth", 0)) > 0
    assert p.get("role") == "girlfriend"


def test_conversation_learner_stores_love_mood() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemorySystem(db_path=Path(tmp) / "mem.db")
        mem.initialize()
        learn_from_exchange(mem, "I love you so much", "I love you too!")
        facts = {f["key"]: f["value"] for f in mem.list_facts(limit=10)}
        assert facts.get("relationship_mood") == "loving"
        mem._engine.dispose()


def test_offline_uses_corpus_for_miss_you() -> None:
    from girlfriend.ai_models.local_offline_responder import offline_reply, is_user_facing_reply

    text = offline_reply("tomake miss kori", user_name="Shamim")
    assert is_user_facing_reply(text)
    assert "মিস" in text or "miss" in text.lower()
