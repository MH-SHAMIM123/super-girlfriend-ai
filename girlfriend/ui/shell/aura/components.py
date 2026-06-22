"""Reusable AURA dashboard widgets: panels, nav, command deck, intelligence row."""

from __future__ import annotations

import math
from datetime import datetime
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from girlfriend.services.events import CommandExecuted, PipelineTraceRecorded
from girlfriend.ui.shell.aura.helpers import format_pipeline_thought, relative_time
from girlfriend.ui.shell.aura.visual_fx import apply_cyan_glow, apply_heading_glow, body_font, heading_font, paint_glass_panel
from girlfriend.ui.shell.aura.widgets.row_widgets import ChatTurnWidget, MissionRowWidget, PanelHeaderWidget
from girlfriend.ui.shell.holographic.components import NeonSpeechWaveformWidget
from girlfriend.ui.shell.holographic.premium_widgets import EnhancedWireframeGlobe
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
    return heading_font(size, bold=bold) if bold else body_font(size)


class AuraPanel(QWidget):
    def __init__(self, title: str = "", parent: QWidget | None = None, border_color: str | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AuraPanel")
        self.border_color = border_color or AURA.primary
        self._proxy_mode = False
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(12, 12, 12, 12)
        self.main_layout.setSpacing(AURA.space_xs)
        self.body = QWidget(self)
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.body, 1)

        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setBlurRadius(18)
        self._glow.setColor(_color(self.border_color, 100))
        self._glow.setOffset(0, 0)
        self.setGraphicsEffect(self._glow)

    def set_proxy_mode(self, enabled: bool) -> None:
        self._proxy_mode = enabled
        self.setGraphicsEffect(None if enabled else self._glow)

    def set_body_widget(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_glass_panel(
            painter,
            float(self.width()),
            float(self.height()),
            self.border_color,
            radius=float(AURA.radius_md),
        )


class _HexLogoWidget(QWidget):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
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
        painter.setBrush(_color(AURA.primary, 50))
        painter.drawPath(path)


class AuraTopBar(QWidget):
    def __init__(self, bootstrap: "ApplicationBootstrap", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._event_count = 1
        layout = QHBoxLayout(self)
        layout.setContentsMargins(AURA.space_lg, 4, AURA.space_lg, 4)
        layout.setSpacing(20)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(6)
        orb = EnhancedWireframeGlobe(self)
        orb.setFixedSize(32, 32)
        brand_title = QLabel("AURA", self)
        brand_title.setFont(heading_font(11, bold=True))
        brand_title.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        logo_row.addWidget(orb)
        logo_row.addWidget(brand_title)
        layout.addLayout(logo_row)

        layout.addSpacing(12)
        self._secure = QLabel("🛡 System Secure", self)
        self._secure.setObjectName("AuraSecurePill")
        layout.addWidget(self._secure)
        self._provider = QLabel("● Companion", self)
        self._provider.setObjectName("AuraProviderPill")
        self._provider.setFont(_font(9))
        self._provider.setStyleSheet(f"color: {AURA.primary}; background: transparent;")
        layout.addWidget(self._provider)
        layout.addStretch(2)

        clock_col = QVBoxLayout()
        clock_col.setSpacing(0)
        self._date = QLabel("", self)
        self._date.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._date.setFont(_font(10))
        self._date.setStyleSheet(f"color: {AURA.text_muted};")
        self._time = QLabel("", self)
        self._time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._time.setFont(heading_font(16))
        self._time.setStyleSheet(f"color: {AURA.text_primary};")
        apply_cyan_glow(self._time, blur=16, alpha=120)
        clock_col.addWidget(self._date)
        clock_col.addWidget(self._time)
        layout.addLayout(clock_col)
        layout.addStretch(2)

        self._badge = QLabel("1", self)
        self._badge.setStyleSheet(
            f"background: {AURA.secondary}; color: white; border-radius: 8px; "
            "padding: 1px 6px; font-size: 9px; font-weight: bold;"
        )
        layout.addWidget(QLabel("🔔", self))
        layout.addWidget(self._badge)

        prof = bootstrap.orchestrator.memory.get_primary_profile()
        name = (prof.name if prof else None) or "Shamim"
        avatar = QLabel("S", self)
        avatar.setFixedSize(32, 32)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet(
            f"background: {AURA.secondary}; color: white; border-radius: 16px; font-weight: bold;"
        )
        profile = QVBoxLayout()
        profile.setSpacing(0)
        self._user = QLabel(name, self)
        self._user.setFont(_font(11, True))
        self._role = QLabel("Administrator", self)
        self._role.setFont(_font(8))
        self._role.setStyleSheet(f"color: {AURA.text_muted};")
        profile.addWidget(self._user)
        profile.addWidget(self._role)
        prof_row = QHBoxLayout()
        prof_row.addWidget(avatar)
        prof_row.addLayout(profile)
        layout.addLayout(prof_row)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick_clock)
        self._timer.start(1000)
        self._tick_clock()

    def _tick_clock(self) -> None:
        now = datetime.now()
        self._date.setText(now.strftime("%d %B %Y"))
        self._time.setText(now.strftime("%I:%M %p"))

    def increment_notifications(self) -> None:
        self._event_count += 1
        self._badge.setText(str(min(99, self._event_count)))

    def set_secure(self, ok: bool, detail: str = "") -> None:
        if ok:
            self._secure.setText("🛡 System Secure")
        else:
            self._secure.setText(f"⚠ {detail or 'Alert'}")

    def set_provider_status(self, provider: str) -> None:
        label = (provider or "").strip().lower()
        if not label or label in {"offline_responder", "unknown"}:
            self._provider.setText("● Local voice")
            self._provider.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")
        elif label.startswith("ollama"):
            self._provider.setText("● Ollama")
            self._provider.setStyleSheet(f"color: {AURA.action_cleanup}; background: transparent;")
        elif label.startswith("groq"):
            self._provider.setText("● Groq")
            self._provider.setStyleSheet(f"color: {AURA.metric_cpu}; background: transparent;")
        elif label.startswith("gemini"):
            self._provider.setText("● Gemini")
            self._provider.setStyleSheet(f"color: {AURA.primary}; background: transparent;")
        elif label.startswith("openai"):
            self._provider.setText("● OpenAI")
            self._provider.setStyleSheet(f"color: {AURA.metric_gpu}; background: transparent;")
        elif label.startswith("claude"):
            self._provider.setText("● Claude")
            self._provider.setStyleSheet(f"color: {AURA.metric_ram}; background: transparent;")
        else:
            self._provider.setText(f"● {label.title()}")
            self._provider.setStyleSheet(f"color: {AURA.primary}; background: transparent;")


class _NavItemButton(QPushButton):
    _ICONS = {
        "mission_control": "⊞",
        "ai_assistant": "🤖",
        "chat_voice": "💬",
        "system_monitor": "📊",
        "performance_metrics": "📈",
        "knowledge_content": "📚",
        "memory_core": "🧠",
        "automation": "⚙",
        "apps_data": "📁",
        "settings": "🔧",
        "configuration": "🛠",
    }

    def __init__(
        self,
        label: str,
        item_id: str,
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.item_id = item_id
        self._label_text = label
        self._subtitle = subtitle
        self._active = item_id == "ai_assistant"
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40 if not subtitle else 46)
        self.setObjectName("AuraNavItemActive" if self._active else "AuraNavItem")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 4, 8, 4)
        outer.setSpacing(8)
        icon = QLabel(self._ICONS.get(item_id, "◆"), self)
        icon.setFixedSize(24, 24)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(
            f"background: rgba(0,255,255,0.08); color: {AURA.primary}; "
            f"border-radius: 8px; font-size: 14px;"
        )
        outer.addWidget(icon)
        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        self._title = QLabel(label, self)
        self._title.setFont(body_font(9, semibold=self._active))
        self._title.setStyleSheet(
            f"color: {AURA.primary if self._active else AURA.text_primary}; background: transparent;"
        )
        self._title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._title.setMinimumWidth(0)
        text_col.addWidget(self._title)
        if subtitle:
            sub = QLabel(subtitle, self)
            sub.setFont(body_font(7))
            sub.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
            text_col.addWidget(sub)
        outer.addLayout(text_col, 1)
        self.setFlat(True)
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_active(self, active: bool) -> None:
        self._active = active
        self.setObjectName("AuraNavItemActive" if active else "AuraNavItem")
        self._title.setFont(body_font(9, semibold=active))
        self._title.setStyleSheet(
            f"color: {AURA.primary if active else AURA.text_primary}; background: transparent;"
        )
        self.style().unpolish(self)
        self.style().polish(self)
        self._elide_title()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide_title()

    def _elide_title(self) -> None:
        if not hasattr(self, "_title"):
            return
        avail = max(40, self.width() - 50)
        self._title.setText(
            self._title.fontMetrics().elidedText(self._label_text, Qt.TextElideMode.ElideRight, avail)
        )

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        path = QPainterPath()
        path.addRoundedRect(0.5, 0.5, w - 1.0, h - 1.0, 10, 10)
        painter.setClipPath(path)
        if self._active:
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0.0, _color(AURA.primary, 45))
            grad.setColorAt(1.0, _color(AURA.primary, 8))
            painter.fillPath(path, grad)
            painter.fillRect(5, 10, 2, int(h) - 20, _color(AURA.primary, 210))
        elif self._hover:
            painter.fillPath(path, _color(AURA.primary, 18))


class AuraSidebar(QWidget):
    nav_clicked = pyqtSignal(str)

    _ITEMS = (
        ("mission_control", "Mission Control", "Dashboard Overview"),
        ("ai_assistant", "AI Assistant", ""),
        ("chat_voice", "Chat & Voice", ""),
        ("system_monitor", "System Monitor", ""),
        ("performance_metrics", "Performance Metrics", ""),
        ("knowledge_content", "Knowledge & Context", ""),
        ("memory_core", "Memory Core", ""),
        ("automation", "Automation", ""),
        ("apps_data", "Files & Data", ""),
        ("settings", "Settings", ""),
        ("configuration", "Configuration", ""),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(AURA.space_sm, 0, 4, 4)
        outer.setSpacing(AURA.space_md)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent; border: none;")
        nav_host = QWidget()
        nav_layout = QVBoxLayout(nav_host)
        nav_layout.setContentsMargins(AURA.space_sm, 0, 0, 0)
        nav_layout.setSpacing(AURA.space_sm)
        self._buttons: dict[str, _NavItemButton] = {}
        for item_id, label, sub in self._ITEMS:
            btn = _NavItemButton(label, item_id, sub, nav_host)
            btn.clicked.connect(lambda _c=False, i=item_id: self._on_nav(i))
            nav_layout.addWidget(btn)
            self._buttons[item_id] = btn
        nav_layout.addStretch()
        scroll.setWidget(nav_host)
        outer.addWidget(scroll, 1)
        QTimer.singleShot(0, lambda: scroll.verticalScrollBar().setValue(0))

        status_hdr = QHBoxLayout()
        ai_status = QLabel("AI Status", self)
        ai_status.setFont(_font(9, True))
        ai_status.setStyleSheet(f"color: {AURA.text_primary};")
        status_hdr.addWidget(ai_status)
        status_hdr.addStretch()
        status_hdr.addWidget(QLabel("▾", self))
        outer.addLayout(status_hdr)
        self._status_globe = EnhancedWireframeGlobe(self)
        self._status_globe.setFixedHeight(64)
        outer.addWidget(self._status_globe)

        upgrade = QPushButton("⭐ Upgrade to Pro", self)
        upgrade.setObjectName("AuraUpgradeButton")
        upgrade.setCursor(Qt.CursorShape.PointingHandCursor)
        outer.addWidget(upgrade)

        self._buttons["ai_assistant"].set_active(True)
        self._buttons["mission_control"].set_active(False)

    def _on_nav(self, item_id: str) -> None:
        for nid, btn in self._buttons.items():
            btn.set_active(nid == item_id)
        self.nav_clicked.emit(item_id)


class _CommandInputContainer(QWidget):
    send_requested = pyqtSignal()
    mic_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(44)
        self._input = QLineEdit(self)
        self._input.setObjectName("AuraCommandInput")
        self._input.setPlaceholderText("Type a command or ask anything…")
        self._input.returnPressed.connect(self.send_requested.emit)

    def line_edit(self) -> QLineEdit:
        return self._input

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        m = 8
        self._input.setGeometry(m, 4, self.width() - 2 * m - 100, self.height() - 8)
        bx = self.width() - 92
        for i, (glyph, slot) in enumerate([("🎙", self.mic_clicked), ("≋", None), ("➤", self.send_requested)]):
            btn = getattr(self, f"_btn{i}", None)
            if btn is None:
                btn = QPushButton(glyph, self)
                btn.setFixedSize(28, 28)
                btn.setStyleSheet(
                    f"background: rgba(0,210,255,0.12); border: 1px solid {AURA.primary}; border-radius: 14px;"
                )
                if slot:
                    btn.clicked.connect(slot.emit)
                setattr(self, f"_btn{i}", btn)
            btn.move(bx + i * 32, (self.height() - 28) // 2)


class AuraCommandDeck(QWidget):
    send_requested = pyqtSignal(str)
    voice_toggled = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(AURA.space_md, 6, AURA.space_md, 6)
        layout.setSpacing(AURA.space_md)

        core = _HexLogoWidget(self)
        core.setFixedSize(40, 40)
        layout.addWidget(core)

        self._input_host = _CommandInputContainer(self)
        self._input_host.send_requested.connect(self._on_send)
        self._input_host.mic_clicked.connect(self.voice_toggled.emit)
        layout.addWidget(self._input_host, 1)

        voice_card = QFrame(self)
        voice_card.setStyleSheet(
            f"QFrame {{ background: rgba(255,255,255,0.04); border: 1px solid {_color(AURA.primary, 60).name()}; "
            f"border-radius: 12px; }}"
        )
        vc_layout = QHBoxLayout(voice_card)
        vc_layout.setContentsMargins(8, 4, 8, 4)
        vc_layout.addWidget(_HexLogoWidget(voice_card))
        vcol = QVBoxLayout()
        self._voice_title = QLabel("Voice Assistant", voice_card)
        self._voice_title.setFont(_font(9, True))
        self._voice_status = QLabel("Active", voice_card)
        self._voice_status.setFont(_font(8))
        self._voice_status.setStyleSheet(f"color: {AURA.primary};")
        vcol.addWidget(self._voice_title)
        vcol.addWidget(self._voice_status)
        vc_layout.addLayout(vcol)
        self._waveform = NeonSpeechWaveformWidget(voice_card)
        self._waveform.setMaximumSize(80, 28)
        vc_layout.addWidget(self._waveform)
        mic = QPushButton("🎙", voice_card)
        mic.setFixedSize(32, 32)
        mic.setStyleSheet(
            f"background: rgba(0,210,255,0.15); border: 1px solid {AURA.primary}; border-radius: 16px;"
        )
        mic.clicked.connect(self.voice_toggled.emit)
        vc_layout.addWidget(mic)
        layout.addWidget(voice_card)

    def _on_send(self) -> None:
        text = self._input_host.line_edit().text().strip()
        if text:
            self.send_requested.emit(text)
            self._input_host.line_edit().clear()

    def set_prefill(self, text: str) -> None:
        self._input_host.line_edit().setText(text)
        self._input_host.line_edit().setFocus()

    def set_level(self, level: float) -> None:
        self._waveform.set_level(level)

    def set_voice_active(self, active: bool) -> None:
        self._voice_status.setText("Active" if active else "Off")
        self._voice_status.setStyleSheet(
            f"color: {AURA.primary if active else AURA.text_muted};"
        )


class MemoryCorePanel(QWidget):
    def __init__(self, bootstrap: "ApplicationBootstrap", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._bootstrap = bootstrap
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._header = PanelHeaderWidget("AI Memory Core", "Your context & memories", parent=self)
        layout.addWidget(self._header)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet("background: transparent; border: none;")
        self._host = QWidget()
        self._rows = QVBoxLayout(self._host)
        self._rows.setSpacing(4)
        self._scroll.setWidget(self._host)
        layout.addWidget(self._scroll, 1)
        self._header.connect_view_all(self._view_all)
        self._refresh()

    def _view_all(self) -> None:
        from girlfriend.ui.shell.aura.dialogs.memory_view_all import MemoryViewAllDialog
        MemoryViewAllDialog(self._bootstrap, self).exec()

    def refresh(self) -> None:
        self._refresh()

    def _refresh(self) -> None:
        while self._rows.count():
            item = self._rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        mem = self._bootstrap.orchestrator.memory
        colors = [AURA.secondary, AURA.primary, AURA.metric_gpu, AURA.metric_cpu]
        turns = mem.recent_conversations(limit=4)
        if not turns:
            empty = QLabel("No conversations yet — say hi to AURA!", self._host)
            empty.setFont(_font(9))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {AURA.text_muted}; padding: 12px;")
            self._rows.addWidget(empty)
        else:
            for i, row in enumerate(reversed(turns[-4:])):
                user_msg = (row.get("user_message") or "").strip()
                ai_msg = (row.get("ai_response") or "").strip()
                self._rows.addWidget(
                    ChatTurnWidget(
                        user_msg,
                        ai_msg,
                        relative_time(row.get("timestamp")),
                        user_color=colors[i % 4],
                        aura_color=AURA.primary,
                    )
                )
        self._rows.addStretch()

    def flash(self) -> None:
        self.setStyleSheet(f"background: {_color(AURA.secondary, 20).name()}; border-radius: 8px;")


class MissionLogPanel(QWidget):
    _MEANINGFUL = frozenset({"CommandExecuted", "MessageReceived", "SystemHealthAlert"})

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._header = PanelHeaderWidget("Mission Log", "Recent system activities", parent=self)
        layout.addWidget(self._header)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._host = QWidget()
        self._rows = QVBoxLayout(self._host)
        self._scroll.setWidget(self._host)
        layout.addWidget(self._scroll, 1)
        self.push("System health check completed", AURA.metric_gpu)
        self.push("Opened web browser", AURA.primary)

    def push(self, message: str, color: str = AURA.primary) -> None:
        ts = datetime.now().strftime("%I:%M %p")
        self._rows.insertWidget(0, MissionRowWidget(ts, message, color))
        while self._rows.count() > 25:
            item = self._rows.takeAt(self._rows.count() - 1)
            if item.widget():
                item.widget().deleteLater()

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.command_executed.connect(self._on_command)

    def _on_command(self, ev: object) -> None:
        if isinstance(ev, CommandExecuted):
            name = ev.command_name.replace("_", " ").title()
            self.push(name, AURA.secondary)


class AiThoughtsPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        col = QVBoxLayout()
        thoughts_title = QLabel("AI Thoughts", self)
        thoughts_title.setFont(heading_font(11, bold=True))
        thoughts_title.setStyleSheet(f"color: {AURA.text_primary};")
        col.addWidget(thoughts_title)
        sub = QLabel("Real-time reasoning engine", self)
        sub.setFont(_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted};")
        col.addWidget(sub)
        header.addLayout(col)
        header.addStretch()
        self._live = QLabel("● Live", self)
        self._live.setStyleSheet(f"color: {AURA.primary}; font-size: 9px;")
        header.addWidget(self._live)
        layout.addLayout(header)

        body = QHBoxLayout()
        self._brain = _NeuralHeadIcon(self)
        self._brain.setFixedSize(72, 72)
        self._text = QLabel(
            "I analyzed your system performance and found optimization opportunities. "
            "Memory usage is within normal parameters.",
            self,
        )
        self._text.setWordWrap(True)
        self._text.setFont(_font(10))
        self._text.setStyleSheet(f"color: {AURA.text_muted};")
        body.addWidget(self._brain)
        body.addWidget(self._text, 1)
        frame = QFrame(self)
        frame.setLayout(body)
        frame.setStyleSheet(
            f"QFrame {{ border: 1px solid {_color(AURA.secondary, 50).name()}; border-radius: 10px; padding: 6px; }}"
        )
        layout.addWidget(frame, 1)

    def set_thought(self, text: str) -> None:
        self._text.setText(text)

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.pipeline_trace.connect(self._on_trace)

    def _on_trace(self, ev: object) -> None:
        if isinstance(ev, PipelineTraceRecorded):
            self.set_thought(format_pipeline_thought(ev.stages))
        elif isinstance(ev, tuple):
            self.set_thought(format_pipeline_thought(ev))


class _NeuralHeadIcon(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(80)

    def _tick(self) -> None:
        self._phase = (self._phase + 1.2) % 360.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        nodes = [(cx - 18, cy - 8), (cx - 8, cy - 18), (cx + 10, cy - 14), (cx + 20, cy), (cx + 6, cy + 16), (cx - 14, cy + 12)]
        for i, (x, y) in enumerate(nodes):
            for j in range(i + 1, len(nodes)):
                painter.setPen(QPen(_color(AURA.secondary, 100), 1.0))
                painter.drawLine(int(x), int(y), int(nodes[j][0]), int(nodes[j][1]))
        for x, y in nodes:
            painter.setBrush(_color(AURA.primary, 200))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(int(x - 4), int(y - 4), 8, 8)
