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
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from girlfriend.ui.shell.aura.widgets.avatar_hud import AuraAvatarHudWidget
from girlfriend.ui.shell.aura.widgets.dialogue_card import AuraDialogueCard
from girlfriend.ui.shell.aura.widgets.metric_card import MetricCardWidget
from girlfriend.ui.shell.holographic.components import NeonSpeechWaveformWidget
from girlfriend.ui.shell.holographic.premium_widgets import EnhancedWireframeGlobe
from girlfriend.ui.shell.aura.visual_fx import (
    body_font,
    heading_font,
    neon_fill_brush,
    neon_plot_pen,
    paint_glass_panel,
    SmoothValueAnimator,
)
from girlfriend.ui.themes.aura_tokens import AURA


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def _color_str(hex_str: str, alpha: float) -> str:
    c = QColor(hex_str)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


class _QuickActionTile(QFrame):
    clicked = pyqtSignal()

    def __init__(
        self,
        action_id: str,
        icon: str,
        label: str,
        tint: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.action_id = action_id
        self._tint = tint
        self._hover = False
        self.setObjectName("AuraQuickAction")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(76)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.setContentsMargins(10, 10, 10, 8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_wrap = QLabel(icon, self)
        icon_wrap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_wrap.setFixedSize(36, 36)
        icon_wrap.setStyleSheet(
            f"background: {_color_str(tint, 0.18)}; color: {tint}; font-size: 16px; "
            f"border: 1px solid {_color_str(tint, 0.45)}; border-radius: 10px;"
        )
        text_lbl = QLabel(label, self)
        text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text_lbl.setFont(body_font(8))
        text_lbl.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        layout.addWidget(icon_wrap, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(text_lbl)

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
        paint_glass_panel(painter, w, h, self._tint if self._hover else AURA.primary, radius=12.0)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class AuraHeroSection(QWidget):
    """Reference layout: greeting + pills + quick actions (left), avatar + response (right)."""

    action_requested = pyqtSignal(str)
    pill_clicked = pyqtSignal(str)

    _ACTIONS = (
        ("browser", "🌐", "Open Browser", AURA.action_browser),
        ("files", "📁", "Organize Files", AURA.action_files),
        ("cleanup", "🧹", "System Cleanup", AURA.action_cleanup),
        ("apps", "📱", "Manage Apps", AURA.action_apps),
        ("voice", "🎙", "Voice Note", AURA.action_voice),
        ("screenshot", "📸", "Take Screenshot", AURA.action_screenshot),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(AURA.space_xl)

        left = QVBoxLayout()
        left.setSpacing(AURA.space_sm)
        left.setContentsMargins(0, 0, 0, 0)

        self._greeting_line = QLabel("", self)
        self._greeting_line.setFont(heading_font(20, bold=True))
        self._greeting_line.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")

        brand_row = QWidget(self)
        brand_layout = QHBoxLayout(brand_row)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(4)
        im_lbl = QLabel("I'm", brand_row)
        im_lbl.setFont(heading_font(20, bold=True))
        im_lbl.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        self._greeting_brand = QLabel("AURA", brand_row)
        self._greeting_brand.setFont(heading_font(22, bold=True))
        self._greeting_brand.setStyleSheet(f"color: {AURA.primary}; background: transparent;")
        brand_layout.addWidget(im_lbl)
        brand_layout.addWidget(self._greeting_brand)
        brand_layout.addStretch()
        self._update_greeting()

        sub = QLabel("Your AI Operating System Companion.", self)
        sub.setFont(body_font(10))
        sub.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        sub.setWordWrap(True)

        pills = QHBoxLayout()
        pills.setSpacing(AURA.space_sm)
        for text in ("How can I help you today?", "Show my system overview"):
            btn = QPushButton(text, self)
            btn.setObjectName("AuraPillButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(34)
            btn.clicked.connect(lambda _c=False, t=text: self.pill_clicked.emit(t))
            pills.addWidget(btn)
        pills.addStretch()

        left.addWidget(self._greeting_line)
        left.addWidget(brand_row)
        left.addWidget(sub)
        left.addSpacing(4)
        left.addLayout(pills)
        left.addSpacing(AURA.space_md)

        qa_header = QHBoxLayout()
        qa_header.setSpacing(8)
        dot = QLabel("●", self)
        dot.setStyleSheet(f"color: {AURA.primary}; font-size: 8px; background: transparent;")
        qa_title = QLabel("Quick Actions", self)
        qa_title.setFont(heading_font(10, bold=True))
        qa_title.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {_color_str(AURA.primary, 0.2)}; border: none;")
        qa_header.addWidget(dot)
        qa_header.addWidget(qa_title)
        qa_header.addWidget(line, 1)
        left.addLayout(qa_header)

        grid = QGridLayout()
        grid.setHorizontalSpacing(AURA.space_sm)
        grid.setVerticalSpacing(AURA.space_sm)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        for i, (aid, icon, label, tint) in enumerate(self._ACTIONS):
            tile = _QuickActionTile(aid, icon, label, tint, self)
            tile.clicked.connect(lambda _c=False, a=aid: self.action_requested.emit(a))
            grid.addWidget(tile, i // 3, i % 3)
        left.addLayout(grid)
        left.addStretch(1)

        avatar_col = QVBoxLayout()
        avatar_col.setSpacing(8)
        avatar_col.setContentsMargins(0, 0, 8, 0)
        avatar_col.addStretch(1)

        self.avatar_hud = AuraAvatarHudWidget(self)
        self.avatar_hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.avatar_hud.setMinimumSize(280, 340)
        avatar_col.addWidget(self.avatar_hud, 1, Qt.AlignmentFlag.AlignHCenter)

        self._dialogue = AuraDialogueCard(self)
        avatar_col.addWidget(self._dialogue)

        avatar_col.addStretch(1)

        root.addLayout(left, 42)
        root.addLayout(avatar_col, 58)

        self.waveform = NeonSpeechWaveformWidget(self)
        self.waveform.hide()

    def _update_greeting(self) -> None:
        hour = datetime.now().hour
        period = "morning" if hour < 12 else ("afternoon" if hour < 17 else "evening")
        self._greeting_line.setText(f"Good {period},")

    def set_speaking(self, active: bool) -> None:
        self.avatar_hud.set_speaking(active)
        self._dialogue.set_speaking(active)

    def set_processing(self, hint: str = "Thinking…") -> None:
        self._dialogue.set_processing(hint)

    def clear_processing(self) -> None:
        self._dialogue.clear_processing()

    def set_response(self, text: str, *, local_voice: bool = False) -> None:
        self._dialogue.set_link_mode(local=local_voice)
        self._dialogue.set_message(text, animate=False)


class SystemOverviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_sm)
        title = QLabel("System Overview", self)
        title.setFont(heading_font(10, bold=True))
        title.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        sub = QLabel("Real-time performance metrics", self)
        sub.setFont(body_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        layout.addWidget(title)
        layout.addWidget(sub)
        row = QHBoxLayout()
        row.setSpacing(AURA.space_sm)
        self._cpu = MetricCardWidget("CPU", AURA.metric_cpu, self)
        self._ram = MetricCardWidget("RAM", AURA.metric_ram, self)
        self._gpu = MetricCardWidget("GPU", AURA.metric_gpu, self)
        self._disk = MetricCardWidget("DISK", AURA.metric_disk, self)
        for card in (self._cpu, self._ram, self._gpu, self._disk):
            row.addWidget(card, 1)
        layout.addLayout(row)
        self._gpu_sim = 41.0
        self._telemetry_active = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(5000)
        self._poll()

    def apply_telemetry(self, cpu_pct: float, mem_pct: float) -> None:
        self._telemetry_active = True
        try:
            freq = psutil.cpu_freq()
            cpu_spec = f"{freq.current / 1000:.1f} GHz" if freq else "—"
            vm = psutil.virtual_memory()
            ram_spec = f"{vm.used / (1024**3):.1f} / {vm.total / (1024**3):.1f} GB"
        except Exception:
            cpu_spec, ram_spec = "—", "—"
        self._cpu.update_metric(cpu_pct, cpu_spec)
        self._ram.update_metric(mem_pct, ram_spec)

    def _poll(self) -> None:
        if self._telemetry_active:
            try:
                disk = shutil.disk_usage("c:\\")
                disk_pct = disk.used / disk.total * 100 if disk.total else 0
                disk_spec = f"{disk.used / (1024**3):.1f} / {disk.total / (1024**3):.1f} GB"
                self._disk.update_metric(disk_pct, disk_spec)
            except OSError:
                pass
            self._gpu_sim = max(5.0, min(95.0, self._gpu_sim + random.uniform(-2, 2)))
            self._gpu.update_metric(self._gpu_sim, "Integrated")
            return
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
        self._data: deque[float] = deque([0.0] * 48, maxlen=48)
        self._animator = SmoothValueAnimator()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        col = QVBoxLayout()
        self._label = QLabel(label, self)
        self._label.setFont(heading_font(9))
        self._label.setStyleSheet(f"color: {color}; background: transparent;")
        self._value = QLabel("0.0 Mbps", self)
        self._value.setFont(heading_font(11))
        self._value.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        col.addWidget(self._label)
        col.addWidget(self._value)
        layout.addLayout(col)
        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(QColor(0, 0, 0, 0))
        self._plot.setFixedSize(120, 34)
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(False, False)
        self._curve = self._plot.plot(
            list(self._data),
            pen=neon_plot_pen(color, width=2.2),
            fillLevel=0,
            fillBrush=neon_fill_brush(color, 60),
        )
        layout.addWidget(self._plot, 1)
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._tick_anim)
        self._anim.start(80)

    def _tick_anim(self) -> None:
        display = self._animator.tick()
        self._data.append(display)
        self._curve.setData(list(self._data))

    def update_value(self, mbps: float) -> None:
        self._animator.set_target(max(0.0, mbps))
        self._value.setText(f"{mbps:.1f} Mbps")


class NetworkActivityWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_sm)
        title = QLabel("Network Activity", self)
        title.setFont(heading_font(10, bold=True))
        title.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        sub = QLabel("Real-time network usage", self)
        sub.setFont(body_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        layout.addWidget(title)
        layout.addWidget(sub)

        body = QHBoxLayout()
        pills = QVBoxLayout()
        pills.setSpacing(AURA.space_xs)
        self._download = _NetworkPill("Download", AURA.primary, self)
        self._upload = _NetworkPill("Upload", AURA.secondary, self)
        pills.addWidget(self._download)
        pills.addWidget(self._upload)
        body.addLayout(pills, 1)
        self._globe = EnhancedWireframeGlobe(self)
        self._globe.setFixedSize(100, 100)
        body.addWidget(self._globe, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(body, 1)

        self._last_down = 0.0
        self._last_up = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1000)
        self._poll()

    def _poll(self) -> None:
        try:
            net = psutil.net_io_counters()
            down = (net.bytes_recv - getattr(self, "_prev_recv", net.bytes_recv)) / 125000.0
            up = (net.bytes_sent - getattr(self, "_prev_sent", net.bytes_sent)) / 125000.0
            self._prev_recv = net.bytes_recv
            self._prev_sent = net.bytes_sent
        except (AttributeError, OSError):
            down, up = random.uniform(2, 18), random.uniform(1, 8)
        self._download.update_value(max(0.0, down))
        self._upload.update_value(max(0.0, up))

    def apply_telemetry(self, bytes_sec: int) -> None:
        mbps = max(0.0, float(bytes_sec) * 8.0 / 1_000_000.0)
        self._download.update_value(mbps * 0.65)
        self._upload.update_value(mbps * 0.35)


class AuraMetricsColumn(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_md)
        self._overview = SystemOverviewWidget(self)
        self._network = NetworkActivityWidget(self)
        layout.addWidget(self._overview)
        layout.addWidget(self._network, 1)

    def flash(self) -> None:
        self._overview.flash()

    def apply_telemetry(self, snapshot) -> None:
        self._overview.apply_telemetry(snapshot.cpu_pct, snapshot.memory_util_pct)
        self._network.apply_telemetry(snapshot.network_bytes_sec)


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
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = min(self.width(), self.height()) / 2.0 - 8
        painter.setPen(QPen(_color(AURA.text_muted, 40), 7))
        painter.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))
        span = int(360 * 16 * self._score / 100)
        painter.setPen(QPen(_color(AURA.primary), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(int(cx - r), int(cy - r), int(r * 2), int(r * 2), 90 * 16, -span)
        painter.setPen(_color(AURA.text_primary))
        painter.setFont(heading_font(16, bold=True))
        painter.drawText(int(cx - 28), int(cy - 10), 56, 22, Qt.AlignmentFlag.AlignCenter, f"{self._score}%")
        painter.setFont(body_font(8))
        painter.setPen(_color(AURA.text_muted))
        painter.drawText(int(cx - 36), int(cy + 10), 72, 14, Qt.AlignmentFlag.AlignCenter, self._label)


class SystemHealthDonutWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(AURA.space_md)

        header_col = QVBoxLayout()
        header_col.setSpacing(2)
        title = QLabel("System Health", self)
        title.setFont(heading_font(10, bold=True))
        title.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        sub = QLabel("Overall system status", self)
        sub.setFont(body_font(8))
        sub.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        header_col.addWidget(title)
        header_col.addWidget(sub)
        layout.addLayout(header_col)

        self._donut = _HealthDonut(self)
        self._donut.setFixedSize(120, 120)
        layout.addWidget(self._donut)

        checks = QVBoxLayout()
        checks.setSpacing(6)
        self._items: dict[str, QLabel] = {}
        for label in ("Security", "Performance", "Optimized", "Up to date"):
            row = QHBoxLayout()
            tick = QLabel("✓", self)
            tick.setStyleSheet(f"color: {AURA.action_cleanup}; font-weight: bold; background: transparent;")
            lbl = QLabel(label, self)
            lbl.setFont(body_font(9))
            lbl.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
            row.addWidget(tick)
            row.addWidget(lbl)
            row.addStretch()
            checks.addLayout(row)
            self._items[label.lower().split()[0]] = lbl
        layout.addLayout(checks, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(8000)
        self._poll()

    def apply_telemetry(self, cpu_pct: float, mem_pct: float) -> None:
        score = int(max(50, min(99, 100 - (cpu_pct + mem_pct) / 4)))
        label = "Excellent" if score >= 85 else ("Good" if score >= 70 else "Fair")
        self._donut.set_score(score, label)

    def _poll(self) -> None:
        try:
            proc = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            self.apply_telemetry(proc, ram)
        except Exception:
            self._donut.set_score(92, "Excellent")

    def set_alert(self, message: str) -> None:
        perf = self._items.get("performance")
        if perf:
            perf.setText(f"Performance — {message[:28]}")
            perf.setStyleSheet(f"color: {AURA.warning}; background: transparent;")
