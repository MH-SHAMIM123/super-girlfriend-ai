"""Domain emotion classification tests."""

from __future__ import annotations

from girlfriend.domain.emotions import EMOTION_LOVING, classify_user_message


def test_classify_loving() -> None:
    assert classify_user_message("I love you so much") == EMOTION_LOVING
