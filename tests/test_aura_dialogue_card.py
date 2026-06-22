"""Aura dialogue card behaviour."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from girlfriend.ui.shell.aura.widgets.dialogue_card import AuraDialogueCard


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_dialogue_placeholder_when_empty(qapp) -> None:
    card = AuraDialogueCard()
    card.show()
    qapp.processEvents()
    card.set_message("")
    assert card._scroll.isHidden()
    assert not card._placeholder.isHidden()


def test_dialogue_shows_message_immediately(qapp) -> None:
    card = AuraDialogueCard()
    card.show()
    qapp.processEvents()
    card.set_message("Sure! Opening browser for you now.", animate=False)
    assert not card._scroll.isHidden()
    assert card._body._label.text() == "Sure! Opening browser for you now."


def test_dialogue_processing_state(qapp) -> None:
    card = AuraDialogueCard()
    card.show()
    qapp.processEvents()
    card.set_processing("Thinking…")
    assert "Thinking" in card._placeholder.text()
    assert card._scroll.isHidden()
