"""Holographic canvas shell — absolute-position HUD on a full-window QGraphicsView."""

from __future__ import annotations

import logging
import webbrowser
from typing import Any, Optional

from PyQt6.QtCore import Qt, QRectF, QTimer
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFileDialog,
    QGraphicsProxyWidget,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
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
from girlfriend.ui.shell.frameless_window import FramelessMainWindow
from girlfriend.ui.shell.holographic.components import (
    BeveledButton,
    BeveledNeonPanel,
    CommandDeckGlassPanel,
    CpuRamTelemetryWidget,
    DataStreamWidget,
    DiagnosticsWidget,
    ModuleRegistryDialog,
    NetworkTelemetryWidget,
    TelemetryGlobeWidget,
)
from girlfriend.ui.shell.holographic.items import (
    HudHeaderFrameItem,
    LayoutDebugOverlayItem,
    RadarHudItem,
    ScanlineOverlayItem,
)
from girlfriend.ui.shell.holographic.layout_spec import (
    DESIGN_H,
    DESIGN_W,
    LayoutSpec,
    Z_BACKGROUND,
    Z_COMMAND_DECK,
    Z_HUD,
    Z_LAYOUT_DEBUG,
    Z_SCANLINE,
    iter_layout_regions,
)
from girlfriend.ui.shell.holographic.scene import HolographicScene
from girlfriend.ui.themes.theme_provider import ThemeProvider, normalize_theme
from girlfriend.utils.background_tasks import BackgroundTaskRunner
from girlfriend.utils.config_manager import ConfigManager
from girlfriend.utils.helpers import env_flag

logger = logging.getLogger(__name__)


class _TtsRelay:
    """Late-bound TTS callbacks for avatar module wiring."""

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


class HolographicShell(FramelessMainWindow):
    """Full-window holographic HUD with absolute canvas positioning."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title="Super Girlfriend — Mission Control Interface", parent=parent)
        self._config = config or ConfigManager()
        self._layout = LayoutSpec.default()
        self.hud_amber_mode = False
        self._radar_item: RadarHudItem | None = None
        self._data_stream: DataStreamWidget | None = None
        self._deck_glass: CommandDeckGlassPanel | None = None

        win_w = self._config.get_int("window_width", DESIGN_W)
        win_h = self._config.get_int("window_height", DESIGN_H)
        # Snap stored size toward 16:9 so fitInView letterboxing is predictable.
        if win_h > 0 and abs((win_w / win_h) - (DESIGN_W / DESIGN_H)) > 0.05:
            win_h = int(win_w * DESIGN_H / DESIGN_W)
        self.resize(max(win_w, 960), max(win_h, 540))

        self._relay = _TtsRelay()
        self._bootstrap = ApplicationBootstrap.create(
            self._config,
            on_tts_start=self._relay.on_start,
            on_tts_done=self._relay.on_done,
        )
        self._bridge = EventUiBridge(self)
        self._wire_event_bus()
        self._bootstrap.start_background_services()

        self._apply_edge_to_edge_chrome()

        self.scene = HolographicScene(self)
        self.view = QGraphicsView(self.scene, self)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.view.setStyleSheet("background: transparent; border: none;")
        self.view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.view.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.set_content_widget(self.view)

        self._runner = BackgroundTaskRunner(self)
        self._runner.signals.finished.connect(
            self._on_pipeline_finished, Qt.ConnectionType.QueuedConnection
        )
        self._runner.signals.failed.connect(
            self._on_pipeline_failed, Qt.ConnectionType.QueuedConnection
        )

        theme_id = normalize_theme(self._config.get("theme", "holographic"))
        self._config.set("theme", theme_id)
        self._theme = ThemeProvider(theme_id)
        self._theme.apply()
        self._theme.apply_to_widget(self)
        self._theme.apply_to_widget(self.view)

        self._mount_hud()
        self._wire_menu()
        self._refresh_scene()

        if self._config.get_bool("voice_enabled", True):
            self._bootstrap.start_voice()

        QTimer.singleShot(0, self._fit_scene_to_view)
        QTimer.singleShot(100, self._on_post_show_layout)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit_scene_to_view()
        self._refresh_scene()

    def _on_post_show_layout(self) -> None:
        """Re-fit scene and force all proxies visible after first paint."""
        self._fit_scene_to_view()
        self._refresh_scene()
        for item in self.scene.items():
            if isinstance(item, QGraphicsProxyWidget):
                item.setVisible(True)
                item.setOpacity(1.0)
                item.setEnabled(True)
                w = item.widget()
                if w is not None:
                    w.setVisible(True)
                    w.show()

    def _refresh_scene(self) -> None:
        """Force a full scene repaint after all proxies/items are mounted."""
        self.scene.setSceneRect(0, 0, DESIGN_W, DESIGN_H)
        self.scene.update(QRectF(0, 0, DESIGN_W, DESIGN_H))
        if self._radar_item is not None:
            self._radar_item.update()
        self.view.viewport().update()

    def _apply_edge_to_edge_chrome(self) -> None:
        self._title_bar.hide()
        self._content_layout.setContentsMargins(0, 0, 0, 0)

    def _fit_scene_to_view(self) -> None:
        viewport = self.view.viewport()
        if viewport.width() <= 0 or viewport.height() <= 0:
            return
        self.view.resetTransform()
        scene_rect = QRectF(0, 0, DESIGN_W, DESIGN_H)
        self.scene.setSceneRect(scene_rect)
        self.view.fitInView(scene_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.view.centerOn(DESIGN_W / 2.0, DESIGN_H / 2.0)
        self.scene.invalidate(scene_rect)
        self.view.viewport().update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_scene_to_view()

    def _place_widget(
        self,
        widget: QWidget,
        rect,
        *,
        z: float = Z_HUD,
    ) -> QGraphicsProxyWidget:
        widget.setVisible(True)
        widget.show()
        widget.raise_()
        widget.resize(max(1, int(rect.w)), max(1, int(rect.h)))
        widget.setMinimumSize(max(1, int(rect.w)), max(1, int(rect.h)))
        proxy = self.scene.addWidget(widget)
        proxy.setPos(rect.x, rect.y)
        proxy.setZValue(z)
        proxy.setVisible(True)
        proxy.setOpacity(1.0)
        proxy.setEnabled(True)
        return proxy

    def _place_item(self, item, rect, *, z: float = Z_HUD) -> None:
        item.setPos(rect.x, rect.y)
        item.setZValue(z)
        item.setVisible(True)
        item.setOpacity(1.0)
        self.scene.addItem(item)

    def _place_neon_panel(self, panel: BeveledNeonPanel, rect, *, z: float = Z_HUD) -> QGraphicsProxyWidget:
        panel.set_proxy_mode(True)
        panel.resize(int(rect.w), int(rect.h))
        return self._place_widget(panel, rect, z=z)

    def _mount_hud(self) -> None:
        registry = self._bootstrap.module_registry
        self._notify_breakpoint(Breakpoint.WIDE)

        spec = self._layout
        header = spec.header

        header_frame = HudHeaderFrameItem(DESIGN_W, 130)
        header_frame.setZValue(Z_BACKGROUND)
        self.scene.addItem(header_frame)

        self._deck_glass = CommandDeckGlassPanel(border_color=QColor("#00F3FF"))
        self._deck_glass.resize(int(spec.command_deck_base.w), int(spec.command_deck_base.h))
        self._place_widget(self._deck_glass, spec.command_deck_base, z=Z_COMMAND_DECK)

        lbl_adv = QLabel("ADVANCED CONTROL INTERFACE")
        lbl_adv.setFont(QFont("Orbitron", 10, QFont.Weight.Bold))
        lbl_adv.setStyleSheet("color: #7a8499; letter-spacing: 3px; background: transparent;")
        lbl_adv.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_adv.resize(int(header.w), 22)
        self._place_widget(lbl_adv, type(spec.header)(header.x, header.y, header.w, 22), z=Z_HUD)

        lbl_sg = QLabel("SUPER GIRLFRIEND")
        lbl_sg.setFont(QFont("Orbitron", 32, QFont.Weight.Bold))
        lbl_sg.setStyleSheet("color: #FF00FF; letter-spacing: 5px; background: transparent;")
        lbl_sg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_sg.resize(int(header.w), 52)
        self._place_widget(
            lbl_sg,
            type(spec.header)(header.x, header.y + 22, header.w, 52),
            z=Z_HUD,
        )

        lbl_mci = QLabel("MISSION CONTROL INTERFACE")
        lbl_mci.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
        lbl_mci.setStyleSheet("color: #00F3FF; letter-spacing: 3px; background: transparent;")
        lbl_mci.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_mci.resize(int(header.w), 22)
        self._place_widget(
            lbl_mci,
            type(spec.header)(header.x, header.y + 74, header.w, 22),
            z=Z_HUD,
        )

        chat_module = registry.dashboard_modules().get("chat")
        if chat_module is not None:
            chat_module.set_send_handler(self._enqueue_message)
            chat_container = QWidget()
            chat_container.setStyleSheet("background: transparent;")
            chat_widget = chat_module.create_widget(chat_container)
            chat_panel = BeveledNeonPanel("CHAT", border_color=QColor("#00F3FF"))
            chat_panel.set_body_widget(chat_widget)
            self._place_neon_panel(chat_panel, spec.chat, z=Z_HUD)

        self._data_stream = DataStreamWidget()
        stream_panel = BeveledNeonPanel("DATA STREAM", border_color=QColor("#00FF66"))
        stream_panel.set_body_widget(self._data_stream)
        self._place_neon_panel(stream_panel, spec.data_stream, z=Z_HUD)
        self._data_stream.subscribe(self._bridge)
        for entry in self._bootstrap.event_tap.recent(12):
            self._data_stream.push_line(f"EventBus: {entry.event_type}")

        avatar_module = registry.dashboard_modules().get("avatar")
        if isinstance(avatar_module, AvatarModule):
            self._relay.bind(*avatar_module.tts_callbacks())
            hero = avatar_module.create_hero_widget(None)
            hero.resize(int(spec.avatar.w), int(spec.avatar.h))
            self._place_widget(hero, spec.avatar, z=Z_HUD)

        globe_panel = BeveledNeonPanel("TELEMETRY GLOBE", border_color=QColor("#00F3FF"))
        globe_widget = TelemetryGlobeWidget(globe_panel)
        globe_panel.set_body_widget(globe_widget)
        self._place_neon_panel(globe_panel, spec.telemetry_globe, z=Z_HUD)

        sys_panel = BeveledNeonPanel("SYSTEM STATUS", border_color=QColor("#00F3FF"))
        self.sys_telemetry = CpuRamTelemetryWidget(sys_panel)
        sys_panel.set_body_widget(self.sys_telemetry)
        self._place_neon_panel(sys_panel, spec.system_status, z=Z_HUD)

        net_panel = BeveledNeonPanel("NETWORK ACTIVITY", border_color=QColor("#FF00FF"))
        self.net_telemetry = NetworkTelemetryWidget(net_panel)
        net_panel.set_body_widget(self.net_telemetry)
        self._place_neon_panel(net_panel, spec.network, z=Z_HUD)

        diag_panel = BeveledNeonPanel("DIAGNOSTICS", border_color=QColor("#00F3FF"))
        self.diag_telemetry = DiagnosticsWidget(diag_panel)
        diag_panel.set_body_widget(self.diag_telemetry)
        self._place_neon_panel(diag_panel, spec.diagnostics, z=Z_HUD)

        self._add_command_deck()
        self._add_footer_bar()

        self._radar_item = RadarHudItem(spec.radar.w, spec.radar.h)
        self._place_item(self._radar_item, spec.radar, z=Z_HUD)

        scanline = ScanlineOverlayItem(DESIGN_W, DESIGN_H)
        scanline.setZValue(Z_SCANLINE)
        self.scene.addItem(scanline)

        if env_flag("SGF_DEBUG"):
            for name, rect in iter_layout_regions(spec):
                logger.info(
                    "Layout slot %s: x=%.0f y=%.0f w=%.0f h=%.0f",
                    name,
                    rect.x,
                    rect.y,
                    rect.w,
                    rect.h,
                )
            debug_overlay = LayoutDebugOverlayItem(spec)
            debug_overlay.setZValue(Z_LAYOUT_DEBUG)
            self.scene.addItem(debug_overlay)

        for mod in registry.dashboard_modules().values():
            mod.subscribe(self._bootstrap.event_bus, self._bridge)

    def _add_command_deck(self) -> None:
        row1_actions = (
            ("⌂ Home Control", self._on_home_clicked, QColor("#00F3FF")),
            ("🚀 Launch Apps", self._on_launch_clicked, QColor("#00F3FF")),
            ("⚙ System Settings", self._on_settings_clicked, QColor("#FF00FF")),
        )
        for rect, (label, handler, color) in zip(self._layout.command_row1, row1_actions):
            btn = BeveledButton(label, accent_color=color)
            btn.clicked.connect(handler)
            self._place_widget(btn, rect, z=Z_COMMAND_DECK)

        row2_actions = (
            ("🌐 Open Browser", self._on_browser_clicked, QColor("#00F3FF")),
            ("🎵 Play Music", self._on_music_clicked, QColor("#FF00FF")),
            ("📁 Organize Files", self._on_files_clicked, QColor("#00F3FF")),
        )
        for rect, (label, handler, color) in zip(self._layout.command_row2, row2_actions):
            btn = BeveledButton(label, accent_color=color)
            btn.clicked.connect(handler)
            self._place_widget(btn, rect, z=Z_COMMAND_DECK)

    def _add_footer_bar(self) -> None:
        footer = QWidget()
        footer.setStyleSheet("background: transparent;")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(16)

        self.btn_hud = BeveledButton("📊 HUD Mode", accent_color=QColor("#00F3FF"))
        self.btn_hud.clicked.connect(self._on_hud_mode_toggled)
        footer_layout.addWidget(self.btn_hud)

        voice_on = self._config.get_bool("voice_enabled", True)
        self.btn_voice = BeveledButton(
            "🎙 Voice Assist: On" if voice_on else "🎙 Voice Assist: Off",
            accent_color=QColor("#00F3FF"),
        )
        self.btn_voice.clicked.connect(self._on_voice_clicked)
        footer_layout.addWidget(self.btn_voice)

        self.btn_power = BeveledButton("⏻ Power", accent_color=QColor("#FF00FF"))
        self.btn_power.clicked.connect(self.close)
        footer_layout.addWidget(self.btn_power)

        footer.resize(int(self._layout.footer.w), int(self._layout.footer.h))
        self._place_widget(footer, self._layout.footer, z=Z_COMMAND_DECK)

    def _on_home_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="toggle_smart_home", status="success")
        )
        QMessageBox.information(
            self, "Smart Home", "Smart Home commands integrated directly to AI chat processor."
        )

    def _on_launch_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="launch_apps", status="success")
        )
        dlg = ModuleRegistryDialog(self._bootstrap.module_registry, self)
        dlg.exec()

    def _on_settings_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="system_settings", status="success")
        )
        self._show_diagnostics()

    def _on_browser_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="open_browser", status="success")
        )
        webbrowser.open("https://google.com")

    def _on_music_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="play_music", status="success")
        )
        webbrowser.open("https://music.youtube.com")

    def _on_files_clicked(self) -> None:
        self._bootstrap.event_bus.publish(
            CommandExecuted(command_name="organize_files", status="success")
        )
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Organize")
        if folder:
            QMessageBox.information(
                self,
                "File Organizer",
                f"Successfully parsed files under: {folder}\nTelemetry stored.",
            )

    def _on_hud_mode_toggled(self) -> None:
        self.hud_amber_mode = not self.hud_amber_mode
        if self.hud_amber_mode:
            color_a = QColor("#FFaa00")
            color_b = QColor("#00FF66")
        else:
            color_a = QColor("#00F3FF")
            color_b = QColor("#FF00FF")

        for item in self.scene.items():
            if not isinstance(item, QGraphicsProxyWidget):
                continue
            w = item.widget()
            if isinstance(w, BeveledNeonPanel):
                if w.border_color.name().upper() in ("#00F3FF", "#FFAA00"):
                    w.border_color = color_a
                else:
                    w.border_color = color_b
                if not w._proxy_mode:
                    w.glow.setColor(w.border_color)
                w.update()
            elif isinstance(w, CommandDeckGlassPanel):
                w.border_color = color_a
                w.update()
            elif isinstance(w, BeveledButton):
                if w.accent_color.name().upper() in ("#00F3FF", "#FFAA00"):
                    w.accent_color = color_a
                else:
                    w.accent_color = color_b
                w.update()
            elif isinstance(w, QWidget):
                for btn in w.findChildren(BeveledButton):
                    if btn.accent_color.name().upper() in ("#00F3FF", "#FFAA00"):
                        btn.accent_color = color_a
                    else:
                        btn.accent_color = color_b
                    btn.update()
        self.scene.update()

    def _on_voice_clicked(self) -> None:
        enabled = self._config.get_bool("voice_enabled", True)
        new_state = not enabled
        self._config.set("voice_enabled", new_state)
        if new_state:
            self._bootstrap.start_voice()
            self.btn_voice.setText("🎙 Voice Assist: On")
        else:
            self._bootstrap.stop_voice()
            self.btn_voice.setText("🎙 Voice Assist: Off")

    def _notify_breakpoint(self, bp: Breakpoint) -> None:
        for mod in self._bootstrap.module_registry.dashboard_modules().values():
            mod.on_layout_breakpoint(bp)

    def _wire_event_bus(self) -> None:
        bus = self._bootstrap.event_bus

        def _assistant(ev: AssistantResponseGenerated) -> None:
            self._bridge.assistant_response.emit(ev)
            meta = ev.router_metadata or {}
            latency = meta.get("latency_ms")
            if latency is not None:
                self._bootstrap.telemetry_store.set_api_latency_ms(float(latency))

        def _telemetry(ev: TelemetryUpdated) -> None:
            self._bridge.telemetry_updated.emit(ev)
            if self._data_stream is not None and "cpu_pct" in ev.changed_fields:
                self._data_stream.push_line(
                    f"Telemetry: CPU at {int(ev.snapshot.cpu_pct)}%"
                )

        bus.subscribe(EmotionChanged, lambda ev: self._bridge.emotion_changed.emit(ev.new_emotion))
        bus.subscribe(AssistantResponseGenerated, _assistant)
        bus.subscribe(TelemetryUpdated, _telemetry)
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
        quit_act = file_menu.addAction("Quit")
        quit_act.triggered.connect(self.close)
        help_menu = bar.addMenu("Help")
        diag = help_menu.addAction("Run diagnostics…")
        diag.triggered.connect(self._show_diagnostics)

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
        if hasattr(self.scene, "_timer"):
            self.scene._timer.stop()
        self._bootstrap.shutdown()
        self._config.save()
        super().closeEvent(event)
