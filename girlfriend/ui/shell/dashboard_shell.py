"""Central Intelligence Dashboard shell."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from girlfriend.bootstrap.application import ApplicationBootstrap
from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import (
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    EventLogEntry,
    MessageReceived,
    ModuleStateChanged,
    OrchestrationModeChanged,
    PipelineTraceRecorded,
    SystemHealthAlert,
    TelemetryUpdated,
    utc_now,
)
from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge
from girlfriend.ui.modules.avatar import AvatarModule
from girlfriend.ui.modules.chat import ChatModule
from girlfriend.ui.modules.command_hierarchy import CommandHierarchyModule
from girlfriend.ui.modules.control_surface import ControlSurfaceModule
from girlfriend.ui.modules.memory import MemoryModule
from girlfriend.ui.modules.smart_home import SmartHomeModule
from girlfriend.ui.shell.frameless_window import FramelessMainWindow
from girlfriend.ui.shell.responsive_grid import ResponsiveGridLayout
from girlfriend.ui.themes.theme_provider import ThemeProvider
from girlfriend.utils.background_tasks import BackgroundTaskRunner
from girlfriend.utils.config_manager import ConfigManager

logger = logging.getLogger(__name__)


class _TtsRelay:
    """Late-bound TTS callbacks for avatar module wiring."""

    def __init__(self) -> None:
        self._start: Callable[[str], None] = lambda _t: None
        self._done: Callable[[str], None] = lambda _t: None

    def bind(self, start: Callable[[str], None], done: Callable[[str], None]) -> None:
        self._start = start
        self._done = done

    def on_start(self, text: str) -> None:
        self._start(text)

    def on_done(self, text: str) -> None:
        self._done(text)


class DashboardShell(FramelessMainWindow):
    """Grid dashboard hosting modular widgets wired through ApplicationBootstrap."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title="Central Intelligence Dashboard", parent=parent)
        self._config = config or ConfigManager()
        self.resize(
            self._config.get_int("window_width", 1400),
            self._config.get_int("window_height", 900),
        )

        self._relay = _TtsRelay()
        self._bootstrap = ApplicationBootstrap.create(
            self._config,
            on_tts_start=self._relay.on_start,
            on_tts_done=self._relay.on_done,
        )
        self._bridge = EventUiBridge(self)
        self._wire_event_bus()
        self._bootstrap.start_background_services()

        self._grid = ResponsiveGridLayout(self)
        self._mount_modules()
        self.set_content_widget(self._grid)

        self._runner = BackgroundTaskRunner(self)
        self._runner.signals.finished.connect(
            self._on_pipeline_finished, Qt.ConnectionType.QueuedConnection
        )
        self._runner.signals.failed.connect(
            self._on_pipeline_failed, Qt.ConnectionType.QueuedConnection
        )

        theme_id = str(self._config.get("theme", "cyberpunk_glass") or "cyberpunk_glass")
        self._theme = ThemeProvider(theme_id)
        self._theme.apply()

        self._wire_menu()
        self.statusBar().showMessage("CID ready.")

        if self._config.get_bool("voice_enabled", True):
            self._bootstrap.start_voice()
        else:
            self._voice_toggle.setChecked(False)
            self._voice_toggle.setText("Listening: Off")

    def _mount_modules(self) -> None:
        registry = self._bootstrap.module_registry
        chat_mod: Optional[ChatModule] = None
        avatar_mod: Optional[AvatarModule] = None

        for mod in registry.dashboard_modules().values():
            if isinstance(mod, ControlSurfaceModule):
                mod.attach_bootstrap(self._bootstrap)
            if isinstance(mod, CommandHierarchyModule):
                mod.attach_bootstrap(self._bootstrap)
            if isinstance(mod, MemoryModule):
                mod.attach_bootstrap(self._bootstrap)
            if isinstance(mod, SmartHomeModule):
                mod.attach_bootstrap(self._bootstrap)
            if isinstance(mod, ChatModule):
                chat_mod = mod
            if isinstance(mod, AvatarModule):
                avatar_mod = mod

            widget = mod.create_widget(self._grid)
            mod.subscribe(self._bootstrap.event_bus, self._bridge)
            self._grid.add_module(mod.module_id, widget)

        if avatar_mod is not None:
            self._relay.bind(*avatar_mod.tts_callbacks())

        if chat_mod is not None:
            chat_mod.set_send_handler(self._enqueue_message)

        self._notify_breakpoint(self._grid.breakpoint)

    def _notify_breakpoint(self, bp: Breakpoint) -> None:
        for mod in self._bootstrap.module_registry.dashboard_modules().values():
            mod.on_layout_breakpoint(bp)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        bp = self._grid.breakpoint
        self._notify_breakpoint(bp)

    def _wire_event_bus(self) -> None:
        bus = self._bootstrap.event_bus

        def _assistant(ev: AssistantResponseGenerated) -> None:
            self._bridge.assistant_response.emit(ev)
            meta = ev.router_metadata or {}
            latency = meta.get("latency_ms")
            if latency is not None:
                self._bootstrap.telemetry_store.set_api_latency_ms(float(latency))

        bus.subscribe(EmotionChanged, lambda ev: self._bridge.emotion_changed.emit(ev.new_emotion))
        bus.subscribe(AssistantResponseGenerated, _assistant)
        bus.subscribe(TelemetryUpdated, lambda ev: self._bridge.telemetry_updated.emit(ev))
        bus.subscribe(SystemHealthAlert, lambda ev: self._bridge.health_alert.emit(ev))
        bus.subscribe(CommandExecuted, lambda ev: self._bridge.command_executed.emit(ev))
        bus.subscribe(PipelineTraceRecorded, lambda ev: self._bridge.pipeline_trace.emit(ev))
        bus.subscribe(ModuleStateChanged, lambda ev: self._bridge.module_state_changed.emit(ev))
        bus.subscribe(
            OrchestrationModeChanged,
            lambda ev: self._bridge.mode_changed.emit(ev.mode),
        )
        bus.subscribe(
            MessageReceived,
            lambda ev: logger.debug("message_received chars=%d", len(ev.content or "")),
        )

        for et in (
            MessageReceived,
            AssistantResponseGenerated,
            CommandExecuted,
            EmotionChanged,
            SystemHealthAlert,
            TelemetryUpdated,
            PipelineTraceRecorded,
            ModuleStateChanged,
            OrchestrationModeChanged,
        ):
            bus.subscribe(
                et,
                lambda ev, event_type=et: self._bridge.event_logged.emit(
                    EventLogEntry(
                        timestamp=utc_now(),
                        event_type=getattr(event_type, "__name__", str(event_type)),
                        summary=str(ev)[:240],
                    )
                ),
            )

    def _wire_menu(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("File")
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        theme_menu = bar.addMenu("Theme")
        for tid in ("cyberpunk_glass", "dark", "holographic", "mission_control"):
            act = QAction(tid.replace("_", " ").title(), self)
            act.triggered.connect(lambda _checked=False, t=tid: self._swap_theme(t))
            theme_menu.addAction(act)

        voice_menu = bar.addMenu("Voice")
        self._voice_toggle = QAction("Listening: On", self)
        self._voice_toggle.setCheckable(True)
        self._voice_toggle.setChecked(self._config.get_bool("voice_enabled", True))
        self._voice_toggle.toggled.connect(self._on_voice_toggled)
        voice_menu.addAction(self._voice_toggle)

        help_menu = bar.addMenu("Help")
        diag = QAction("Run diagnostics…", self)
        diag.triggered.connect(self._show_diagnostics)
        help_menu.addAction(diag)

    def _swap_theme(self, theme_id: str) -> None:
        from girlfriend.ui.themes.theme_provider import normalize_theme

        canonical = normalize_theme(theme_id)
        self._config.set("theme", canonical)
        if canonical == "holographic":
            QMessageBox.information(
                self,
                "Theme Switch",
                "Theme changed to Holographic. Please restart the application to apply the layout.",
            )
        else:
            self._theme.reload(canonical)

    def _on_voice_toggled(self, checked: bool) -> None:
        self._config.set("voice_enabled", checked)
        if checked:
            self._bootstrap.start_voice()
            self._voice_toggle.setText("Listening: On")
            self.statusBar().showMessage("Voice pipeline started.")
        else:
            self._bootstrap.stop_voice()
            self._voice_toggle.setText("Listening: Off")
            self.statusBar().showMessage("Voice pipeline stopped.")

    def _show_diagnostics(self) -> None:
        report = self._bootstrap.diagnostics()
        text = "\n".join(f"{k}: {v}" for k, v in report.items())
        QMessageBox.information(self, "Diagnostics", text[:8000])

    def _enqueue_message(self, text: str) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(True)
        self._runner.run(self._execute_pipeline, text)

    def _execute_pipeline(self, text: str) -> dict[str, Any]:
        self._bootstrap.process_message(text)
        return {"kind": "orchestrator", "user": text}

    def _on_pipeline_finished(self, payload: object) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(False)
        chat = self._bootstrap.module_registry.dashboard_modules().get("chat")
        if isinstance(chat, ChatModule):
            chat.set_thinking(False)
        if isinstance(payload, dict) and payload.get("kind") == "orchestrator":
            ev = payload  # pipeline completion marker only
            prov = ""
            self.statusBar().showMessage(f"Turn complete. provider={prov or 'n/a'}")

    def _on_pipeline_failed(self, message: str) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(False)
        chat = self._bootstrap.module_registry.dashboard_modules().get("chat")
        if isinstance(chat, ChatModule):
            chat.set_thinking(False)
            chat._append_bubble("assistant", f"Something went wrong: {message}")
        logger.error("Pipeline failure: %s", message)

    def closeEvent(self, event) -> None:
        self._bootstrap.shutdown()
        self._config.set("window_width", self.width())
        self._config.set("window_height", self.height())
        self._config.save()
        super().closeEvent(event)
