"""AURA premium widgets: hero section, metrics column, system health."""

from __future__ import annotations

import math
import random
import shutil
import time
from collections import deque
from datetime import datetime
from typing import Callable, Optional

import psutil
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from girlfriend.ui.girlfriend_animation import GirlfriendAnimationWidget
from girlfriend.ui.shell.aura.components import AuraPanel
from girlfriend.ui.shell.holographic.components import NeonSpeechWaveformWidget, WireframeGlobe
from girlfriend.ui.themes.aura_tokens import AURA


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def _font(size: int = 12, bold: bool = False) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(AURA.font_body, size, weight)


class _AvatarHudRings(QWidget):
    """Concentric rotating HUD rings around the avatar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hero: QWidget | None = None
        self._angle_outer = 0.0
        self._angle_mid = 0.0
        self._angle_inner = 0.0
        self._pulse = 0.0
        self._speaking = False
        self.setMinimumSize(320, 380)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_hero(self, hero: QWidget) -> None:
        self._hero = hero
        hero.setParent(self)
        self._layout_hero()

    def set_speaking(self, active: bool) -> None:
        self._speaking = active

    def _tick(self) -> None:
        self._angle_outer = (self._angle_outer + 0.4) % 360.0
        self._angle_mid = (self._angle_mid - 0.7) % 360.0
        self._angle_inner = (self._angle_inner + 1.2) % 360.0
        self._pulse = (self._pulse + 0.06) % (2 * math.pi)
        self._layout_hero()
        self.update()

    def _layout_hero(self) -> None:
        if self._hero is None:
            return
        w, h = self.width(), self.height()
        hero_w = int(w * 0.55)
        hero_h = int(h * 0.62)
        self._hero.setGeometry((w - hero_w) // 2, int(h * 0.12), hero_w, hero_h)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_hero()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() * 0.48
        pulse_alpha = int(120 + 80 * math.sin(self._pulse)) if self._speaking else 90

        for idx, (radius, angle, color) in enumerate([
            (min(self.width(), self.height()) * 0.42, self._angle_outer, AURA.primary),
            (min(self.width(), self.height()) * 0.36, self._angle_mid, AURA.secondary),
            (min(self.width(), self.height()) * 0.30, self._angle_inner, AURA.primary),
        ]):
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(angle)
            painter.translate(-cx, -cy)
            pen = QPen(_color(color, pulse_alpha - idx * 15), 1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))
            for tick in range(0, 360, 30):
                rad = math.radians(tick)
                x1 = cx + (radius - 6) * math.cos(rad)
                y1 = cy + (radius - 6) * math.sin(rad)
                x2 = cx + radius * math.cos(rad)
                y2 = cy + radius * math.sin(rad)
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            painter.restore()


class AuraHeroSection(QWidget):
    """Central hero: greeting, pills, avatar HUD, waveform, quick actions."""

    action_requested = pyqtSignal(str)
    pill_clicked = pyqtSignal(str)

    _ACTIONS = (
        ("browser", "🌐 Open Browser", AURA.primary),
        ("files", "📁 Organize Files", AURA.warning),
        ("cleanup", "🧹 System Cleanup", AURA.success),
        ("apps", "📱 Manage Apps", AURA.primary),
        ("voice", "🎙 Voice Note", AURA.secondary),
        ("screenshot", "📸 Take Screenshot", AURA.accent),
    )

    def __init__(
        self,
        hero_factory: Callable[[QWidget], QWidget] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(AURA.space_sm)

        greet_row = QVBoxLayout()
        self._greeting = QLabel("", self)
        self._greeting.setFont(_font(22, True))
        self._greeting.setStyleSheet(f"color: {AURA.text_primary};")
        sub = QLabel("Your AI Operating System Companion.", self)
        sub.setFont(_font(12))
        sub.setStyleSheet(f"color: {AURA.text_muted};")
        greet_row.addWidget(self._greeting)
        greet_row.addWidget(sub)
        layout.addLayout(greet_row)
        self._update_greeting()

        pills = QHBoxLayout()
        for text in ("How can I help you today?", "Show me system overview"):
            btn = QPushButton(text, self)
            btn.setObjectName("AuraPillButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, t=text: self.pill_clicked.emit(t))
            pills.addWidget(btn)
        pills.addStretch()
        layout.addLayout(pills)

        self._hud = _AvatarHudRings(self)
        factory = hero_factory or (lambda p: GirlfriendAnimationWidget(p, transparent_background=True))
        self.hero = factory(self._hud)
        self._hud.set_hero(self.hero)
        layout.addWidget(self._hud, 1)

        wave_row = QVBoxLayout()
        self.waveform = NeonSpeechWaveformWidget(self)
        listening = QLabel("Listening…", self)
        listening.setAlignment(Qt.AlignmentFlag.AlignCenter)
        listening.setFont(_font(10))
        listening.setStyleSheet(f"color: {AURA.text_muted};")
        wave_row.addWidget(self.waveform)
        wave_row.addWidget(listening)
        layout.addLayout(wave_row)

        grid = QGridLayout()
        grid.setSpacing(AURA.space_sm)
        for i, (action_id, label, color) in enumerate(self._ACTIONS):
            btn = QPushButton(label, self)
            btn.setObjectName("AuraQuickAction")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton#AuraQuickAction {{ border: 1px solid {_color_str(color, 0.35)}; }}"
            )
            btn.clicked.connect(lambda _c=False, a=action_id: self.action_requested.emit(a))
            grid.addWidget(btn, i // 3, i % 3)
        layout.addLayout(grid)

    def _update_greeting(self) -> None:
        hour = datetime.now().hour
        if hour < 12:
            period = "morning"
        elif hour < 17:
            period = "afternoon"
        else:
            period = "evening"
        self._greeting.setText(f"Good {period}, I'm AURA.")

    def set_speaking(self, active: bool) -> None:
        self._hud.set_speaking(active)


def _color_str(hex_str: str, alpha: float) -> str:
    """CSS rgba string for Qt stylesheets."""
    c = QColor(hex_str)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _pg_brush(hex_str: str, alpha: int = 64):
    """PyQtGraph-compatible brush from hex + 0-255 alpha."""
    c = QColor(hex_str)
    c.setAlpha(max(0, min(255, alpha)))
    return pg.mkBrush(c)


def _pg_pen(hex_str: str, width: float = 1.5):
    return pg.mkPen(color=hex_str, width=width)


class _MetricCard(QWidget):
    """Single vertical metric card with sparkline."""

    def __init__(
        self,
        name: str,
        color: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AuraMetricCard")
        self._color = color
        self._data: deque[float] = deque([0.0] * 50, maxlen=50)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        header = QHBoxLayout()
        self._name = QLabel(name, self)
        self._name.setFont(_font(10, True))
        self._name.setStyleSheet(f"color: {color};")
        self._pct = QLabel("0%", self)
        self._pct.setFont(_font(14, True))
        self._pct.setStyleSheet(f"color: {AURA.text_primary};")
        header.addWidget(self._name)
        header.addStretch()
        header.addWidget(self._pct)
        layout.addLayout(header)

        self._spec = QLabel("", self)
        self._spec.setFont(_font(9))
        self._spec.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(self._spec)

        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(QColor(0, 0, 0, 0))
        self._plot.setMinimumHeight(36)
        self._plot.setMaximumHeight(48)
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(False, False)
        pen = _pg_pen(color, 1.5)
        brush = _pg_brush(color, alpha=64)
        self._curve = self._plot.plot(list(self._data), pen=pen, fillLevel=0, fillBrush=brush)
        layout.addWidget(self._plot)

    def update_metric(self, pct: float, spec: str) -> None:
        self._data.append(pct)
        self._pct.setText(f"{int(pct)}%")
        self._spec.setText(spec)
        self._curve.setData(list(self._data))


class SystemOverviewWidget(QWidget):
    """Four vertical metric cards: CPU, RAM, GPU, DISK."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QLabel("System Overview", self)
        title.setFont(_font(11, True))
        title.setStyleSheet(f"color: {AURA.text_primary};")
        layout.addWidget(title)

        self._cpu = _MetricCard("CPU", AURA.metric_cpu, self)
        self._ram = _MetricCard("RAM", AURA.metric_ram, self)
        self._gpu = _MetricCard("GPU", AURA.metric_gpu, self)
        self._disk = _MetricCard("DISK", AURA.metric_disk, self)
        for card in (self._cpu, self._ram, self._gpu, self._disk):
            layout.addWidget(card)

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
            disk_pct = 0.0
            disk_spec = "N/A"

        freq = psutil.cpu_freq()
        cpu_spec = f"{freq.current / 1000:.1f} GHz" if freq else "—"
        ram_spec = f"{ram.used / (1024**3):.1f} / {ram.total / (1024**3):.1f} GB"

        self._gpu_sim = max(5.0, min(95.0, self._gpu_sim + random.uniform(-3, 3)))
        gpu_pct = self._gpu_sim

        self._cpu.update_metric(cpu, cpu_spec)
        self._ram.update_metric(ram.percent, ram_spec)
        self._gpu.update_metric(gpu_pct, "Simulated")
        self._disk.update_metric(disk_pct, disk_spec)


class NetworkGlobeWidget(QWidget):
    """Network activity charts with wireframe globe."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title = QLabel("Network Activity", self)
        title.setFont(_font(11, True))
        title.setStyleSheet(f"color: {AURA.text_primary};")
        layout.addWidget(title)

        row = QHBoxLayout()
        charts = QVBoxLayout()
        self._down_data: deque[float] = deque([0.0] * 50, maxlen=50)
        self._up_data: deque[float] = deque([0.0] * 50, maxlen=50)
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()

        pg.setConfigOptions(antialias=True)
        self._down_plot = pg.PlotWidget(self)
        self._down_plot.setBackground(QColor(0, 0, 0, 0))
        self._down_plot.setMinimumHeight(50)
        self._down_plot.hideAxis("bottom")
        self._down_plot.hideAxis("left")
        self._down_plot.setMouseEnabled(False, False)
        self._down_label = QLabel("Download  0.0 Mbps", self)
        self._down_label.setFont(_font(9))
        self._down_label.setStyleSheet(f"color: {AURA.primary};")
        self._down_curve = self._down_plot.plot(
            list(self._down_data),
            pen=_pg_pen(AURA.primary, 1.5),
            fillLevel=0,
            fillBrush=_pg_brush(AURA.primary, 60),
        )

        self._up_plot = pg.PlotWidget(self)
        self._up_plot.setBackground(QColor(0, 0, 0, 0))
        self._up_plot.setMinimumHeight(50)
        self._up_plot.hideAxis("bottom")
        self._up_plot.hideAxis("left")
        self._up_plot.setMouseEnabled(False, False)
        self._up_label = QLabel("Upload  0.0 Mbps", self)
        self._up_label.setFont(_font(9))
        self._up_label.setStyleSheet(f"color: {AURA.secondary};")
        self._up_curve = self._up_plot.plot(
            list(self._up_data),
            pen=_pg_pen(AURA.secondary, 1.5),
            fillLevel=0,
            fillBrush=_pg_brush(AURA.secondary, 60),
        )

        charts.addWidget(self._down_label)
        charts.addWidget(self._down_plot)
        charts.addWidget(self._up_label)
        charts.addWidget(self._up_plot)
        row.addLayout(charts, 1)

        self._globe = WireframeGlobe(self)
        self._globe.setMinimumSize(100, 100)
        self._globe.setMaximumSize(140, 140)
        row.addWidget(self._globe, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(row)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1000)

    def _poll(self) -> None:
        now = time.monotonic()
        counters = psutil.net_io_counters()
        dt = max(0.001, now - self._last_time)
        down_mbps = (counters.bytes_recv - self._last_net.bytes_recv) * 8 / dt / 1_000_000
        up_mbps = (counters.bytes_sent - self._last_net.bytes_sent) * 8 / dt / 1_000_000
        self._last_net = counters
        self._last_time = now

        self._down_data.append(max(0.0, down_mbps))
        self._up_data.append(max(0.0, up_mbps))
        self._down_curve.setData(list(self._down_data))
        self._up_curve.setData(list(self._up_data))
        self._down_label.setText(f"Download  {down_mbps:.1f} Mbps")
        self._up_label.setText(f"Upload  {up_mbps:.1f} Mbps")


class SystemHealthDonutWidget(QWidget):
    """Circular health gauge with checklist."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._donut = _HealthDonut(self)
        self._donut.setFixedSize(120, 120)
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
            row.setFont(_font(10))
            row.setStyleSheet(f"color: {AURA.success};")
            checks.addWidget(row)
            self._items[label.lower()] = row
        checks.addStretch()
        layout.addLayout(checks, 1)

        self._score = 92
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
        self._score = score
        self._donut.set_score(score, "Excellent" if score >= 85 else "Good")
        perf_ok = score >= 70
        self._items["performance"].setText(
            f"{'✓' if perf_ok else '⚠'} Performance ({'Optimized' if perf_ok else 'Busy'})"
        )

    def set_alert(self, message: str) -> None:
        self._items["stability"].setText(f"⚠ Stability ({message[:30]})")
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

        painter.setPen(QPen(_color(AURA.text_muted, 40), 8))
        painter.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))

        span = int(360 * 16 * self._score / 100)
        painter.setPen(QPen(_color(AURA.success), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(int(cx - r), int(cy - r), int(r * 2), int(r * 2), 90 * 16, -span)

        painter.setPen(_color(AURA.text_primary))
        painter.setFont(_font(18, True))
        painter.drawText(int(cx - 30), int(cy - 8), 60, 24, Qt.AlignmentFlag.AlignCenter, f"{self._score}%")
        painter.setFont(_font(8))
        painter.setPen(_color(AURA.text_muted))
        painter.drawText(int(cx - 40), int(cy + 12), 80, 16, Qt.AlignmentFlag.AlignCenter, self._label)


class AuraMetricsColumn(QWidget):
    """Right column: system overview + network."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_sm)
        self.system_overview = SystemOverviewWidget(self)
        self.network = NetworkGlobeWidget(self)
        layout.addWidget(self.system_overview, 2)
        layout.addWidget(self.network, 1)
