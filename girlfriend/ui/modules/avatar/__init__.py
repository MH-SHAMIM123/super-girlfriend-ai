"""Central avatar visualiser module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QVBoxLayout, QWidget
from PyQt6.QtGui import QColor

from girlfriend.domain.modes import Breakpoint
from girlfriend.ui.girlfriend_animation import GirlfriendAnimationWidget
from girlfriend.ui.modules.base import DashboardModule, GlassPanel
from girlfriend.ui.widgets import WaveformWidget

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class _TtsBridge(QObject):
    def __init__(self, avatar: GirlfriendAnimationWidget) -> None:
        super().__init__()
        self._avatar = avatar

    def on_start(self, text: str) -> None:
        self._avatar.begin_speaking(text)

    def on_done(self, text: str) -> None:
        self._avatar.end_speaking(text)


class AvatarModule:
    module_id = "avatar"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._avatar: Optional[GirlfriendAnimationWidget] = None
        self._wave: Optional[WaveformWidget] = None
        self._tts_bridge: Optional[_TtsBridge] = None

    def create_widget(self, parent: QWidget) -> QWidget:
        self._panel = GlassPanel("Central Visualiser", parent, object_name="AvatarGlass")
        self._avatar = GirlfriendAnimationWidget(self._panel.body)
        self._wave = WaveformWidget(self._panel.body)
        glow = QGraphicsDropShadowEffect(self._panel)
        glow.setBlurRadius(64)
        glow.setOffset(0, 10)
        glow.setColor(QColor(0, 229, 255, 140))
        self._panel.setGraphicsEffect(glow)
        layout = self._panel.body_layout
        layout.addWidget(self._avatar, 3)
        layout.addWidget(self._wave, 0)
        return self._panel

    def create_hero_widget(
        self,
        parent: QWidget | None,
        *,
        proxy_mode: bool = False,
    ) -> GirlfriendAnimationWidget:
        """Bare center avatar for holographic shell (no panel chrome)."""
        self._avatar = GirlfriendAnimationWidget(parent, transparent_background=proxy_mode)
        self._avatar.setStyleSheet("background: transparent;")
        self._avatar.setAutoFillBackground(False)
        if not proxy_mode:
            glow = QGraphicsDropShadowEffect(self._avatar)
            glow.setBlurRadius(48)
            glow.setOffset(0, 8)
            glow.setColor(QColor(255, 0, 255, 120))
            self._avatar.setGraphicsEffect(glow)
        return self._avatar

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        if self._avatar is None:
            return
        self._tts_bridge = _TtsBridge(self._avatar)
        bridge.emotion_changed.connect(self._avatar.set_emotion)
        bridge.assistant_response.connect(self._on_assistant)

    def _on_assistant(self, ev: object) -> None:
        if self._wave is not None:
            self._wave.set_active(False)

    def set_wave_active(self, active: bool) -> None:
        if self._wave is not None:
            self._wave.set_active(active)

    def tts_callbacks(self) -> tuple:
        if self._tts_bridge is None and self._avatar is not None:
            self._tts_bridge = _TtsBridge(self._avatar)
        if self._tts_bridge is None:
            return (lambda _t: None, lambda _t: None)
        return (self._tts_bridge.on_start, self._tts_bridge.on_done)

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        if self._wave is None:
            return
        self._wave.setVisible(bp != Breakpoint.NARROW)

    def shutdown(self) -> None:
        self._panel = None
        self._avatar = None
        self._wave = None


def register(registry) -> None:
    registry.register_dashboard_module(AvatarModule())
