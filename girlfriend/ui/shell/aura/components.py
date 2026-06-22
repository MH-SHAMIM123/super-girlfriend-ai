"""Reusable AURA dashboard widgets: panels, nav, command deck, intelligence row."""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Callable, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from girlfriend.ui.shell.aura.layout_spec import DESIGN_W
from girlfriend.ui.shell.holographic.components import NeonSpeechWaveformWidget, WireframeGlobe
from girlfriend.ui.themes.aura_tokens import AURA

if TYPE_CHECKING:
    from girlfriend.bootstrap.application import ApplicationBootstrap
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def _font(size: int = 12, bold: bool = False) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(AURA.font_body, size, weight)


class AuraPanel(QWidget):
    """Glass panel with rounded corners and neon border."""

    def __init__(
        self,
        title: str = "",
        parent: QWidget | None = None,
        border_color: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AuraPanel")
        self.title = title
        self.border_color = border_color or AURA.primary
        self._proxy_mode = False

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(AURA.space_md, 36 if title else AURA.space_md, AURA.space_md, AURA.space_md)
        self.main_layout.setSpacing(AURA.space_xs)

        if title:
            self.title_label = QLabel(title, self)
            self.title_label.setObjectName("PanelTitle")
            self.title_label.setFont(_font(11, True))
            self.title_label.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
            self.title_label.setGeometry(AURA.space_md, 10, 300, 22)

        self.body = QWidget(self)
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.body, 1)

    def set_proxy_mode(self, enabled: bool) -> None:
        self._proxy_mode = enabled

    def set_body_widget(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        r = float(AURA.radius_md)

        path = QPainterPath()
        path.addRoundedRect(0, 0, w, h, r, r)
        painter.fillPath(path, _color(AURA.bg_deep, 200))

        inner = QLinearGradient(0, 0, 0, h)
        inner.setColorAt(0.0, _color("#FFFFFF", 12))
        inner.setColorAt(1.0, _color("#000000", 40))
        painter.fillPath(path, inner)

        bc = _color(self.border_color, 80)
        painter.setPen(QPen(bc, 1.0))
        painter.drawPath(path)

        glow = _color(self.border_color, 35)
        painter.setPen(QPen(glow, 3.0))
        painter.drawPath(path)


class _HexLogoWidget(QWidget):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        size = min(self.width(), self.height()) * 0.38
        path = QPainterPath()
        for i in range(6):
            angle = math.radians(60 * i - 30)
            x = cx + size * math.cos(angle)
            y = cy + size * math.sin(angle)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        path.closeSubpath()
        painter.setPen(QPen(_color(AURA.primary, 200), 2.0))
        painter.setBrush(_color(AURA.primary, 40))
        painter.drawPath(path)


class AuraTopBar(QWidget):
    """Top navigation: logo, secure pill, clock, notifications, profile."""

    def __init__(self, bootstrap: "ApplicationBootstrap", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._bootstrap = bootstrap
        layout = QHBoxLayout(self)
        layout.setContentsMargins(AURA.space_lg, 8, AURA.space_lg, 8)
        layout.setSpacing(AURA.space_md)

        left = QHBoxLayout()
        logo = _HexLogoWidget(self)
        logo.setFixedSize(40, 40)
        left.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        title = QLabel("AURA", self)
        title.setFont(_font(16, True))
        title.setStyleSheet(f"color: {AURA.text_primary}; letter-spacing: 2px;")
        sub = QLabel("OS INTELLIGENCE SYSTEM", self)
        sub.setFont(_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted}; letter-spacing: 2px;")
        brand.addWidget(title)
        brand.addWidget(sub)
        left.addLayout(brand)
        left.addSpacing(AURA.space_lg)

        secure_box = QVBoxLayout()
        secure_box.setSpacing(0)
        self._secure = QLabel("🛡 System Secure", self)
        self._secure.setObjectName("AuraSecurePill")
        secure_sub = QLabel("All systems operational", self)
        secure_sub.setFont(_font(8))
        secure_sub.setStyleSheet(f"color: {AURA.success}; padding-left: 4px;")
        secure_box.addWidget(self._secure)
        secure_box.addWidget(secure_sub)
        left.addLayout(secure_box)
        layout.addLayout(left)

        layout.addStretch(1)
        self._clock = QLabel("", self)
        self._clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._clock.setFont(_font(13))
        self._clock.setStyleSheet(f"color: {AURA.text_primary};")
        layout.addWidget(self._clock)
        layout.addStretch(1)

        right = QHBoxLayout()
        right.setSpacing(AURA.space_md)
        self._notif = QLabel("🔔", self)
        self._notif.setStyleSheet(f"color: {AURA.secondary}; font-size: 16px;")
        self._badge = QLabel("3", self)
        self._badge.setStyleSheet(
            f"background: {AURA.secondary}; color: white; border-radius: 8px; "
            "padding: 1px 5px; font-size: 9px; font-weight: bold;"
        )
        notif_box = QHBoxLayout()
        notif_box.addWidget(self._notif)
        notif_box.addWidget(self._badge)
        right.addLayout(notif_box)

        profile = QVBoxLayout()
        profile.setSpacing(0)
        prof = bootstrap.orchestrator.memory.get_primary_profile()
        name = (prof.name if prof else None) or "Shamim"
        self._user = QLabel(name, self)
        self._user.setFont(_font(11, True))
        self._user.setStyleSheet(f"color: {AURA.text_primary};")
        self._role = QLabel("Administrator", self)
        self._role.setFont(_font(9))
        self._role.setStyleSheet(f"color: {AURA.text_muted};")
        profile.addWidget(self._user)
        profile.addWidget(self._role)
        right.addLayout(profile)
        layout.addLayout(right)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick_clock)
        self._timer.start(1000)
        self._tick_clock()

    def _tick_clock(self) -> None:
        now = datetime.now()
        self._clock.setText(now.strftime("%A, %d %B %Y  |  %I:%M %p"))

    def set_secure(self, ok: bool, detail: str = "") -> None:
        if ok:
            self._secure.setText("🛡 System Secure")
            self._secure.setStyleSheet(
                f"background: rgba(0,255,133,0.12); color: {AURA.success}; "
                "border: 1px solid rgba(0,255,133,0.35); border-radius: 20px; padding: 4px 14px;"
            )
        else:
            self._secure.setText(f"⚠ {detail or 'Alert'}")
            self._secure.setStyleSheet(
                f"background: rgba(255,51,102,0.12); color: {AURA.danger}; "
                "border: 1px solid rgba(255,51,102,0.35); border-radius: 20px; padding: 4px 14px;"
            )


class _NavItemButton(QPushButton):
    """Sidebar nav row with optional left active indicator."""

    def __init__(self, label: str, item_id: str, parent: QWidget | None = None) -> None:
        super().__init__(f"  {label}", parent)
        self.item_id = item_id
        self._active = item_id == "mission_control"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40)
        self._apply_style()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._apply_style()
        self.update()

    def _apply_style(self) -> None:
        self.setObjectName("AuraNavItemActive" if self._active else "AuraNavItem")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = 10.0
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), r, r)
        if self._active:
            grad = QLinearGradient(0, 0, self.width(), 0)
            grad.setColorAt(0.0, _color(AURA.primary, 55))
            grad.setColorAt(1.0, _color(AURA.primary, 12))
            painter.fillPath(path, grad)
            painter.fillRect(0, 6, 3, self.height() - 12, _color(AURA.primary, 230))
        painter.end()
        super().paintEvent(event)


class AuraSidebar(QWidget):
    """Left navigation sidebar with AI status orb."""

    nav_clicked = pyqtSignal(str)

    _ITEMS = (
        ("mission_control", "🎯 Mission Control"),
        ("ai_assistant", "💬 AI Assistant"),
        ("system_monitor", "📊 System Monitor"),
        ("memory_core", "🧠 Memory Core"),
        ("automation", "⚡ Automation"),
        ("apps_tools", "🔧 Apps & Tools"),
        ("files_data", "📁 Files & Data"),
        ("settings", "⚙ Settings"),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self._buttons: dict[str, _NavItemButton] = {}
        self._active_id = "mission_control"
        for item_id, label in self._ITEMS:
            btn = _NavItemButton(label, item_id, self)
            btn.clicked.connect(lambda _c=False, i=item_id: self._on_nav(i))
            layout.addWidget(btn)
            self._buttons[item_id] = btn

        layout.addStretch(1)

        status_panel = AuraPanel("AI Status: Active & Learning", self, border_color=AURA.primary)
        orb_host = QWidget(status_panel.body)
        orb_layout = QVBoxLayout(orb_host)
        orb_layout.setContentsMargins(0, 0, 0, 0)
        self._orb = _AiStatusOrb(orb_host)
        orb_layout.addWidget(self._orb, 0, Qt.AlignmentFlag.AlignCenter)
        status_panel.set_body_widget(orb_host)
        status_panel.setMinimumHeight(140)
        layout.addWidget(status_panel)

        upgrade = QPushButton("⭐ Upgrade to Pro", self)
        upgrade.setObjectName("AuraUpgradeButton")
        upgrade.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(upgrade)

    def _on_nav(self, item_id: str) -> None:
        self._active_id = item_id
        for nid, btn in self._buttons.items():
            btn.set_active(nid == item_id)
        self.nav_clicked.emit(item_id)


class _AiStatusOrb(QWidget):
    """Small rotating wireframe sphere."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(80, 80)
        self._angle = 0.0
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    def _tick(self) -> None:
        self._angle = (self._angle + 2.0) % 360.0
        self._pulse = (self._pulse + 0.08) % (2 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = 28.0 + 3.0 * math.sin(self._pulse)
        glow = _color(AURA.primary, int(60 + 40 * math.sin(self._pulse)))
        painter.setPen(QPen(glow, 1.5))
        for lat in range(-60, 61, 30):
            path = QPainterPath()
            first = True
            for lon in range(0, 361, 10):
                lat_r = math.radians(lat)
                lon_r = math.radians(lon + self._angle)
                x3 = r * math.cos(lat_r) * math.cos(lon_r)
                y3 = r * math.sin(lat_r)
                px = cx + x3
                py = cy - y3
                if first:
                    path.moveTo(px, py)
                    first = False
                else:
                    path.lineTo(px, py)
            painter.drawPath(path)


class AuraCommandDeck(QWidget):
    """Bottom command input with voice assistant widget."""

    send_requested = pyqtSignal(str)
    voice_toggled = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(AURA.space_md, 8, AURA.space_md, 8)
        layout.setSpacing(AURA.space_md)

        core = _HexLogoWidget(self)
        core.setFixedSize(36, 36)
        layout.addWidget(core)

        input_row = QHBoxLayout()
        self._input = QLineEdit(self)
        self._input.setObjectName("AuraCommandInput")
        self._input.setPlaceholderText("Type a command or ask anything…")
        self._input.returnPressed.connect(self._on_send)
        input_row.addWidget(self._input, 1)

        send = QPushButton("➤", self)
        send.setFixedSize(36, 36)
        send.setStyleSheet(
            f"background: {AURA.primary}; color: #05070A; border-radius: 18px; font-weight: bold;"
        )
        send.clicked.connect(self._on_send)
        input_row.addWidget(send)
        layout.addLayout(input_row, 1)

        voice_box = QVBoxLayout()
        voice_label = QLabel("Voice Assistant: Active", self)
        voice_label.setFont(_font(9))
        voice_label.setStyleSheet(f"color: {AURA.text_muted};")
        self._waveform = NeonSpeechWaveformWidget(self)
        self._waveform.setMaximumHeight(36)
        mic = QPushButton("🎙", self)
        mic.setFixedSize(40, 40)
        mic.setStyleSheet(
            f"background: rgba(0,210,255,0.15); border: 1px solid {AURA.primary}; border-radius: 20px;"
        )
        mic.clicked.connect(self.voice_toggled.emit)
        voice_row = QHBoxLayout()
        voice_row.addWidget(self._waveform, 1)
        voice_row.addWidget(mic)
        voice_box.addWidget(voice_label)
        voice_box.addLayout(voice_row)
        layout.addLayout(voice_box)

    def _on_send(self) -> None:
        text = self._input.text().strip()
        if text:
            self.send_requested.emit(text)
            self._input.clear()

    def set_prefill(self, text: str) -> None:
        self._input.setText(text)
        self._input.setFocus()

    def set_level(self, level: float) -> None:
        self._waveform.set_level(level)


class MemoryCorePanel(AuraPanel):
    """Recent memory entries from MemorySystem."""

    def __init__(self, bootstrap: "ApplicationBootstrap", parent: QWidget | None = None) -> None:
        super().__init__("AI Memory Core", parent, border_color=AURA.secondary)
        self._bootstrap = bootstrap
        self._list = QListWidget(self.body)
        self._list.setStyleSheet(
            f"background: transparent; border: none; color: {AURA.text_primary}; font-size: 11px;"
        )
        self.set_body_widget(self._list)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(5000)
        self._refresh()

    def _refresh(self) -> None:
        mem = self._bootstrap.orchestrator.memory
        rows = mem.recent_conversations(limit=6)
        self._list.clear()
        now = datetime.now(timezone.utc)
        for row in reversed(rows[-6:]):
            msg = (row.get("user_message") or "")[:60]
            ts = row.get("timestamp")
            rel = "recently"
            if ts:
                try:
                    if isinstance(ts, str):
                        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    else:
                        dt = ts
                    delta = now - dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else now - dt.astimezone(timezone.utc)
                    hours = int(delta.total_seconds() // 3600)
                    rel = f"{hours}h ago" if hours else "just now"
                except (ValueError, TypeError):
                    pass
            item = QListWidgetItem(f"💭 {msg}  —  {rel}")
            self._list.addItem(item)


class MissionLogPanel(AuraPanel):
    """Structured system activity log."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Mission Log", parent, border_color=AURA.primary)
        self._list = QListWidget(self.body)
        self._list.setStyleSheet(
            f"background: transparent; border: none; color: {AURA.text_primary}; font-size: 11px;"
        )
        self.set_body_widget(self._list)
        self.push_line("System: AuraShell initialized")

    def push_line(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._list.insertItem(0, QListWidgetItem(f"[{ts}] {text}"))
        while self._list.count() > 40:
            self._list.takeItem(self._list.count() - 1)

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.command_executed.connect(lambda ev: self.push_line(f"Command: {getattr(ev, 'command_name', ev)}"))
        bridge.event_logged.connect(lambda ev: self.push_line(getattr(ev, "summary", str(ev))[:80]))


class AiThoughtsPanel(AuraPanel):
    """Real-time reasoning engine display."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("AI Thoughts", parent, border_color=AURA.secondary)
        row = QHBoxLayout()
        self._brain = _BrainIcon(self)
        self._brain.setFixedSize(64, 64)
        self._text = QLabel("Analyzing context and preparing response…", self)
        self._text.setWordWrap(True)
        self._text.setFont(_font(11))
        self._text.setStyleSheet(f"color: {AURA.text_muted};")
        row.addWidget(self._brain)
        row.addWidget(self._text, 1)
        host = QWidget(self.body)
        host.setLayout(row)
        self.set_body_widget(host)

    def set_thought(self, text: str) -> None:
        self._text.setText(text)

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.pipeline_trace.connect(self._on_trace)
        bridge.assistant_response.connect(lambda _ev: self.set_thought("Response delivered."))

    def _on_trace(self, ev: object) -> None:
        stages = getattr(ev, "stages", None) or getattr(ev, "trace", None)
        if stages:
            self.set_thought(f"Pipeline: {' → '.join(str(s) for s in stages[-4:])}")
        else:
            self.set_thought(str(ev)[:120])


class _BrainIcon(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(80)

    def _tick(self) -> None:
        self._angle = (self._angle + 1.5) % 360.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        painter.translate(cx, cy)
        painter.rotate(self._angle * 0.3)
        painter.translate(-cx, -cy)
        for i in range(8):
            angle = math.radians(i * 45)
            x = cx + 20 * math.cos(angle)
            y = cy + 16 * math.sin(angle)
            painter.setPen(QPen(_color(AURA.secondary, 180), 1.5))
            painter.setBrush(_color(AURA.secondary, 60))
            painter.drawEllipse(int(x - 4), int(y - 4), 8, 8)
        painter.setPen(QPen(_color(AURA.secondary, 200), 2.0))
        painter.drawEllipse(int(cx - 18), int(cy - 14), 36, 28)
