"""Smart home webhook status module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QLabel

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import CommandExecuted
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.bootstrap.application import ApplicationBootstrap
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class SmartHomeModule:
    module_id = "smart_home"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._label: Optional[QLabel] = None
        self._bootstrap: Optional["ApplicationBootstrap"] = None
        self._last = ""

    def attach_bootstrap(self, bootstrap: "ApplicationBootstrap") -> None:
        self._bootstrap = bootstrap

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("Smart Home", parent)
        url = ""
        if self._bootstrap is not None:
            url = str(self._bootstrap.config.get("smart_home_webhook_url", "") or "")
        status = "Configured" if url else "No webhook URL in settings"
        self._label = QLabel(status, self._panel.body)
        self._label.setObjectName("MutedLabel")
        self._label.setWordWrap(True)
        self._panel.body_layout.addWidget(self._label)
        return self._panel

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.command_executed.connect(self._on_command)

    def _on_command(self, ev: object) -> None:
        if not isinstance(ev, CommandExecuted) or self._label is None:
            return
        if "smart_home" not in ev.command_name:
            return
        text = f"Last action: {ev.status}"
        if text == self._last:
            return
        self._last = text
        self._label.setText(text)

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(SmartHomeModule())
