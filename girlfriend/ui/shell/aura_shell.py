"""AURA OS Intelligence dashboard shell."""

from __future__ import annotations

import logging
import shutil
import tempfile
import webbrowser
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import Qt, QRectF, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QGraphicsItem,
    QGraphicsProxyWidget,
    QGraphicsView,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from girlfriend.bootstrap.application import ApplicationBootstrap
from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import (
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    MessageReceived,
    ModuleStateChanged,
    OrchestrationModeChanged,
    PipelineTraceRecorded,
    SystemHealthAlert,
    TelemetryUpdated,
    utc_now,
)
from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge
from girlfriend.ui.modules.chat import ChatModule
from girlfriend.ui.modules.control_surface import ControlSurfaceModule
from girlfriend.ui.shell.aura.components import (
    AiThoughtsPanel,
    AuraCommandDeck,
    AuraPanel,
    AuraSidebar,
    AuraTopBar,
    MemoryCorePanel,
    MissionLogPanel,
)
from girlfriend.ui.shell.aura.dialogs.memory_view_all import MemoryViewAllDialog
from girlfriend.ui.shell.aura.dialogs.settings_dialog import SettingsDialog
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
from girlfriend.ui.themes.aura_tokens import AURA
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
        self._memory_panel: MemoryCorePanel | None = None

        win_w = self._config.get_int("window_width", DESIGN_W)
        win_h = self._config.get_int("window_height", DESIGN_H)
        if win_h > 0 and abs((win_w / win_h) - (DESIGN_W / DESIGN_H)) > 0.05:
            win_h = int(win_w * DESIGN_H / DESIGN_W)
        win_w, win_h = clamp_window_size_to_screen(win_w, win_h)
        self.setMinimumSize(1280, 720)
        self.resize(win_w, win_h)

        self._relay = _TtsRelay()
        self._bootstrap = ApplicationBootstrap.create(
            self._config,
            on_tts_start=self._relay.on_start,
            on_tts_done=self._relay.on_done,
        )
        self._bridge = EventUiBridge(self)
        self._wire_event_bus()
        QTimer.singleShot(2500, self._bootstrap.start_background_services)
        QTimer.singleShot(4000, self._check_llm_providers_once)

        self.set_title_bar_visible(True)
        self.set_content_margins(0, 0, 0, 0)
        self.menuBar().hide()
        self._title_label.hide()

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
            self._on_background_finished, Qt.ConnectionType.QueuedConnection
        )
        self._runner.signals.failed.connect(
            self._on_pipeline_failed, Qt.ConnectionType.QueuedConnection
        )

        theme_id = normalize_theme(self._config.get("theme", "aura"))
        self._config.set("theme", theme_id)
        self._theme = ThemeProvider(theme_id)
        self._theme.apply()
        self._theme.apply_to_widget(self.view)

        self._waveform_timer = QTimer(self)
        self._waveform_timer.timeout.connect(self._poll_speech_level)
        self._waveform_timer.start(33)

        self._mount_aura()
        self._wire_menu()

        voice_on = self._config.get_bool("voice_enabled", True)
        if voice_on:
            QTimer.singleShot(2000, self._deferred_voice_start)
        if self._command_deck:
            self._command_deck.set_voice_active(voice_on)

        QTimer.singleShot(0, self._sync_layout_and_view)

    @staticmethod
    def _lock_widget_to_rect(widget: QWidget, rect) -> None:
        w, h = max(1, int(rect.w)), max(1, int(rect.h))
        widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        widget.setMinimumSize(w, h)
        widget.setMaximumSize(w, h)
        widget.resize(w, h)
        widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    @staticmethod
    def _lock_proxy_to_rect(proxy: QGraphicsProxyWidget, rect) -> None:
        AuraShell._lock_widget_to_rect(proxy.widget(), rect) if proxy.widget() else None
        proxy.setPos(rect.x, rect.y)
        proxy.resize(max(1, int(rect.w)), max(1, int(rect.h)))

    @staticmethod
    def _configure_proxy(proxy: QGraphicsProxyWidget) -> None:
        proxy.setFlag(QGraphicsItem.GraphicsItemFlag.ItemClipsToShape, True)
        proxy.setFlag(QGraphicsItem.GraphicsItemFlag.ItemClipsChildrenToShape, True)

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
        self._lock_widget_to_rect(widget, rect)
        proxy = self.scene.addWidget(widget)
        self._configure_proxy(proxy)
        proxy.setPos(rect.x, rect.y)
        proxy.resize(max(1, int(rect.w)), max(1, int(rect.h)))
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

        self._hero = AuraHeroSection()
        self._relay.bind(
            lambda _t: self._hero.set_speaking(True) if self._hero else None,
            lambda _t: self._hero.set_speaking(False) if self._hero else None,
        )
        self._hero.pill_clicked.connect(self._command_prefill)
        self._hero.action_requested.connect(self._on_quick_action)
        hero_panel = AuraPanel("", border_color=AURA.primary)
        hero_panel.set_body_widget(self._hero)
        self._place_panel(hero_panel, spec.hero, slot="hero")

        self._metrics = AuraMetricsColumn()
        metrics_panel = AuraPanel("", border_color=AURA.secondary)
        metrics_panel.set_body_widget(self._metrics)
        self._place_panel(metrics_panel, spec.metrics_column, slot="metrics_column")

        self._memory_panel = MemoryCorePanel(self._bootstrap)
        mem_wrap = AuraPanel("", border_color=AURA.secondary)
        mem_wrap.set_body_widget(self._memory_panel)
        self._place_panel(mem_wrap, spec.bottom_memory, slot="bottom_memory")

        self._mission_log = MissionLogPanel()
        self._mission_log.subscribe(self._bridge)
        mission_wrap = AuraPanel("", border_color=AURA.primary)
        mission_wrap.set_body_widget(self._mission_log)
        self._place_panel(mission_wrap, spec.bottom_mission, slot="bottom_mission")

        self._thoughts = AiThoughtsPanel()
        self._thoughts.subscribe(self._bridge)
        thoughts_wrap = AuraPanel("", border_color=AURA.secondary)
        thoughts_wrap.set_body_widget(self._thoughts)
        self._place_panel(thoughts_wrap, spec.bottom_thoughts, slot="bottom_thoughts")

        self._health = SystemHealthDonutWidget()
        health_panel = AuraPanel("", border_color=AURA.secondary)
        health_panel.set_body_widget(self._health)
        self._place_panel(health_panel, spec.bottom_health, slot="bottom_health")

        self._command_deck = AuraCommandDeck()
        self._command_deck.send_requested.connect(self._enqueue_message)
        self._command_deck.voice_toggled.connect(self._on_voice_toggled)
        deck_panel = AuraPanel("", border_color=AURA.primary)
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

    def _hero_feedback(self, text: str, *, local_voice: bool = False) -> None:
        if self._hero:
            self._hero.set_response(text, local_voice=local_voice)

    def _command_prefill(self, text: str) -> None:
        if self._command_deck:
            self._command_deck.set_prefill(text)

    def _run_direct_command(self, phrase: str, *, fallback_message: str | None = None) -> bool:
        """Dispatch through CommandCenter without LLM when possible."""

        def _noop(_msg: str) -> None:
            pass

        result = self._bootstrap.orchestrator.commands.dispatch(phrase, _noop)
        if result.handled:
            self._hero_feedback(result.reply)
            if self._mission_log:
                self._mission_log.push(result.reply[:80])
            self._bootstrap.event_bus.publish(
                CommandExecuted(command_name=phrase[:48], status="success")
            )
            return True
        if fallback_message:
            self._enqueue_message(fallback_message)
        return False

    def _run_system_cleanup(self) -> None:
        removed = 0
        freed = 0
        for root in (Path(tempfile.gettempdir()), self._bootstrap.orchestrator.memory.db_path.parent / "cache"):
            if not root.is_dir():
                continue
            for path in root.iterdir():
                try:
                    if path.is_file() and path.suffix.lower() in {".tmp", ".log", ".cache"}:
                        size = path.stat().st_size
                        path.unlink()
                        removed += 1
                        freed += size
                    elif path.is_dir() and path.name.startswith("aura_"):
                        size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
                        shutil.rmtree(path, ignore_errors=True)
                        removed += 1
                        freed += size
                except OSError:
                    continue
        mb = freed / (1024 * 1024)
        msg = f"Cleanup complete — removed {removed} items ({mb:.1f} MB freed)."
        self._hero_feedback(msg)
        if self._mission_log:
            self._mission_log.push("System cleanup completed", "#00FF85")
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="system_cleanup", status="success")
        )

    def _on_quick_action(self, action_id: str) -> None:
        handlers = {
            "browser": self._open_browser,
            "files": self._open_files,
            "cleanup": self._run_system_cleanup,
            "apps": self._open_launch,
            "voice": self._focus_voice,
            "screenshot": lambda: self._run_direct_command("take a screenshot"),
        }
        handler = handlers.get(action_id)
        if handler:
            handler()

    def _flash_widget(self, widget: QWidget | None, duration_ms: int = 600) -> None:
        if widget is None:
            return
        widget.setStyleSheet("background: rgba(0,210,255,0.12); border-radius: 8px;")
        QTimer.singleShot(duration_ms, lambda: widget.setStyleSheet(""))

    def _on_nav_clicked(self, item_id: str) -> None:
        if item_id == "mission_control":
            self._hero_feedback("Dashboard overview — all systems nominal.")
            return
        if item_id == "ai_assistant":
            self._command_prefill("How can I help you today?")
            return
        if item_id == "chat_voice":
            self._focus_voice()
            return
        if item_id == "system_monitor":
            self._flash_widget(self._metrics)
            if self._mission_log:
                self._mission_log.push("Focused System Monitor", "#00D2FF")
            return
        if item_id == "performance_metrics":
            if self._metrics:
                self._metrics.flash()
            return
        if item_id == "memory_core":
            if self._memory_panel:
                self._memory_panel.flash()
            MemoryViewAllDialog(self._bootstrap, self).exec()
            return
        if item_id == "knowledge_content":
            MemoryViewAllDialog(self._bootstrap, self).exec()
            return
        if item_id == "automation":
            self._open_automation()
            return
        if item_id == "apps_data":
            self._open_launch()
            return
        if item_id == "settings":
            dlg = SettingsDialog(self._config, self, show_diagnostics=False)
            if dlg.exec():
                self._config.save()
            return
        if item_id == "configuration":
            dlg = SettingsDialog(self._config, self, show_diagnostics=True)
            if dlg.exec():
                self._config.save()
            self._show_diagnostics()
            return

    def _open_automation(self) -> None:
        registry = self._bootstrap.module_registry
        mod = registry.dashboard_modules().get("control_surface")
        if not isinstance(mod, ControlSurfaceModule):
            QMessageBox.information(self, "Automation", "Control surface module is not available.")
            return
        mod.attach_bootstrap(self._bootstrap)
        dlg = QDialog(self)
        dlg.setWindowTitle("Automation & Control")
        dlg.resize(420, 360)
        layout = QVBoxLayout(dlg)
        layout.addWidget(mod.create_widget(dlg))
        dlg.exec()

    def _open_browser(self) -> None:
        self._bootstrap.event_bus.publish(CommandExecuted(command_name="open_browser", status="success"))
        webbrowser.open("https://google.com")
        self._hero_feedback("Sure! Opening browser for you now..")
        if self._mission_log:
            self._mission_log.push("Opened web browser", "#00D2FF")

    def _open_files(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Organize")
        if not folder:
            return
        phrase = f"open folder {folder}"
        if not self._run_direct_command(phrase):
            self._enqueue_message(f"organize files in {folder}")
        if self._mission_log:
            self._mission_log.push(f"Opened folder {Path(folder).name}", "#FF9500")

    def _open_launch(self) -> None:
        dlg = ModuleRegistryDialog(self._bootstrap.module_registry, self)
        dlg.exec()
        if self._mission_log:
            self._mission_log.push("Opened Apps & Data registry", "#BD00FF")

    def _focus_voice(self) -> None:
        if self._command_deck:
            self._command_deck.set_prefill("")
            self._command_deck.setFocus()
        if not self._config.get_bool("voice_enabled", True):
            self._on_voice_toggled()

    def _on_voice_toggled(self) -> None:
        enabled = self._config.get_bool("voice_enabled", True)
        new_state = not enabled
        self._config.set("voice_enabled", new_state)
        if new_state:
            self._bootstrap.start_voice()
        else:
            self._bootstrap.stop_voice()
        if self._command_deck:
            self._command_deck.set_voice_active(new_state)

    def _poll_speech_level(self) -> None:
        speaker = self._bootstrap.orchestrator.voice.speaker
        level = speaker.output_level()
        if self._hero:
            self._hero.waveform.set_level(level)
        if self._command_deck:
            self._command_deck.set_level(level)

    def _sync_layout_and_view(self) -> None:
        # Fixed 1920×1080 scene; the view scales via fitInView — never compress slots from viewport size.
        spec = build_layout(DESIGN_W, DESIGN_H, compression=1.0)
        self._layout = spec
        for name, rect in iter_layout_regions(spec):
            self._apply_rect_to_proxy(name, rect)
        self._fit_scene_to_view()
        self._validate_proxy_bounds()

    def _validate_proxy_bounds(self) -> None:
        for slot, proxy in self._slot_proxies.items():
            geom = proxy.widget().geometry() if proxy.widget() else None
            pos = proxy.pos()
            if pos.x() + proxy.size().width() > DESIGN_W + 1 or pos.y() + proxy.size().height() > DESIGN_H + 1:
                logger.debug("AURA proxy %s may exceed canvas", slot)

    def _apply_rect_to_proxy(self, slot: str, rect) -> None:
        proxy = self._slot_proxies.get(slot)
        if proxy is None:
            return
        self._lock_proxy_to_rect(proxy, rect)

    def _fit_scene_to_view(self) -> None:
        self.scene.setSceneRect(_DESIGN_RECT)
        self.view.fit_design_canvas()
        self.scene.invalidate(_DESIGN_RECT)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_layout_and_view()

    def _wire_event_bus(self) -> None:
        bus = self._bootstrap.event_bus

        self._bridge.assistant_response.connect(
            self._on_assistant_response, Qt.ConnectionType.QueuedConnection
        )
        self._bridge.health_alert.connect(
            self._on_health_alert, Qt.ConnectionType.QueuedConnection
        )
        self._bridge.telemetry_updated.connect(
            self._on_telemetry_updated, Qt.ConnectionType.QueuedConnection
        )

        bus.subscribe(EmotionChanged, lambda ev: self._bridge.emotion_changed.emit(ev.new_emotion))
        bus.subscribe(AssistantResponseGenerated, lambda ev: self._bridge.assistant_response.emit(ev))
        bus.subscribe(TelemetryUpdated, lambda ev: self._bridge.telemetry_updated.emit(ev))
        bus.subscribe(SystemHealthAlert, lambda ev: self._bridge.health_alert.emit(ev))
        bus.subscribe(CommandExecuted, lambda ev: self._bridge.command_executed.emit(ev))
        bus.subscribe(PipelineTraceRecorded, lambda ev: self._bridge.pipeline_trace.emit(ev))
        bus.subscribe(ModuleStateChanged, lambda ev: self._bridge.module_state_changed.emit(ev))
        bus.subscribe(OrchestrationModeChanged, lambda ev: self._bridge.mode_changed.emit(ev.mode))
        bus.subscribe(MessageReceived, lambda ev: self._bridge.event_logged.emit(ev))
        bus.subscribe(AssistantResponseGenerated, lambda _ev: self._bridge.event_logged.emit(_ev))
        bus.subscribe(CommandExecuted, lambda _ev: self._bridge.event_logged.emit(_ev))
        self._bridge.event_logged.connect(self._on_notify, Qt.ConnectionType.QueuedConnection)
        bus.subscribe(
            MessageReceived,
            lambda ev: logger.debug("message_received chars=%d", len(ev.content or "")),
        )

    def _on_assistant_response(self, ev: AssistantResponseGenerated) -> None:
        meta = ev.router_metadata or {}
        latency = meta.get("latency_ms")
        if latency is not None:
            self._bootstrap.telemetry_store.set_api_latency_ms(float(latency))
        reply = (ev.response_text or "").strip()
        provider = (ev.router_provider or ev.source or "").strip()
        local_voice = provider == "offline_responder"
        if reply:
            display = reply if len(reply) <= 480 else reply[:477] + "…"
            self._hero_feedback(display, local_voice=local_voice)
        if self._memory_panel:
            self._memory_panel.refresh()
        if self._thoughts:
            summary = (meta.get("provider_summary") or "").strip()
            if local_voice:
                detail = summary or "Using companion knowledge base."
                self._thoughts.set_thought(f"💭 {detail}")
            else:
                self._thoughts.set_thought(f"Response delivered via {provider or 'LLM'}.")
        if self._top_bar:
            self._top_bar.set_provider_status(provider)

    def _on_health_alert(self, ev: SystemHealthAlert) -> None:
        if self._top_bar:
            self._top_bar.set_secure(ev.severity not in ("error", "critical"), ev.message)
        if self._health:
            self._health.set_alert(ev.message)

    def _deferred_voice_start(self) -> None:
        try:
            self._bootstrap.start_voice()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Deferred voice start failed: %s", exc)

    def _check_llm_providers_once(self) -> None:
        try:
            router = self._bootstrap.orchestrator.router
            probes = router.probe_providers(deep=False)
            any_ok = any(bool(v.get("ok")) for v in probes.values() if isinstance(v, dict))
            if any_ok:
                if self._top_bar:
                    self._top_bar.set_secure(True)
                return
            configured = any(
                bool(v.get("configured"))
                for v in probes.values()
                if isinstance(v, dict)
            )
            if self._top_bar:
                if configured:
                    self._top_bar.set_secure(
                        False,
                        "Cloud quota/limit — add GROQ_API_KEY or start Ollama",
                    )
                else:
                    self._top_bar.set_secure(
                        False,
                        "Add GROQ_API_KEY (free) or install Ollama",
                    )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Provider check skipped: %s", exc)

    def _on_background_finished(self, payload: object) -> None:
        if isinstance(payload, dict) and payload.get("kind") == "diagnostics":
            report = payload.get("report") or {}
            text = "\n".join(f"{k}: {v}" for k, v in report.items())
            QMessageBox.information(self, "Diagnostics", text[:8000])
            return
        self._on_pipeline_finished(payload)

    def _on_telemetry_updated(self, ev: TelemetryUpdated) -> None:
        snap = ev.snapshot
        if self._metrics:
            self._metrics.apply_telemetry(snap)
        if self._health:
            self._health.apply_telemetry(snap.cpu_pct, snap.memory_util_pct)
        if self._top_bar and snap.active_provider:
            self._top_bar.set_provider_status(snap.active_provider)

    def _on_notify(self, _ev: object) -> None:
        if self._top_bar:
            self._top_bar.increment_notifications()

    def _wire_menu(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("File")
        quit_act = file_menu.addAction("Quit")
        quit_act.triggered.connect(self.close)
        help_menu = bar.addMenu("Help")
        diag = help_menu.addAction("Run diagnostics…")
        diag.triggered.connect(self._show_diagnostics)

    def _show_diagnostics(self) -> None:
        self._runner.run(lambda: {"kind": "diagnostics", "report": self._bootstrap.diagnostics()})

    def _notify_breakpoint(self, bp: Breakpoint) -> None:
        for mod in self._bootstrap.module_registry.dashboard_modules().values():
            mod.on_layout_breakpoint(bp)

    def _enqueue_message(self, text: str) -> None:
        if self._bootstrap.orchestrator.voice.is_speaking():
            self._bootstrap.orchestrator.voice.stop_speaking()
        if self._hero:
            self._hero.set_processing("Thinking…")
        if self._thoughts:
            self._thoughts.set_thought(f"Processing: {text[:80]}…")
        self._runner.run(self._execute_pipeline, text)

    def _execute_pipeline(self, text: str) -> dict[str, Any]:
        self._bootstrap.process_message(text)
        return {"kind": "orchestrator", "user": text}

    def _on_pipeline_finished(self, _payload: object) -> None:
        if self._hero:
            self._hero.clear_processing()
        chat = self._bootstrap.module_registry.dashboard_modules().get("chat")
        if isinstance(chat, ChatModule):
            chat.set_thinking(False)

    def _on_pipeline_failed(self, message: str) -> None:
        if self._hero:
            self._hero.clear_processing()
            if self._bootstrap.orchestrator.voice.is_speaking():
                self._bootstrap.orchestrator.voice.stop_speaking()
            else:
                self._hero.set_speaking(False)
        if self._thoughts:
            self._thoughts.set_thought(f"Error: {message}")
        self._hero_feedback(f"Something went wrong: {message[:80]}")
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
