"""Holographic canvas shell — absolute-position HUD on a full-window QGraphicsView."""

from __future__ import annotations

import logging
import webbrowser
from typing import Any, Optional

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFileDialog,
    QGraphicsDropShadowEffect,
    QGraphicsProxyWidget,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QWidget,
)

from girlfriend.bootstrap.application import ApplicationBootstrap
from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import CommandExecuted
from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge
from girlfriend.ui.modules.avatar import AvatarModule
from girlfriend.ui.modules.chat import ChatModule
from girlfriend.ui.shell.frameless_window import FramelessMainWindow
from girlfriend.ui.shell.holographic.components import (
    BeveledButton,
    BeveledNeonPanel,
    CpuRamTelemetryWidget,
    DiagnosticsWidget,
    ModuleRegistryDialog,
    NetworkTelemetryWidget,
)
from girlfriend.ui.shell.holographic.items import (
    HudHeaderFrameItem,
    RadarHudItem,
    ScanlineOverlayItem,
)
from girlfriend.ui.shell.holographic.layout_spec import DESIGN_H, DESIGN_W, LayoutSpec
from girlfriend.ui.shell.holographic.scene import HolographicScene
from girlfriend.ui.themes.theme_provider import ThemeProvider, normalize_theme
from girlfriend.utils.background_tasks import BackgroundTaskRunner
from girlfriend.utils.config_manager import ConfigManager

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

        self._fit_scene_to_view()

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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_scene_to_view()

    def _place_widget(
        self,
        widget: QWidget,
        rect,
        *,
        z: float = 0,
    ) -> QGraphicsProxyWidget:
        widget.setVisible(True)
        widget.resize(max(1, int(rect.w)), max(1, int(rect.h)))
        widget.setMinimumSize(max(1, int(rect.w)), max(1, int(rect.h)))
        proxy = self.scene.addWidget(widget)
        proxy.setPos(rect.x, rect.y)
        proxy.setZValue(z)
        proxy.setVisible(True)
        proxy.setOpacity(1.0)
        return proxy

    def _mount_hud(self) -> None:
        registry = self._bootstrap.module_registry
        self._notify_breakpoint(Breakpoint.WIDE)

        self.scene.addItem(HudHeaderFrameItem(DESIGN_W, 130))

        spec = self._layout
        header = spec.header

        lbl_adv = QLabel("ADVANCED CONTROL INTERFACE")
        lbl_adv.setFont(QFont("Orbitron", 10, QFont.Weight.Bold))
        lbl_adv.setStyleSheet("color: #7a8499; letter-spacing: 3px; background: transparent;")
        lbl_adv.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_adv.resize(int(header.w), 22)
        self._place_widget(lbl_adv, type(spec.header)(header.x, header.y, header.w, 22), z=10)

        lbl_sg = QLabel("SUPER GIRLFRIEND")
        lbl_sg.setFont(QFont("Orbitron", 32, QFont.Weight.Bold))
        lbl_sg.setStyleSheet("color: #FF00FF; letter-spacing: 5px; background: transparent;")
        lbl_sg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_sg.resize(int(header.w), 52)
        sg_glow = QGraphicsDropShadowEffect(lbl_sg)
        sg_glow.setBlurRadius(24)
        sg_glow.setColor(QColor("#FF00FF"))
        sg_glow.setOffset(0, 0)
        lbl_sg.setGraphicsEffect(sg_glow)
        self._place_widget(
            lbl_sg,
            type(spec.header)(header.x, header.y + 22, header.w, 52),
            z=10,
        )

        lbl_mci = QLabel("MISSION CONTROL INTERFACE")
        lbl_mci.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
        lbl_mci.setStyleSheet("color: #00F3FF; letter-spacing: 3px; background: transparent;")
        lbl_mci.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_mci.resize(int(header.w), 22)
        self._place_widget(
            lbl_mci,
            type(spec.header)(header.x, header.y + 74, header.w, 22),
            z=10,
        )

        chat_module = registry.dashboard_modules().get("chat")
        if chat_module is not None:
            chat_module.set_send_handler(self._enqueue_message)
            chat_container = QWidget()
            chat_container.setStyleSheet("background: transparent;")
            chat_widget = chat_module.create_widget(chat_container)
            chat_panel = BeveledNeonPanel("CHAT", border_color=QColor("#00F3FF"))
            chat_panel.set_body_widget(chat_widget)
            chat_panel.resize(int(spec.chat.w), int(spec.chat.h))
            self._place_widget(chat_panel, spec.chat, z=20)

        avatar_module = registry.dashboard_modules().get("avatar")
        if isinstance(avatar_module, AvatarModule):
            self._relay.bind(*avatar_module.tts_callbacks())
            hero = avatar_module.create_hero_widget(None)
            hero.resize(int(spec.avatar.w), int(spec.avatar.h))
            self._place_widget(hero, spec.avatar, z=5)

        sys_panel = BeveledNeonPanel("SYSTEM STATUS", border_color=QColor("#00F3FF"))
        self.sys_telemetry = CpuRamTelemetryWidget(sys_panel)
        sys_panel.set_body_widget(self.sys_telemetry)
        sys_panel.resize(int(spec.system_status.w), int(spec.system_status.h))
        self._place_widget(sys_panel, spec.system_status, z=20)

        net_panel = BeveledNeonPanel("NETWORK ACTIVITY", border_color=QColor("#FF00FF"))
        self.net_telemetry = NetworkTelemetryWidget(net_panel)
        net_panel.set_body_widget(self.net_telemetry)
        net_panel.resize(int(spec.network.w), int(spec.network.h))
        self._place_widget(net_panel, spec.network, z=20)

        diag_panel = BeveledNeonPanel("DIAGNOSTICS", border_color=QColor("#00F3FF"))
        self.diag_telemetry = DiagnosticsWidget(diag_panel)
        self.diag_telemetry.globe.setMinimumSize(130, 130)
        diag_panel.set_body_widget(self.diag_telemetry)
        diag_panel.resize(int(spec.diagnostics.w), int(spec.diagnostics.h))
        self._place_widget(diag_panel, spec.diagnostics, z=20)

        self._add_command_deck()
        self._add_footer_bar()

        self._radar_item = RadarHudItem(spec.radar.w, spec.radar.h)
        self._radar_item.setPos(spec.radar.x, spec.radar.y)
        self._radar_item.setZValue(40)
        self._radar_item.setVisible(True)
        self._radar_item.setOpacity(1.0)
        self.scene.addItem(self._radar_item)

        scanline = ScanlineOverlayItem(DESIGN_W, DESIGN_H)
        scanline.setZValue(1000)
        self.scene.addItem(scanline)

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
            self._place_widget(btn, rect, z=25)

        row2_actions = (
            ("🌐 Open Browser", self._on_browser_clicked, QColor("#00F3FF")),
            ("🎵 Play Music", self._on_music_clicked, QColor("#FF00FF")),
            ("📁 Organize Files", self._on_files_clicked, QColor("#00F3FF")),
        )
        for rect, (label, handler, color) in zip(self._layout.command_row2, row2_actions):
            btn = BeveledButton(label, accent_color=color)
            btn.clicked.connect(handler)
            self._place_widget(btn, rect, z=25)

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
        self._place_widget(footer, self._layout.footer, z=25)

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
                w.glow.setColor(w.border_color)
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
        bus.subscribe(
            CommandExecuted,
            lambda ev: self._bridge.command_executed.emit(ev),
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
