"""WhatsApp command channel status."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QLabel

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import CommandExecuted
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class WhatsAppModule:
    module_id = "whatsapp"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._label: Optional[QLabel] = None
        self._last = ""

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("WhatsApp", parent)
        self._label = QLabel("Idle — say 'send whatsapp to …'", self._panel.body)
        self._label.setObjectName("MutedLabel")
        self._label.setWordWrap(True)
        self._panel.body_layout.addWidget(self._label)
        return self._panel

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.command_executed.connect(self._on_command)

    def _on_command(self, ev: object) -> None:
        if not isinstance(ev, CommandExecuted) or self._label is None:
            return
        if "social" not in ev.command_name and "whatsapp" not in ev.command_name.lower():
            return
        text = f"{ev.command_name}: {ev.status}"
        if text == self._last:
            return
        self._last = text
        self._label.setText(text)

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(WhatsAppModule())
