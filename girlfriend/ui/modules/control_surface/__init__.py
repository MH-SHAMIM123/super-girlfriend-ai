"""Manual override control surface."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton, QVBoxLayout

from girlfriend.domain.modes import Breakpoint, OrchestrationMode
from girlfriend.services.events import ModuleStateChanged, OrchestrationModeChanged
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.bootstrap.application import ApplicationBootstrap
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class ControlSurfaceModule:
    module_id = "control_surface"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._bootstrap: Optional["ApplicationBootstrap"] = None
        self._mode_btn: Optional[QPushButton] = None
        self._provider_boxes: dict[str, QCheckBox] = {}

    def attach_bootstrap(self, bootstrap: "ApplicationBootstrap") -> None:
        self._bootstrap = bootstrap

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("Control Surface", parent)
        layout = self._panel.body_layout

        self._mode_btn = QPushButton("Mode: Autopilot", self._panel.body)
        self._mode_btn.setObjectName("AccentButton")
        self._mode_btn.clicked.connect(self._toggle_mode)
        layout.addWidget(self._mode_btn)

        layout.addWidget(self._section_label("API Providers"))
        for provider in ("ollama", "gemini", "openai", "claude"):
            cb = QCheckBox(provider.upper(), self._panel.body)
            cb.setChecked(True)
            cb.toggled.connect(lambda checked, p=provider: self._toggle_provider(p, checked))
            self._provider_boxes[provider] = cb
            layout.addWidget(cb)

        layout.addWidget(self._section_label("Modules"))
        row = QHBoxLayout()
        stop_btn = QPushButton("Disable Weather", self._panel.body)
        stop_btn.setObjectName("DangerButton")
        stop_btn.clicked.connect(lambda: self._set_module("weather", False))
        enable_btn = QPushButton("Enable Weather", self._panel.body)
        enable_btn.setObjectName("GhostButton")
        enable_btn.clicked.connect(lambda: self._set_module("weather", True))
        row.addWidget(stop_btn)
        row.addWidget(enable_btn)
        layout.addLayout(row)
        layout.addStretch(1)
        return self._panel

    @staticmethod
    def _section_label(text: str):
        from PyQt6.QtWidgets import QLabel

        lbl = QLabel(text)
        lbl.setObjectName("PanelTitle")
        return lbl

    def _toggle_mode(self) -> None:
        if self._bootstrap is None:
            return
        control = self._bootstrap.control_registry
        new_mode = (
            OrchestrationMode.MANUAL
            if control.mode == OrchestrationMode.AUTOPILOT
            else OrchestrationMode.AUTOPILOT
        )
        control.set_mode(new_mode)
        if self._mode_btn is not None:
            label = "Manual" if new_mode == OrchestrationMode.MANUAL else "Autopilot"
            self._mode_btn.setText(f"Mode: {label}")
        self._bootstrap.event_bus.publish(OrchestrationModeChanged(mode=new_mode.value))

    def _toggle_provider(self, provider: str, enabled: bool) -> None:
        if self._bootstrap is None:
            return
        self._bootstrap.control_registry.set_provider_enabled(provider, enabled)

    def _set_module(self, module_id: str, enabled: bool) -> None:
        if self._bootstrap is None:
            return
        self._bootstrap.module_registry.set_enabled(module_id, enabled)
        self._bootstrap.event_bus.publish(ModuleStateChanged(module_id=module_id, enabled=enabled))

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.mode_changed.connect(self._on_mode_changed)

    def _on_mode_changed(self, mode: str) -> None:
        if self._mode_btn is not None:
            label = mode.capitalize()
            self._mode_btn.setText(f"Mode: {label}")

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(ControlSurfaceModule())
