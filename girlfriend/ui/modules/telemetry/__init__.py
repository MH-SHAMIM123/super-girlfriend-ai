"""Real-time telemetry stream module with delta updates."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import TelemetryUpdated
from girlfriend.ui.modules.base import DashboardModule, GlassPanel

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge

_ROWS = (
    ("api_latency_ms", "API Latency (ms)"),
    ("cpu_pct", "CPU %"),
    ("memory_util_pct", "Memory %"),
    ("network_bytes_sec", "Network B/s"),
    ("active_provider", "Provider"),
    ("pipeline_stage", "Pipeline"),
)


class TelemetryModule:
    module_id = "telemetry"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._table: Optional[QTableWidget] = None
        self._last_version = -1
        self._values: dict[str, str] = {}

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("Telemetry Stream", parent)
        self._table = QTableWidget(len(_ROWS), 2, self._panel.body)
        self._table.setObjectName("TelemetryTable")
        self._table.setHorizontalHeaderLabels(["Metric", "Value"])
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setStretchLastSection(True)
        for i, (key, label) in enumerate(_ROWS):
            self._table.setItem(i, 0, QTableWidgetItem(label))
            self._table.setItem(i, 1, QTableWidgetItem("—"))
            self._values[key] = "—"
        self._panel.body_layout.addWidget(self._table)
        return self._panel

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.telemetry_updated.connect(self._on_telemetry)

    def _on_telemetry(self, ev: object) -> None:
        if not isinstance(ev, TelemetryUpdated) or self._table is None:
            return
        snap = ev.snapshot
        if snap.version <= self._last_version:
            return
        self._last_version = snap.version
        mapping = {
            "api_latency_ms": f"{snap.api_latency_ms:.1f}",
            "cpu_pct": f"{snap.cpu_pct:.1f}",
            "memory_util_pct": f"{snap.memory_util_pct:.1f}",
            "network_bytes_sec": str(snap.network_bytes_sec),
            "active_provider": snap.active_provider or "—",
            "pipeline_stage": snap.pipeline_stage,
        }
        for row, (key, _) in enumerate(_ROWS):
            new_val = mapping.get(key, "—")
            if self._values.get(key) == new_val:
                continue
            self._values[key] = new_val
            item = self._table.item(row, 1)
            if item is not None:
                item.setText(new_val)

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None
        self._table = None


def register(registry) -> None:
    registry.register_dashboard_module(TelemetryModule())
