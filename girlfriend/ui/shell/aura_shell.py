"""AURA OS Intelligence dashboard shell."""

from __future__ import annotations

import logging
import webbrowser
from typing import Any, Optional

from PyQt6.QtCore import Qt, QRectF, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QFileDialog,
    QGraphicsProxyWidget,
    QGraphicsView,
    QMessageBox,
    QSizePolicy,
    QWidget,
)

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
from girlfriend.ui.shell.aura.components import (
    AiThoughtsPanel,
    AuraCommandDeck,
    AuraPanel,
    AuraSidebar,
    AuraTopBar,
    MemoryCorePanel,
    MissionLogPanel,
)
from girlfriend.ui.shell.aura.layout_spec import (
    DESIGN_H,
    DESIGN_W,
    AuraLayoutSpec,
    Z_COMMAND_DECK,
    Z_HUD,
    build_layout,
    iter_layout_regions,
    validate_layout,
)
from girlfriend.ui.shell.aura.premium_widgets import (
    AuraHeroSection,
    AuraMetricsColumn,
    SystemHealthDonutWidget,
)
from girlfriend.ui.shell.aura.scene import AuraScene
from girlfriend.ui.shell.frameless_window import FramelessMainWindow
from girlfriend.ui.shell.holographic.components import ModuleRegistryDialog
from girlfriend.ui.shell.holographic_shell import _ScaledGraphicsView, clamp_window_size_to_screen
from girlfriend.ui.themes.theme_provider import ThemeProvider, normalize_theme
from girlfriend.utils.background_tasks import BackgroundTaskRunner
from girlfriend.utils.config_manager import ConfigManager
from girlfriend.utils.helpers import env_flag

logger = logging.getLogger(__name__)

_DESIGN_RECT = QRectF(0, 0, DESIGN_W, DESIGN_H)


class _TtsRelay:
    def __init__(self) -> None:
        self._start = lambda _t: None
        self._done = lambda _t: None

    def bind(self, start, done) -> None:
        self._start = start
        self._done = done

    def on_start(self, text: str) -> None:
        self._start(text)

    def on_done(self, text: str) -> None:
        self._done(text)


class AuraShell(FramelessMainWindow):
    """Full-window AURA dashboard on a scaled 1920×1080 canvas."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title="AURA — OS Intelligence System", parent=parent)
        self._config = config or ConfigManager()
        self._layout = AuraLayoutSpec.default()
        self._slot_proxies: dict[str, QGraphicsProxyWidget] = {}
        self._hero: AuraHeroSection | None = None
        self._command_deck: AuraCommandDeck | None = None
        self._mission_log: MissionLogPanel | None = None
        self._thoughts: AiThoughtsPanel | None = None
        self._metrics: AuraMetricsColumn | None = None
        self._health: SystemHealthDonutWidget | None = None
        self._top_bar: AuraTopBar | None = None

        win_w = self._config.get_int("window_width", DESIGN_W)
        win_h = self._config.get_int("window_height", DESIGN_H)
        if win_h > 0 and abs((win_w / win_h) - (DESIGN_W / DESIGN_H)) > 0.05:
            win_h = int(win_w * DESIGN_H / DESIGN_W)
        win_w, win_h = clamp_window_size_to_screen(win_w, win_h)
        self.resize(win_w, win_h)

        self._relay = _TtsRelay()
        self._bootstrap = ApplicationBootstrap.create(
            self._config,
            on_tts_start=self._relay.on_start,
            on_tts_done=self._relay.on_done,
        )
        self._bridge = EventUiBridge(self)
        self._wire_event_bus()
        self._bootstrap.start_background_services()

        self.set_title_bar_visible(True)
        self.set_content_margins(0, 0, 0, 0)
        self.menuBar().hide()
        self._title_label.setStyleSheet(
            "color: #00D2FF; letter-spacing: 2px; font-weight: bold; background: transparent;"
        )

        self.scene = AuraScene(self)
        self.view = _ScaledGraphicsView(self.scene, self)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.view.setStyleSheet("background: transparent; border: none;")
        self.view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.set_content_widget(self.view)

        self._runner = BackgroundTaskRunner(self)
        self._runner.signals.finished.connect(
            self._on_pipeline_finished, Qt.ConnectionType.QueuedConnection
        )
        self._runner.signals.failed.connect(
            self._on_pipeline_failed, Qt.ConnectionType.QueuedConnection
        )

        theme_id = normalize_theme(self._config.get("theme", "aura"))
        self._config.set("theme", theme_id)
        self._theme = ThemeProvider(theme_id)
        self._theme.apply()
        self._theme.apply_to_widget(self)
        self._theme.apply_to_widget(self.view)

        self._waveform_timer = QTimer(self)
        self._waveform_timer.timeout.connect(self._poll_speech_level)
        self._waveform_timer.start(33)

        self._mount_aura()
        self._wire_menu()

        if self._config.get_bool("voice_enabled", True):
            self._bootstrap.start_voice()

        QTimer.singleShot(0, self._sync_layout_and_view)

    def _place_widget(
        self,
        widget: QWidget,
        rect,
        *,
        z: float = Z_HUD,
        slot: str | None = None,
    ) -> QGraphicsProxyWidget:
        widget.setVisible(True)
        widget.show()
        widget.resize(max(1, int(rect.w)), max(1, int(rect.h)))
        widget.setMinimumSize(max(1, int(rect.w)), max(1, int(rect.h)))
        proxy = self.scene.addWidget(widget)
        proxy.setPos(rect.x, rect.y)
        proxy.setZValue(z)
        proxy.setVisible(True)
        proxy.setOpacity(1.0)
        if slot:
            self._slot_proxies[slot] = proxy
        return proxy

    def _place_panel(
        self,
        panel: AuraPanel,
        rect,
        *,
        z: float = Z_HUD,
        slot: str | None = None,
    ) -> QGraphicsProxyWidget:
        panel.set_proxy_mode(True)
        panel.resize(int(rect.w), int(rect.h))
        return self._place_widget(panel, rect, z=z, slot=slot)

    def _mount_aura(self) -> None:
        registry = self._bootstrap.module_registry
        spec = self._layout

        self._top_bar = AuraTopBar(self._bootstrap)
        self._place_widget(self._top_bar, spec.top_bar, slot="top_bar")

        sidebar = AuraSidebar()
        sidebar.nav_clicked.connect(self._on_nav_clicked)
        self._place_widget(sidebar, spec.sidebar, slot="sidebar")

        avatar_module = registry.dashboard_modules().get("avatar")
        hero_factory = None
        if isinstance(avatar_module, AvatarModule):
            self._relay.bind(*avatar_module.tts_callbacks())

            def _factory(parent: QWidget) -> QWidget:
                return avatar_module.create_hero_widget(parent, proxy_mode=True)

            hero_factory = _factory

        self._hero = AuraHeroSection(hero_factory=hero_factory)
        self._hero.pill_clicked.connect(self._command_prefill)
        self._hero.action_requested.connect(self._on_quick_action)
        hero_panel = AuraPanel("", border_color="#00D2FF")
        hero_panel.set_body_widget(self._hero)
        self._place_panel(hero_panel, spec.hero, slot="hero")

        self._metrics = AuraMetricsColumn()
        metrics_panel = AuraPanel("", border_color="#BD00FF")
        metrics_panel.set_body_widget(self._metrics)
        self._place_panel(metrics_panel, spec.metrics_column, slot="metrics_column")

        mem_panel = MemoryCorePanel(self._bootstrap)
        self._place_panel(mem_panel, spec.bottom_memory, slot="bottom_memory")

        self._mission_log = MissionLogPanel()
        self._mission_log.subscribe(self._bridge)
        self._place_panel(self._mission_log, spec.bottom_mission, slot="bottom_mission")

        self._thoughts = AiThoughtsPanel()
        self._thoughts.subscribe(self._bridge)
        self._place_panel(self._thoughts, spec.bottom_thoughts, slot="bottom_thoughts")

        self._health = SystemHealthDonutWidget()
        health_panel = AuraPanel("System Health", border_color="#00FF85")
        health_panel.set_body_widget(self._health)
        self._place_panel(health_panel, spec.bottom_health, slot="bottom_health")

        self._command_deck = AuraCommandDeck()
        self._command_deck.send_requested.connect(self._enqueue_message)
        self._command_deck.voice_toggled.connect(self._on_voice_toggled)
        deck_panel = AuraPanel("", border_color="#00D2FF")
        deck_panel.set_body_widget(self._command_deck)
        self._place_panel(deck_panel, spec.command_deck, z=Z_COMMAND_DECK, slot="command_deck")

        for mod in registry.dashboard_modules().values():
            mod.subscribe(self._bootstrap.event_bus, self._bridge)

        self._notify_breakpoint(Breakpoint.WIDE)

        if env_flag("SGF_DEBUG"):
            for name, rect in iter_layout_regions(spec):
                logger.info("AURA slot %s: x=%.0f y=%.0f w=%.0f h=%.0f", name, rect.x, rect.y, rect.w, rect.h)
            issues = validate_layout(spec)
            if issues:
                logger.warning("AURA layout: %s", "; ".join(issues))

    def _command_prefill(self, text: str) -> None:
        if self._command_deck:
            self._command_deck.set_prefill(text)

    def _on_quick_action(self, action_id: str) -> None:
        handlers = {
            "browser": self._open_browser,
            "files": self._open_files,
            "cleanup": lambda: self._enqueue_message("run system cleanup"),
            "apps": self._open_launch,
            "voice": self._on_voice_toggled,
            "screenshot": lambda: self._enqueue_message("take a screenshot"),
        }
        handler = handlers.get(action_id)
        if handler:
            handler()

    def _on_nav_clicked(self, item_id: str) -> None:
        if item_id == "settings":
            self._show_diagnostics()
        elif item_id == "apps_tools":
            self._open_launch()
        elif item_id == "ai_assistant":
            self._command_prefill("How can I help you today?")
        elif item_id == "files_data":
            self._open_files()
        elif self._mission_log:
            self._mission_log.push_line(f"Nav: {item_id}")

    def _open_browser(self) -> None:
        self._bootstrap.event_bus.publish(CommandExecuted(command_name="open_browser", status="success"))
        webbrowser.open("https://google.com")

    def _open_files(self) -> None:
        self._bootstrap.event_bus.publish(CommandExecuted(command_name="organize_files", status="success"))
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder and self._mission_log:
            self._mission_log.push_line(f"Selected folder: {folder}")

    def _open_launch(self) -> None:
        dlg = ModuleRegistryDialog(self._bootstrap.module_registry, self)
        dlg.exec()

    def _on_voice_toggled(self) -> None:
        enabled = self._config.get_bool("voice_enabled", True)
        new_state = not enabled
        self._config.set("voice_enabled", new_state)
        if new_state:
            self._bootstrap.start_voice()
        else:
            self._bootstrap.stop_voice()

    def _poll_speech_level(self) -> None:
        speaker = self._bootstrap.orchestrator.voice.speaker
        level = speaker.output_level()
        if self._hero:
            self._hero.waveform.set_level(level)
        if self._command_deck:
            self._command_deck.set_level(level)

    def _sync_layout_and_view(self) -> None:
        spec = build_layout(DESIGN_W, DESIGN_H)
        self._layout = spec
        for name, rect in iter_layout_regions(spec):
            self._apply_rect_to_proxy(name, rect)
        self._fit_scene_to_view()

    def _apply_rect_to_proxy(self, slot: str, rect) -> None:
        proxy = self._slot_proxies.get(slot)
        if proxy is None:
            return
        proxy.setPos(rect.x, rect.y)
        w, h = max(1, int(rect.w)), max(1, int(rect.h))
        widget = proxy.widget()
        if widget:
            widget.resize(w, h)
            widget.setMinimumSize(w, h)

    def _fit_scene_to_view(self) -> None:
        self.scene.setSceneRect(_DESIGN_RECT)
        self.view.fit_design_canvas()
        self.scene.invalidate(_DESIGN_RECT)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_scene_to_view()

    def _wire_event_bus(self) -> None:
        bus = self._bootstrap.event_bus

        def _assistant(ev: AssistantResponseGenerated) -> None:
            self._bridge.assistant_response.emit(ev)
            meta = ev.router_metadata or {}
            latency = meta.get("latency_ms")
            if latency is not None:
                self._bootstrap.telemetry_store.set_api_latency_ms(float(latency))
            if self._thoughts:
                self._thoughts.set_thought("Response delivered to Shamim.")

        def _telemetry(ev: TelemetryUpdated) -> None:
            self._bridge.telemetry_updated.emit(ev)
            if self._mission_log and "cpu_pct" in ev.changed_fields:
                self._mission_log.push_line(f"Telemetry: CPU at {int(ev.snapshot.cpu_pct)}%")

        def _health(ev: SystemHealthAlert) -> None:
            self._bridge.health_alert.emit(ev)
            if self._top_bar:
                self._top_bar.set_secure(ev.severity not in ("error", "critical"), ev.message)
            if self._health:
                self._health.set_alert(ev.message)

        bus.subscribe(EmotionChanged, lambda ev: self._bridge.emotion_changed.emit(ev.new_emotion))
        bus.subscribe(AssistantResponseGenerated, _assistant)
        bus.subscribe(TelemetryUpdated, _telemetry)
        bus.subscribe(SystemHealthAlert, _health)
        bus.subscribe(CommandExecuted, lambda ev: self._bridge.command_executed.emit(ev))
        bus.subscribe(PipelineTraceRecorded, lambda ev: self._bridge.pipeline_trace.emit(ev))
        bus.subscribe(ModuleStateChanged, lambda ev: self._bridge.module_state_changed.emit(ev))
        bus.subscribe(OrchestrationModeChanged, lambda ev: self._bridge.mode_changed.emit(ev.mode))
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
        quit_act = file_menu.addAction("Quit")
        quit_act.triggered.connect(self.close)
        help_menu = bar.addMenu("Help")
        diag = help_menu.addAction("Run diagnostics…")
        diag.triggered.connect(self._show_diagnostics)

    def _show_diagnostics(self) -> None:
        report = self._bootstrap.diagnostics()
        text = "\n".join(f"{k}: {v}" for k, v in report.items())
        QMessageBox.information(self, "Diagnostics", text[:8000])

    def _notify_breakpoint(self, bp: Breakpoint) -> None:
        for mod in self._bootstrap.module_registry.dashboard_modules().values():
            mod.on_layout_breakpoint(bp)

    def _enqueue_message(self, text: str) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(True)
        if self._hero:
            self._hero.set_speaking(True)
        if self._thoughts:
            self._thoughts.set_thought(f"Processing: {text[:80]}…")
        self._runner.run(self._execute_pipeline, text)

    def _execute_pipeline(self, text: str) -> dict[str, Any]:
        self._bootstrap.process_message(text)
        return {"kind": "orchestrator", "user": text}

    def _on_pipeline_finished(self, _payload: object) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(False)
        if self._hero:
            self._hero.set_speaking(False)
        chat = self._bootstrap.module_registry.dashboard_modules().get("chat")
        if isinstance(chat, ChatModule):
            chat.set_thinking(False)

    def _on_pipeline_failed(self, message: str) -> None:
        avatar = self._bootstrap.module_registry.dashboard_modules().get("avatar")
        if isinstance(avatar, AvatarModule):
            avatar.set_wave_active(False)
        if self._hero:
            self._hero.set_speaking(False)
        if self._thoughts:
            self._thoughts.set_thought(f"Error: {message}")
        logger.error("Pipeline failure: %s", message)

    def closeEvent(self, event) -> None:
        if hasattr(self.scene, "_timer"):
            self.scene._timer.stop()
        self._waveform_timer.stop()
        self._bootstrap.shutdown()
        self._config.set("window_width", self.width())
        self._config.set("window_height", self.height())
        self._config.save()
        super().closeEvent(event)
