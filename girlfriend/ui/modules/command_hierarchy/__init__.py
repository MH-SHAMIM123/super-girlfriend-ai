"""Command hierarchy: plugins, events, pipeline trace."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QTabWidget

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import EventLogEntry, PipelineTraceRecorded
from girlfriend.ui.modules.base import GlassPanel

if TYPE_CHECKING:
    from girlfriend.bootstrap.application import ApplicationBootstrap
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class CommandHierarchyModule:
    module_id = "command_hierarchy"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._plugins_list: Optional[QListWidget] = None
        self._events_list: Optional[QListWidget] = None
        self._trace_list: Optional[QListWidget] = None
        self._bootstrap: Optional["ApplicationBootstrap"] = None

    def attach_bootstrap(self, bootstrap: "ApplicationBootstrap") -> None:
        self._bootstrap = bootstrap

    def create_widget(self, parent) -> GlassPanel:
        self._panel = GlassPanel("Command Hierarchy", parent)
        tabs = QTabWidget(self._panel.body)
        self._plugins_list = QListWidget(tabs)
        self._plugins_list.setObjectName("ModuleList")
        self._events_list = QListWidget(tabs)
        self._events_list.setObjectName("EventList")
        self._trace_list = QListWidget(tabs)
        self._trace_list.setObjectName("TraceList")
        tabs.addTab(self._plugins_list, "Plugins")
        tabs.addTab(self._events_list, "Events")
        tabs.addTab(self._trace_list, "AI Branch")
        self._panel.body_layout.addWidget(tabs)
        self._refresh_plugins()
        return self._panel

    def _refresh_plugins(self) -> None:
        if self._plugins_list is None or self._bootstrap is None:
            return
        self._plugins_list.clear()
        for row in self._bootstrap.module_registry.list_module_status():
            status = "ON" if row["enabled"] else "OFF"
            text = f"[{status}] {row['module_id']} (p={row['priority']}) — {row['source']}"
            self._plugins_list.addItem(QListWidgetItem(text))

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.event_logged.connect(self._on_event)
        bridge.pipeline_trace.connect(self._on_trace)
        bridge.module_state_changed.connect(lambda _ev: self._refresh_plugins())

    def _on_event(self, ev: object) -> None:
        if not isinstance(ev, EventLogEntry) or self._events_list is None:
            return
        ts = ev.timestamp.strftime("%H:%M:%S")
        self._events_list.addItem(QListWidgetItem(f"{ts} {ev.event_type}: {ev.summary}"))
        self._events_list.scrollToBottom()

    def _on_trace(self, ev: object) -> None:
        if not isinstance(ev, PipelineTraceRecorded) or self._trace_list is None:
            return
        self._trace_list.clear()
        self._trace_list.addItem(QListWidgetItem(f"Turn {ev.turn_id}"))
        for stage in ev.stages:
            line = f"{stage.name} → {stage.status}"
            if stage.detail:
                line += f" ({stage.detail})"
            self._trace_list.addItem(QListWidgetItem(line))

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(CommandHierarchyModule())
