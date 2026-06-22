"""Assistant response must update UI on the Qt main thread."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from girlfriend.services.events import AssistantResponseGenerated
from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge
from girlfriend.ui.shell.aura.widgets.dialogue_card import AuraDialogueCard


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_bridge_delivers_response_to_main_thread(qapp, qtbot) -> None:
    bridge = EventUiBridge()
    card = AuraDialogueCard()
    qtbot.addWidget(card)

    seen: list[str] = []

    def on_response(ev: AssistantResponseGenerated) -> None:
        reply = (ev.response_text or "").strip()
        card.set_message(reply, animate=False)
        seen.append(reply)

    bridge.assistant_response.connect(on_response)

    def publish_from_worker() -> None:
        bridge.assistant_response.emit(
            AssistantResponseGenerated(response_text="Hello from AURA", emotion="happy", source="llm")
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(publish_from_worker)

    qtbot.waitUntil(lambda: bool(seen), timeout=3000)
    assert card._body._label.text() == "Hello from AURA"
