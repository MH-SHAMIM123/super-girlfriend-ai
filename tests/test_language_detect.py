"""Banglish language detection."""

from __future__ import annotations

from girlfriend.ai_models.language_detect import banglish_score, prefers_bangla_reply


def test_banglish_romanized_detected() -> None:
    msg = "ami toh r o voi peye geci vabci tumi amk chere cole geco"
    assert banglish_score(msg) >= 3
    assert prefers_bangla_reply(msg)


def test_english_not_bangla() -> None:
    assert not prefers_bangla_reply("open the browser please")
