"""Premium holographic HUD widgets for the mission control shell."""

from __future__ import annotations

import math
import random
import shutil
import time
from collections import deque
from datetime import datetime
from typing import Callable

import psutil
import pyqtgraph as pg
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from girlfriend.ui.girlfriend_animation import GirlfriendAnimationWidget
from girlfriend.ui.shell.holographic.components import (
    NeonSpeechWaveformWidget,
    WireframeGlobe,
)
from girlfriend.ui.shell.holographic.items import RadarScanWidget
from girlfriend.ui.themes.holographic_tokens import HOLO


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def _heading_font(size: int = 10, bold: bool = True) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(HOLO.font_heading, size, weight)


def _draw_cyan_heart(painter: QPainter, cx: float, cy: float, size: float) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    w = size
    h = size
    top = cy - h * 0.35
    path.moveTo(cx, top + h * 0.28)
    path.cubicTo(cx - w * 0.5, top - h * 0.05, cx - w * 0.5, top + h * 0.45, cx, top + h * 0.78)
    path.cubicTo(cx + w * 0.5, top + h * 0.45, cx + w * 0.5, top - h * 0.05, cx, top + h * 0.28)
    glow = _color(HOLO.primary, 80)
    painter.setPen(QPen(glow, 3.0))
    painter.setBrush(QBrush(_color(HOLO.primary, 140)))
    painter.drawPath(path)
    painter.setPen(QPen(_color(HOLO.primary), 1.5))
    painter.setBrush(QBrush(_color(HOLO.primary, 200)))
    painter.drawPath(path)
    painter.restore()


class HeaderLogoWidget(QWidget):
    """Header block: cyan heart logo + title + subtitle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(56)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(HOLO.space_sm)

        self._logo = _LogoHeartWidget(self)
        self._logo.setFixedSize(52, 52)
        layout.addWidget(self._logo)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self._title = QLabel("SUPER GIRLFRIEND", self)
        self._title.setFont(_heading_font(14))
        self._title.setStyleSheet(f"color: {HOLO.text_primary}; letter-spacing: 2px;")
        self._subtitle = QLabel("MISSION CONTROL INTERFACE", self)
        self._subtitle.setFont(_heading_font(8))
        self._subtitle.setStyleSheet(
            f"color: {HOLO.text_muted}; letter-spacing: 3px;"
        )
        text_col.addWidget(self._title)
        text_col.addWidget(self._subtitle)
        layout.addLayout(text_col)
        layout.addStretch()


class _LogoHeartWidget(QWidget):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        _draw_cyan_heart(painter, self.width() / 2.0, self.height() / 2.0, 28.0)


class LiveClockWidget(QWidget):
    """Red LIVE pill plus digital clock (HH:MM:SS AM/PM)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(HOLO.space_xs)

        self._live = QLabel("LIVE", self)
        self._live.setFont(_heading_font(8))
        self._live.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._live.setFixedHeight(22)
        self._live.setMinimumWidth(48)
        self._live.setStyleSheet(
            f"""
            background: {HOLO.danger};
            color: {HOLO.text_primary};
            border-radius: 11px;
            padding: 0 10px;
            letter-spacing: 2px;
            """
        )

        self._clock = QLabel(self)
        self._clock.setFont(_heading_font(11))
        self._clock.setStyleSheet(f"color: {HOLO.primary}; letter-spacing: 1px;")

        layout.addWidget(self._live)
        layout.addWidget(self._clock)

        self._tick()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    def _tick(self) -> None:
        self._clock.setText(datetime.now().strftime("%I:%M:%S %p"))


class AvatarStatusBar(QWidget):
    """Three-segment status strip: STATUS, MODE, UPTIME."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "AI COMPANION"
        self._start = time.monotonic()
        self.setMinimumHeight(32)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(HOLO.space_xs, 4, HOLO.space_xs, 4)
        layout.setSpacing(HOLO.space_sm)

        self._status_lbl = self._make_segment("STATUS", "ACTIVE", HOLO.success)
        self._mode_lbl = self._make_segment("MODE", self._mode, HOLO.primary)
        self._uptime_lbl = self._make_segment("UPTIME", "00:00:00", HOLO.text_muted)

        layout.addWidget(self._status_lbl, 1)
        layout.addWidget(self._mode_lbl, 1)
        layout.addWidget(self._uptime_lbl, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_uptime)
        self._timer.start(1000)
        self._update_uptime()

    def _make_segment(self, label: str, value: str, accent: str) -> QLabel:
        lbl = QLabel(f"{label}: <span style='color:{accent};'>{value}</span>", self)
        lbl.setFont(_heading_font(7))
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setStyleSheet(f"color: {HOLO.text_muted}; letter-spacing: 1px;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return lbl

    def set_mode(self, mode: str) -> None:
        self._mode = mode.upper()
        self._mode_lbl.setText(
            f"MODE: <span style='color:{HOLO.primary};'>{self._mode}</span>"
        )

    def _update_uptime(self) -> None:
        elapsed = int(time.monotonic() - self._start)
        h, rem = divmod(elapsed, 3600)
        m, s = divmod(rem, 60)
        text = f"{h:02d}:{m:02d}:{s:02d}"
        self._uptime_lbl.setText(
            f"UPTIME: <span style='color:{HOLO.text_muted};'>{text}</span>"
        )


class AvatarPedestalWidget(QWidget):
    """Hero avatar on a holographic pedestal with waveform and status bar."""

    def __init__(
        self,
        parent: QWidget | None = None,
        hero_factory: Callable[[QWidget], QWidget] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 520)
        self._phase = 0.0
        self._particles: list[list[float]] = [
            [random.uniform(-0.4, 0.4), random.uniform(0.1, 0.9), random.uniform(0.3, 1.0)]
            for _ in range(12)
        ]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(HOLO.space_xs)

        self._stage = _PedestalStage(self)
        factory = hero_factory or (lambda p: GirlfriendAnimationWidget(p))
        self.hero = factory(self._stage)
        self._stage.set_hero(self.hero)
        layout.addWidget(self._stage, 1)

        self.waveform = NeonSpeechWaveformWidget(self)
        layout.addWidget(self.waveform)

        self.status_bar = AvatarStatusBar(self)
        layout.addWidget(self.status_bar)

        self._anim = QTimer(self)
        self._anim.timeout.connect(self._tick)
        self._anim.start(33)

    def _tick(self) -> None:
        self._phase += 0.06
        self._stage.set_float_offset(math.sin(self._phase) * 6.0)
        for p in self._particles:
            p[1] -= 0.004
            if p[1] < 0.0:
                p[0] = random.uniform(-0.45, 0.45)
                p[1] = random.uniform(0.85, 1.0)
                p[2] = random.uniform(0.3, 1.0)
        self._stage.set_particles(self._particles)
        self._stage.update()


class _PedestalStage(QWidget):
    """Paint halo, particles, rings; host the hero widget."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hero: QWidget | None = None
        self._float_y = 0.0
        self._particles: list[list[float]] = []
        self.setStyleSheet("background: transparent;")

    def set_hero(self, hero: QWidget) -> None:
        self._hero = hero
        hero.setParent(self)

    def set_float_offset(self, offset: float) -> None:
        self._float_y = offset
        if self._hero is not None:
            self._hero.move(
                max(0, (self.width() - self._hero.width()) // 2),
                max(0, int(self.height() * 0.08 + self._float_y)),
            )

    def set_particles(self, particles: list[list[float]]) -> None:
        self._particles = particles

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._hero is not None:
            hero_h = int(self.height() * 0.68)
            hero_w = int(self.width() * 0.78)
            self._hero.setGeometry(
                (self.width() - hero_w) // 2,
                int(self.height() * 0.04 + self._float_y),
                hero_w,
                hero_h,
            )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h * 0.42

        halo = QRadialGradient(cx, cy, min(w, h) * 0.48)
        halo.setColorAt(0.0, _color(HOLO.secondary, 35))
        halo.setColorAt(0.35, _color(HOLO.primary, 18))
        halo.setColorAt(1.0, _color(HOLO.bg_deep, 0))
        painter.setBrush(QBrush(halo))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), min(w, h) * 0.44, min(w, h) * 0.44)

        for px, py, alpha in self._particles[:6]:
            x = cx + px * w * 0.35
            y = h * (1.0 - py)
            size = 4.0 + alpha * 4.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_color(HOLO.accent, int(alpha * 180)))
            _draw_cyan_heart(painter, x, y, size * 0.6)

        base_y = h * 0.90
        for idx, rf in enumerate((0.50, 0.68, 0.86)):
            ring_w = w * rf
            ring_h = ring_w * 0.11
            alpha = 150 - idx * 35
            color = HOLO.primary if idx % 2 == 0 else HOLO.secondary
            painter.setPen(QPen(_color(color, alpha), 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(
                QRectF(cx - ring_w / 2.0, base_y - ring_h / 2.0, ring_w, ring_h)
            )
            painter.setPen(QPen(_color(color, alpha // 2), 1.0))
            painter.drawEllipse(
                QRectF(cx - ring_w / 2.0 + 2, base_y - ring_h / 2.0 + 1, ring_w - 4, ring_h - 2)
            )


class _AnimatedCounter:
    def __init__(self, value: int = 0) -> None:
        self.display = float(value)
        self.target = float(value)

    def set_target(self, value: int) -> None:
        self.target = float(value)

    def tick(self) -> bool:
        diff = self.target - self.display
        if abs(diff) < 0.5:
            self.display = self.target
            return False
        self.display += diff * 0.18
        return True


class GlobeStatsRow(QWidget):
    """SATELLITES / NODES / LINKS row with animated counters."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(48)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(HOLO.space_xs, 4, HOLO.space_xs, 4)
        layout.setSpacing(HOLO.space_md)

        self._counters = {
            "SATELLITES": _AnimatedCounter(24),
            "NODES": _AnimatedCounter(1048),
            "LINKS": _AnimatedCounter(8192),
        }
        self._suffix = {
            "SATELLITES": "ACTIVE",
            "NODES": "ONLINE",
            "LINKS": "SECURE",
        }
        self._labels: dict[str, QLabel] = {}

        for name in self._counters:
            lbl = QLabel(self)
            lbl.setFont(_heading_font(7))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {HOLO.text_muted}; letter-spacing: 1px;")
            self._labels[name] = lbl
            layout.addWidget(lbl, 1)

        self._refresh_labels()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(40)

        self._drift = QTimer(self)
        self._drift.timeout.connect(self._random_drift)
        self._drift.start(3200)

    def _refresh_labels(self) -> None:
        for name, counter in self._counters.items():
            val = int(counter.display)
            formatted = f"{val:,}" if val >= 1000 else str(val)
            suffix = self._suffix.get(name, "")
            self._labels[name].setText(
                f"<span style='color:{HOLO.text_muted}; font-size:8px; letter-spacing:1px;'>"
                f"{name}</span><br>"
                f"<span style='color:{HOLO.primary}; font-size:13px; font-weight:bold;'>"
                f"{formatted}</span>"
                f"<span style='color:{HOLO.text_muted}; font-size:8px;'> {suffix}</span>"
            )
            self._labels[name].setTextFormat(Qt.TextFormat.RichText)

    def _animate(self) -> None:
        changed = any(c.tick() for c in self._counters.values())
        if changed:
            self._refresh_labels()

    def _random_drift(self) -> None:
        self._counters["SATELLITES"].set_target(
            max(20, min(28, int(self._counters["SATELLITES"].target) + random.randint(-1, 1)))
        )
        self._counters["NODES"].set_target(
            max(1000, min(1100, int(self._counters["NODES"].target) + random.randint(-8, 12)))
        )
        self._counters["LINKS"].set_target(
            max(8000, min(8400, int(self._counters["LINKS"].target) + random.randint(-40, 60)))
        )


class EnhancedWireframeGlobe(WireframeGlobe):
    """Wireframe globe with blinking nodes, arcs, and orbiting particles."""

    _NODE_COUNT = 14
    _PARTICLE_COUNT = 8

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._blink_phase = 0.0
        self._orbit_angle = 0.0
        self._nodes: list[tuple[float, float, float]] = []
        self._arcs: list[tuple[int, int]] = []
        self._particles: list[float] = [
            random.uniform(0.0, 360.0) for _ in range(self._PARTICLE_COUNT)
        ]
        self._init_nodes()

        self._fx_timer = QTimer(self)
        self._fx_timer.timeout.connect(self._tick_fx)
        self._fx_timer.start(50)

    def _init_nodes(self) -> None:
        self._nodes.clear()
        for _ in range(self._NODE_COUNT):
            lat = random.uniform(-60, 60)
            lon = random.uniform(0, 360)
            self._nodes.append((lat, lon, random.uniform(0.4, 1.0)))
        self._arcs = [
            (random.randint(0, self._NODE_COUNT - 1), random.randint(0, self._NODE_COUNT - 1))
            for _ in range(6)
        ]

    def _tick_fx(self) -> None:
        self._blink_phase += 0.12
        self._orbit_angle = (self._orbit_angle + 2.5) % 360.0
        for i in range(len(self._particles)):
            self._particles[i] = (self._particles[i] + 1.8 + i * 0.2) % 360.0
        self.update()

    def _project(self, lat: float, lon: float, r: float, cx: float, cy: float) -> tuple[QPointF, float]:
        lat_rad = math.radians(lat)
        lon_rad = math.radians(lon + self.angle_y)
        lat_r = r * math.cos(lat_rad)
        x3 = lat_r * math.cos(lon_rad)
        y3 = r * math.sin(lat_rad)
        z3 = lat_r * math.sin(lon_rad)
        tilt_rad = math.radians(self.angle_x)
        x_rot = x3
        y_rot = y3 * math.cos(tilt_rad) - z3 * math.sin(tilt_rad)
        z_rot = y3 * math.sin(tilt_rad) + z3 * math.cos(tilt_rad)
        return QPointF(cx + x_rot, cy - y_rot), z_rot

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r = min(self.width(), self.height()) / 2.0 - 8.0

        projected: list[tuple[QPointF, float, float]] = []
        for lat, lon, intensity in self._nodes:
            pt, z = self._project(lat, lon, r, cx, cy)
            projected.append((pt, z, intensity))

        for i, j in self._arcs:
            if i >= len(projected) or j >= len(projected):
                continue
            p1, z1, _ = projected[i]
            p2, z2, _ = projected[j]
            if z1 < 0 or z2 < 0:
                continue
            alpha = int(80 + 60 * (0.5 + 0.5 * math.sin(self._blink_phase + i)))
            painter.setPen(QPen(_color(HOLO.secondary, alpha), 1.2))
            painter.drawLine(p1, p2)

        for idx, (pt, z, intensity) in enumerate(projected):
            if z < 0:
                continue
            blink = 0.5 + 0.5 * math.sin(self._blink_phase * 2.0 + idx * 0.7)
            alpha = int(120 + 135 * blink * intensity)
            size = 3.0 + blink * 3.0 * intensity
            painter.setPen(QPen(_color(HOLO.primary, alpha), 1.0))
            painter.setBrush(_color(HOLO.primary, int(alpha * 0.7)))
            painter.drawEllipse(pt, size, size)

        for idx, angle in enumerate(self._particles):
            orbit_r = r * (1.08 + 0.06 * math.sin(idx))
            rad = math.radians(angle + self._orbit_angle)
            px = cx + orbit_r * math.cos(rad)
            py = cy + orbit_r * 0.35 * math.sin(rad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_color(HOLO.accent, 200))
            painter.drawEllipse(QPointF(px, py), 2.5, 2.5)


class TelemetryGlobePremiumWidget(QWidget):
    """Vertical stack: enhanced globe plus animated stats row."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(220, 260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(HOLO.space_xs)

        self.globe = EnhancedWireframeGlobe(self)
        self.globe.setMinimumSize(200, 200)
        self.stats = GlobeStatsRow(self)

        layout.addWidget(self.globe, 1)
        layout.addWidget(self.stats)


class RadarStatsWidget(QWidget):
    """Radar telemetry labels with live scan metrics."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._objects = 0
        self._threats = 0
        self._systems = "NOMINAL"
        self._scan_rate = 100.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(HOLO.space_sm, HOLO.space_sm, HOLO.space_sm, HOLO.space_sm)
        layout.setSpacing(HOLO.space_sm)

        self._object_lbl = self._add_stat(layout, "OBJECTS DETECTED", "0")
        self._threat_lbl = self._add_stat(layout, "THREATS", str(self._threats))
        self._systems_lbl = self._add_stat(layout, "SYSTEMS", self._systems)
        self._scan_lbl = self._add_stat(layout, "SCAN RATE", f"{self._scan_rate:.0f}%")
        layout.addStretch()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._jitter)
        self._timer.start(1800)

    def _add_stat(self, layout: QVBoxLayout, label: str, value: str) -> QLabel:
        lbl = QLabel(f"{label}<br><span style='color:{HOLO.primary}; font-size:14px;'>{value}</span>", self)
        lbl.setFont(_heading_font(7))
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setStyleSheet(f"color: {HOLO.text_muted}; letter-spacing: 1px;")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)
        return lbl

    def set_object_count(self, count: int) -> None:
        self._objects = max(0, int(count))
        self._object_lbl.setText(
            f"OBJECTS DETECTED<br>"
            f"<span style='color:{HOLO.primary}; font-size:14px;'>{self._objects}</span>"
        )

    def _jitter(self) -> None:
        self._scan_rate = max(96.0, min(100.0, self._scan_rate + random.uniform(-1.5, 1.5)))
        self._threat_lbl.setText(
            f"THREATS<br><span style='color:{HOLO.danger}; font-size:14px;'>{self._threats}</span>"
        )
        self._systems_lbl.setText(
            f"SYSTEMS<br><span style='color:{HOLO.success}; font-size:14px;'>{self._systems}</span>"
        )
        self._scan_lbl.setText(
            f"SCAN RATE<br><span style='color:{HOLO.primary}; font-size:14px;'>{self._scan_rate:.0f}%</span>"
        )


class RadarPanelWidget(QWidget):
    """Radar scan visual (65%) plus stats column (35%)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 160)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(HOLO.space_xs)

        self.radar = RadarScanWidget(self)
        self.stats = RadarStatsWidget(self)
        layout.addWidget(self.radar, 58)
        layout.addWidget(self.stats, 42)

        self._sync = QTimer(self)
        self._sync.timeout.connect(self._sync_stats)
        self._sync.start(500)
        self._sync_stats()

    def _sync_stats(self) -> None:
        self.stats.set_object_count(len(self.radar.blips))


class MiniGaugeWidget(QWidget):
    """Compact pyqtgraph gauge with label and value readout."""

    def __init__(
        self,
        label: str,
        color: str = HOLO.primary,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._label_text = label
        self._color = color
        self._value = 0.0
        self._data: deque[float] = deque([0.0] * 30, maxlen=30)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        header = QHBoxLayout()
        self._title = QLabel(label, self)
        self._title.setFont(_heading_font(7))
        self._title.setStyleSheet(f"color: {HOLO.text_muted}; letter-spacing: 1px;")
        self._readout = QLabel("0%", self)
        self._readout.setFont(_heading_font(8))
        self._readout.setStyleSheet(f"color: {color};")
        header.addWidget(self._title)
        header.addStretch()
        header.addWidget(self._readout)
        layout.addLayout(header)

        self.plot = pg.PlotWidget(self)
        self.plot.setBackground(None)
        self.plot.setMinimumHeight(52)
        self.plot.setMaximumHeight(72)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.setMenuEnabled(False)
        item = self.plot.getPlotItem()
        item.showGrid(x=True, y=True, alpha=0.12)
        item.getAxis("bottom").setStyle(showValues=False)
        item.getAxis("left").setStyle(showValues=False)
        item.getAxis("bottom").setPen(pg.mkPen(_color(HOLO.primary, 40)))
        item.getAxis("left").setPen(pg.mkPen(_color(HOLO.primary, 40)))
        item.setYRange(0, 100, padding=0)

        rgb = _color(color)
        self._curve = self.plot.plot(
            list(self._data),
            pen=pg.mkPen(color=(rgb.red(), rgb.green(), rgb.blue()), width=1.5),
            fillLevel=0,
            fillBrush=(rgb.red(), rgb.green(), rgb.blue(), 30),
        )
        layout.addWidget(self.plot, 1)

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self._readout.setText(f"{int(self._value)}%")
        self._data.append(self._value)
        self._curve.setData(list(self._data))


class SystemGaugeWidget(QWidget):
    """2×2 grid of CPU / RAM / GPU / DISK mini gauges."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(HOLO.space_xs)

        self.cpu = MiniGaugeWidget("CPU", HOLO.primary, self)
        self.ram = MiniGaugeWidget("RAM", HOLO.secondary, self)
        self.gpu = MiniGaugeWidget("GPU", HOLO.accent, self)
        self.disk = MiniGaugeWidget("DISK", HOLO.success, self)

        layout.addWidget(self.cpu, 0, 0)
        layout.addWidget(self.ram, 0, 1)
        layout.addWidget(self.gpu, 1, 0)
        layout.addWidget(self.disk, 1, 1)

        self._gpu_load = 22.0
        self._poll()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1000)

    def _poll(self) -> None:
        try:
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
        except Exception:
            cpu = 0.0
            ram = 0.0

        self._gpu_load = max(
            5.0,
            min(95.0, self._gpu_load + random.uniform(-8.0, 8.0)),
        )

        try:
            _, _, free = shutil.disk_usage("c:\\")
            total = shutil.disk_usage("c:\\").total
            disk_pct = 100.0 - (free / total * 100.0) if total else 0.0
        except Exception:
            disk_pct = 0.0

        self.cpu.set_value(cpu)
        self.ram.set_value(ram)
        self.gpu.set_value(self._gpu_load)
        self.disk.set_value(disk_pct)


class VoiceAssistButton(QPushButton):
    """Beveled assist button with embedded compact waveform strip."""

    def __init__(
        self,
        text: str = "VOICE ASSIST",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.setMinimumSize(140, 44)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._samples: deque[float] = deque([0.05] * 32, maxlen=32)
        self._level = 0.0

        self._wave_timer = QTimer(self)
        self._wave_timer.timeout.connect(self._tick_wave)
        self._wave_timer.start(40)

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))

    def _tick_wave(self) -> None:
        idle = 0.04 + 0.02 * math.sin(time.monotonic() * 3.0)
        drive = max(idle, self._level)
        sample = max(0.02, min(1.0, drive + random.uniform(-0.03, 0.03)))
        self._samples.append(sample)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 8.0
        accent = _color(HOLO.primary)

        path = QPainterPath()
        path.moveTo(0.0, bevel)
        path.lineTo(bevel, 0.0)
        path.lineTo(w - bevel, 0.0)
        path.lineTo(w, bevel)
        path.lineTo(w, h - bevel)
        path.lineTo(w - bevel, h)
        path.lineTo(bevel, h)
        path.lineTo(0.0, h - bevel)
        path.closeSubpath()

        hovered = self.underMouse()
        pressed = self.isDown()
        if pressed:
            bg = _color(HOLO.primary, 90)
        elif hovered:
            bg = _color(HOLO.bg_mid, 220)
        else:
            bg = _color(HOLO.bg_deep, 200)
        painter.fillPath(path, bg)

        pen_color = _color(HOLO.secondary) if hovered else accent
        painter.setPen(QPen(pen_color, 2.0 if hovered else 1.5))
        painter.drawPath(path)

        wave_top = h * 0.58
        wave_h = h * 0.28
        wave_rect = QRectF(bevel + 6, wave_top, w - bevel * 2 - 12, wave_h)
        grad = QLinearGradient(wave_rect.left(), 0, wave_rect.right(), 0)
        grad.setColorAt(0.0, _color(HOLO.primary, 40))
        grad.setColorAt(1.0, _color(HOLO.accent, 40))
        painter.fillRect(wave_rect, grad)

        samples = list(self._samples)
        if len(samples) >= 2:
            step = wave_rect.width() / float(len(samples) - 1)
            mid = wave_rect.center().y()
            wave_path = QPainterPath()
            for i, amp in enumerate(samples):
                x = wave_rect.left() + i * step
                y = mid - amp * (wave_h * 0.42)
                if i == 0:
                    wave_path.moveTo(x, y)
                else:
                    wave_path.lineTo(x, y)
            painter.setPen(QPen(accent, 1.5))
            painter.drawPath(wave_path)

        painter.setFont(_heading_font(8))
        painter.setPen(_color(HOLO.text_primary))
        text_rect = QRectF(0, 6, w, h * 0.42)
        painter.drawText(text_rect, int(Qt.AlignmentFlag.AlignCenter), self.text())


__all__ = [
    "AvatarPedestalWidget",
    "AvatarStatusBar",
    "EnhancedWireframeGlobe",
    "GlobeStatsRow",
    "HeaderLogoWidget",
    "LiveClockWidget",
    "MiniGaugeWidget",
    "RadarPanelWidget",
    "RadarStatsWidget",
    "SystemGaugeWidget",
    "TelemetryGlobePremiumWidget",
    "VoiceAssistButton",
]
