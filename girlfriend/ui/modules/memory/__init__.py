"""Memory subsystem status module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QLabel

from girlfriend.domain.modes import Breakpoint
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.bootstrap.application import ApplicationBootstrap
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class MemoryModule:
    module_id = "memory"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._label: Optional[QLabel] = None
        self._bootstrap: Optional["ApplicationBootstrap"] = None
        self._timer: Optional[QTimer] = None
        self._last_text = ""

    def attach_bootstrap(self, bootstrap: "ApplicationBootstrap") -> None:
        self._bootstrap = bootstrap

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("Memory", parent)
        self._label = QLabel("Loading…", self._panel.body)
        self._label.setObjectName("MutedLabel")
        self._label.setWordWrap(True)
        self._panel.body_layout.addWidget(self._label)
        self._timer = QTimer(self._panel)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(5000)
        self._refresh()
        return self._panel

    def _refresh(self) -> None:
        if self._label is None or self._bootstrap is None:
            return
        mem = self._bootstrap.orchestrator.memory
        try:
            health = mem.healthcheck()
            recent = len(mem.recent_conversations(limit=100))
            text = f"DB: {health.get('ok', '?')} | Conversations: {recent}"
        except Exception as exc:  # noqa: BLE001
            text = f"Memory error: {exc}"
        if text == self._last_text:
            return
        self._last_text = text
        self._label.setText(text)

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.assistant_response.connect(lambda _ev: self._refresh())

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        if self._timer is not None:
            self._timer.stop()
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(MemoryModule())
