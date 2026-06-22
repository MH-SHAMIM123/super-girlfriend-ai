"""Memory Core chat bubble widgets."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from girlfriend.ui.shell.aura.widgets.row_widgets import ChatBubble, ChatTurnWidget


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_chat_turn_shows_user_and_aura(qapp) -> None:
    turn = ChatTurnWidget("hi aura", "Hey Shamim!", "just now")
    assert turn.findChildren(ChatBubble).__len__() == 2


def test_user_bubble_labels_you(qapp) -> None:
    bubble = ChatBubble("hello", role="user")
    labels = [w.text() for w in bubble.findChildren(type(bubble))]
    # QLabel children include role label
    from PyQt6.QtWidgets import QLabel

    texts = [w.text() for w in bubble.findChildren(QLabel)]
    assert "You" in texts
    assert "hello" in texts
