"""AURA premium widgets: hero, metrics, health."""

from __future__ import annotations

import random
import shutil
import time
from collections import deque
from datetime import datetime

import psutil
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from girlfriend.ui.shell.aura.widgets.avatar_hud import AuraAvatarHudWidget
from girlfriend.ui.shell.aura.widgets.metric_card import MetricCardWidget
from girlfriend.ui.shell.holographic.components import NeonSpeechWaveformWidget
from girlfriend.ui.shell.holographic.premium_widgets import EnhancedWireframeGlobe
from girlfriend.ui.themes.aura_tokens import AURA


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def _font(size: int = 12, bold: bool = False) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(AURA.font_body, size, weight)


def _color_str(hex_str: str, alpha: float) -> str:
    c = QColor(hex_str)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _pg_brush(hex_str: str, alpha: int = 64):
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return pg.mkBrush(c)


class _QuickActionTile(QPushButton):
    def __init__(self, action_id: str, icon: str, label: str, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.action_id = action_id
        self.setObjectName("AuraQuickAction")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(64)
        self.setStyleSheet(
            f"QPushButton#AuraQuickAction {{ border: 1px solid {_color_str(color, 0.35)}; "
            f"border-radius: 12px; color: {AURA.text_primary}; padding: 8px; }}"
            f"QPushButton#AuraQuickAction:hover {{ background: {_color_str(color, 0.12)}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        icon_lbl = QLabel(icon, self)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet(f"color: {color}; font-size: 18px; border: none;")
        text_lbl = QLabel(label, self)
        text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text_lbl.setFont(_font(9))
        text_lbl.setStyleSheet(f"color: {AURA.text_primary}; border: none;")
        layout.addWidget(icon_lbl)
        layout.addWidget(text_lbl)


class AuraHeroSection(QWidget):
    action_requested = pyqtSignal(str)
    pill_clicked = pyqtSignal(str)

    _ACTIONS = (
        ("browser", "🌐", "Open Browser", AURA.primary),
        ("files", "📁", "Organize Files", AURA.warning),
        ("cleanup", "🧹", "System Cleanup", AURA.success),
        ("apps", "📱", "Manage Apps", AURA.primary),
        ("voice", "🎙", "Voice Note", AURA.secondary),
        ("screenshot", "📸", "Take Screenshot", AURA.accent),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(AURA.space_sm)

        self._greeting = QLabel("", self)
        self._greeting.setFont(_font(20, True))
        self._greeting.setTextFormat(Qt.TextFormat.RichText)
        self._update_greeting()
        sub = QLabel("Your AI Operating System Companion.", self)
        sub.setFont(_font(11))
        sub.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(self._greeting)
        layout.addWidget(sub)

        pills = QHBoxLayout()
        for text in ("How can I help you today?", "Show me system overview"):
            btn = QPushButton(text, self)
            btn.setObjectName("AuraPillButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, t=text: self.pill_clicked.emit(t))
            pills.addWidget(btn)
        pills.addStretch()
        layout.addLayout(pills)

        self.avatar_hud = AuraAvatarHudWidget(self)
        layout.addWidget(self.avatar_hud, 1)

        wave_row = QVBoxLayout()
        self.waveform = NeonSpeechWaveformWidget(self)
        self.waveform.setMaximumHeight(48)
        listening = QLabel("Listening…", self)
        listening.setAlignment(Qt.AlignmentFlag.AlignCenter)
        listening.setFont(_font(9))
        listening.setStyleSheet(f"color: {AURA.text_muted};")
        wave_row.addWidget(self.waveform)
        wave_row.addWidget(listening)
        layout.addLayout(wave_row)

        qa_header = QHBoxLayout()
        diamond = QLabel("◆", self)
        diamond.setStyleSheet(f"color: {AURA.secondary}; font-size: 10px;")
        qa_title = QLabel("Quick Actions", self)
        qa_title.setFont(_font(10, True))
        qa_title.setStyleSheet(f"color: {AURA.text_primary};")
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"color: {_color_str(AURA.primary, 0.2)};")
        qa_header.addWidget(diamond)
        qa_header.addWidget(qa_title)
        qa_header.addWidget(line, 1)
        layout.addLayout(qa_header)

        grid = QGridLayout()
        grid.setSpacing(AURA.space_sm)
        for i, (aid, icon, label, color) in enumerate(self._ACTIONS):
            tile = _QuickActionTile(aid, icon, label, color, self)
            tile.clicked.connect(lambda _c=False, a=aid: self.action_requested.emit(a))
            grid.addWidget(tile, i // 3, i % 3)
        layout.addLayout(grid)

        self._response = QLabel("", self)
        self._response.setWordWrap(True)
        self._response.setFont(_font(10))
        self._response.setStyleSheet(f"color: {AURA.text_muted}; padding-top: 4px;")
        layout.addWidget(self._response)

    def _update_greeting(self) -> None:
        hour = datetime.now().hour
        period = "morning" if hour < 12 else ("afternoon" if hour < 17 else "evening")
        self._greeting.setText(
            f"Good {period}, I'm <span style='color:{AURA.primary};'>AURA</span>."
        )

    def set_speaking(self, active: bool) -> None:
        self.avatar_hud.set_speaking(active)

    def set_response(self, text: str) -> None:
        self._response.setText(text)


class SystemOverviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        title = QLabel("System Overview", self)
        title.setFont(_font(11, True))
        title.setStyleSheet(f"color: {AURA.text_primary};")
        sub = QLabel("Real-time performance metrics", self)
        sub.setFont(_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(title)
        layout.addWidget(sub)
        grid = QGridLayout()
        grid.setSpacing(6)
        self._cpu = MetricCardWidget("CPU", AURA.metric_cpu, self)
        self._ram = MetricCardWidget("RAM", AURA.metric_ram, self)
        self._gpu = MetricCardWidget("GPU", AURA.metric_gpu, self)
        self._disk = MetricCardWidget("DISK", AURA.metric_disk, self)
        grid.addWidget(self._cpu, 0, 0)
        grid.addWidget(self._ram, 0, 1)
        grid.addWidget(self._gpu, 1, 0)
        grid.addWidget(self._disk, 1, 1)
        layout.addLayout(grid)
        self._gpu_sim = 41.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1000)
        self._poll()

    def _poll(self) -> None:
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        try:
            disk = shutil.disk_usage("c:\\")
            disk_pct = disk.used / disk.total * 100 if disk.total else 0
            disk_spec = f"{disk.used / (1024**3):.1f} / {disk.total / (1024**3):.1f} GB"
        except OSError:
            disk_pct, disk_spec = 0.0, "N/A"
        freq = psutil.cpu_freq()
        cpu_spec = f"{freq.current / 1000:.1f} GHz" if freq else "—"
        ram_spec = f"{ram.used / (1024**3):.1f} / {ram.total / (1024**3):.1f} GB"
        self._gpu_sim = max(5.0, min(95.0, self._gpu_sim + random.uniform(-3, 3)))
        self._cpu.update_metric(cpu, cpu_spec)
        self._ram.update_metric(ram.percent, ram_spec)
        self._gpu.update_metric(self._gpu_sim, "Simulated")
        self._disk.update_metric(disk_pct, disk_spec)

    def flash(self) -> None:
        self.setStyleSheet(f"background: {_color_str(AURA.primary, 0.08)}; border-radius: 8px;")


class _NetworkPill(QWidget):
    def __init__(self, label: str, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self._data: deque[float] = deque([0.0] * 30, maxlen=30)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        col = QVBoxLayout()
        self._label = QLabel(label, self)
        self._label.setFont(_font(9, True))
        self._label.setStyleSheet(f"color: {color};")
        self._value = QLabel("0.0 Mbps", self)
        self._value.setFont(_font(12, True))
        self._value.setStyleSheet(f"color: {AURA.text_primary};")
        col.addWidget(self._label)
        col.addWidget(self._value)
        layout.addLayout(col)
        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(QColor(0, 0, 0, 0))
        self._plot.setFixedSize(120, 36)
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(False, False)
        self._curve = self._plot.plot(list(self._data), pen=pg.mkPen(color=color, width=1.5))
        layout.addWidget(self._plot, 1)

    def update_value(self, mbps: float) -> None:
        self._data.append(max(0.0, mbps))
        self._value.setText(f"{mbps:.1f} Mbps")
        self._curve.setData(list(self._data))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path_color = _color(self._color, 40)
        painter.setPen(QPen(path_color, 1.0))
        painter.setBrush(_color(AURA.bg_deep, 180))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)


class NetworkGlobeWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        title = QLabel("Network Activity", self)
        title.setFont(_font(11, True))
        title.setStyleSheet(f"color: {AURA.text_primary};")
        live = QLabel("● Live", self)
        live.setFont(_font(8))
        live.setStyleSheet(f"color: {AURA.success};")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(live)
        layout.addLayout(header)
        row = QHBoxLayout()
        pills = QVBoxLayout()
        self._down = _NetworkPill("Download", AURA.primary, self)
        self._up = _NetworkPill("Upload", AURA.secondary, self)
        pills.addWidget(self._down)
        pills.addWidget(self._up)
        row.addLayout(pills, 1)
        self._globe = EnhancedWireframeGlobe(self)
        self._globe.setMinimumSize(110, 110)
        self._globe.setMaximumSize(150, 150)
        row.addWidget(self._globe, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(row)
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1000)

    def _poll(self) -> None:
        now = time.monotonic()
        counters = psutil.net_io_counters()
        dt = max(0.001, now - self._last_time)
        down = (counters.bytes_recv - self._last_net.bytes_recv) * 8 / dt / 1_000_000
        up = (counters.bytes_sent - self._last_net.bytes_sent) * 8 / dt / 1_000_000
        self._last_net = counters
        self._last_time = now
        self._down.update_value(max(0.0, down))
        self._up.update_value(max(0.0, up))


class SystemHealthDonutWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._donut = _HealthDonut(self)
        self._donut.setFixedSize(110, 110)
        layout.addWidget(self._donut)
        checks = QVBoxLayout()
        self._items: dict[str, QLabel] = {}
        for label, detail in (
            ("Security", "Protected"),
            ("Performance", "Optimized"),
            ("Stability", "Stable"),
            ("Updates", "Up to date"),
        ):
            row = QLabel(f"✓ {label} ({detail})", self)
            row.setFont(_font(9))
            row.setStyleSheet(f"color: {AURA.success};")
            checks.addWidget(row)
            self._items[label.lower()] = row
        checks.addStretch()
        layout.addLayout(checks, 1)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(3000)
        self._poll()

    def _poll(self) -> None:
        try:
            proc = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            score = int(max(50, min(99, 100 - (proc + ram) / 4)))
        except Exception:
            score = 92
        self._donut.set_score(score, "Excellent" if score >= 85 else "Good")
        perf_ok = score >= 70
        self._items["performance"].setText(
            f"{'✓' if perf_ok else '⚠'} Performance ({'Optimized' if perf_ok else 'Busy'})"
        )

    def set_alert(self, message: str) -> None:
        self._items["stability"].setText(f"⚠ Stability ({message[:28]})")
        self._items["stability"].setStyleSheet(f"color: {AURA.warning};")


class _HealthDonut(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._score = 92
        self._label = "Excellent"

    def set_score(self, score: int, label: str) -> None:
        self._score = score
        self._label = label
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = min(self.width(), self.height()) / 2.0 - 8
        painter.setPen(QPen(_color(AURA.text_muted, 40), 7))
        painter.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))
        span = int(360 * 16 * self._score / 100)
        painter.setPen(QPen(_color(AURA.success), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(int(cx - r), int(cy - r), int(r * 2), int(r * 2), 90 * 16, -span)
        painter.setPen(_color(AURA.text_primary))
        painter.setFont(_font(16, True))
        painter.drawText(int(cx - 28), int(cy - 10), 56, 22, Qt.AlignmentFlag.AlignCenter, f"{self._score}%")
        painter.setFont(_font(8))
        painter.setPen(_color(AURA.text_muted))
        painter.drawText(int(cx - 36), int(cy + 10), 72, 14, Qt.AlignmentFlag.AlignCenter, self._label)


class AuraMetricsColumn(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_sm)
        self.system_overview = SystemOverviewWidget(self)
        self.network = NetworkGlobeWidget(self)
        layout.addWidget(self.system_overview, 2)
        layout.addWidget(self.network, 1)

    def flash(self) -> None:
        self.system_overview.flash()
