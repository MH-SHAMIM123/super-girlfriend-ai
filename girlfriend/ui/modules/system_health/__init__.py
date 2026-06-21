"""System health badge module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QLabel, QVBoxLayout

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import SystemHealthAlert
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class SystemHealthModule:
    module_id = "system_health"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._status: Optional[QLabel] = None
        self._last_message = ""

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("System Health", parent)
        self._status = QLabel("All systems nominal.", self._panel.body)
        self._status.setObjectName("MutedLabel")
        self._status.setWordWrap(True)
        self._panel.body_layout.addWidget(self._status)
        return self._panel

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.health_alert.connect(self._on_alert)

    def _on_alert(self, ev: object) -> None:
        if not isinstance(ev, SystemHealthAlert) or self._status is None:
            return
        if ev.message == self._last_message:
            return
        self._last_message = ev.message
        color = "#ff2d95" if ev.severity in ("error", "critical") else "#00e5ff"
        self._status.setText(ev.message)
        self._status.setStyleSheet(f"color: {color};")

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(SystemHealthModule())
