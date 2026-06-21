"""Reusable holographic HUD widgets (panels, telemetry, globe)."""

from __future__ import annotations

import math
import random
import shutil
import time
from typing import TYPE_CHECKING, Literal

import psutil
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QPointF, QTimer, QEvent
from PyQt6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import (
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from girlfriend.services.events import EventLogEntry
from girlfriend.services.module_registry import ModuleRegistry
from girlfriend.ui.themes.holographic_tokens import HOLO

if TYPE_CHECKING:
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class BeveledNeonPanel(QWidget):
    """Frosted glass panel with beveled corners, reduced glow, and inner depth."""

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        border_color: QColor | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.border_color = border_color or QColor(HOLO.primary)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(HOLO.space_sm, 45, HOLO.space_sm, HOLO.space_sm)
        self.main_layout.setSpacing(0)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("PanelTitle")
        self.title_label.setFont(QFont(HOLO.font_heading, 9, QFont.Weight.Bold))
        self.title_label.setStyleSheet(
            f"color: {HOLO.text_primary}; background: transparent; letter-spacing: 1px;"
        )
        self.title_label.setGeometry(HOLO.space_sm + 4, 15, 300, 20)

        self.body = QWidget(self)
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.body)

        self.glow = QGraphicsDropShadowEffect(self)
        self.glow.setBlurRadius(12)
        self.glow.setColor(QColor(self.border_color.red(), self.border_color.green(), self.border_color.blue(), 80))
        self.glow.setOffset(0, 0)
        self.setGraphicsEffect(self.glow)

        self._flicker = 1.0
        self._hovered = False
        self._proxy_mode = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._flicker_timer = QTimer(self)
        self._flicker_timer.timeout.connect(self._tick_flicker)
        self._flicker_timer.start(250)

    def set_proxy_mode(self, enabled: bool) -> None:
        """Disable QGraphicsDropShadowEffect when embedded via QGraphicsProxyWidget."""
        self._proxy_mode = enabled
        if enabled:
            self.setGraphicsEffect(None)
        else:
            self.setGraphicsEffect(self.glow)

    def enterEvent(self, event: QEvent) -> None:
        self._hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self._flicker = 1.0
        if not self._proxy_mode:
            self.glow.setBlurRadius(12)
        super().leaveEvent(event)

    def _tick_flicker(self) -> None:
        if not self._hovered:
            self._flicker = 1.0
            return
        self._flicker = random.uniform(0.82, 1.0)
        if not self._proxy_mode:
            blur = int(12 + self._flicker * 8)
            self.glow.setBlurRadius(blur)
            c = self.border_color
            self.glow.setColor(QColor(c.red(), c.green(), c.blue(), int(100 * self._flicker)))
        self.update()

    def set_body_widget(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 15.0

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

        fill = QColor(5, 7, 13, 210)
        painter.fillPath(path, fill)

        inner = QLinearGradient(0, 0, 0, h)
        inner.setColorAt(0.0, QColor(255, 255, 255, 18))
        inner.setColorAt(0.08, QColor(255, 255, 255, 0))
        inner.setColorAt(0.92, QColor(0, 0, 0, 40))
        inner.setColorAt(1.0, QColor(0, 0, 0, 70))
        painter.fillPath(path, inner)

        painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        painter.drawPath(path)

        bc = self.border_color
        border_alpha = int((140 if self._hovered else 90) * self._flicker)
        flicker_color = QColor(bc.red(), bc.green(), bc.blue(), border_alpha)
        pen_glow = QPen(flicker_color, 1.8 if self._hovered else 1.2)
        painter.setPen(pen_glow)
        painter.drawLine(QPointF(0.0, bevel), QPointF(bevel, 0.0))
        painter.drawLine(QPointF(w - bevel, 0.0), QPointF(w, bevel))
        painter.drawLine(QPointF(0.0, h - bevel), QPointF(bevel, h))
        painter.drawLine(QPointF(w - bevel, h), QPointF(w, h - bevel))

        painter.setPen(QPen(flicker_color, 1.0))
        painter.drawLine(QPointF(20, 38), QPointF(w - 20, 38))


class NeonSpeechWaveformWidget(QWidget):
    """Smooth neon oscilloscope waveform driven by live TTS output level."""

    _NEON_CYAN = QColor(0, 243, 255)
    _NEON_MAGENTA = QColor(255, 0, 255)
    _NEON_GREEN = QColor(0, 255, 120)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._samples: list[float] = [0.04] * 96
        self._target_level = 0.0
        self._smooth_level = 0.0
        self.setMinimumHeight(52)
        self.setMaximumHeight(72)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        self._smooth_level += (self._target_level - self._smooth_level) * 0.38
        idle = 0.03 + 0.015 * math.sin(time.monotonic() * 2.4)
        drive = max(idle, self._smooth_level)
        jitter = random.uniform(-0.04, 0.04) * drive
        sample = max(0.02, min(1.0, drive + jitter))
        self._samples.pop(0)
        self._samples.append(sample)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        mid_y = h * 0.55

        bg = QLinearGradient(0, 0, w, 0)
        bg.setColorAt(0.0, QColor(0, 243, 255, 18))
        bg.setColorAt(0.5, QColor(255, 0, 255, 24))
        bg.setColorAt(1.0, QColor(0, 255, 120, 18))
        painter.fillRect(self.rect(), bg)

        painter.setPen(QPen(QColor(0, 243, 255, 35), 1.0))
        painter.drawLine(QPointF(0, mid_y), QPointF(w, mid_y))

        n = len(self._samples)
        if n < 2:
            return

        step = w / float(n - 1)
        path = QPainterPath()
        for i, amp in enumerate(self._samples):
            x = i * step
            y = mid_y - amp * (h * 0.42)
            if i == 0:
                path.moveTo(x, y)
            else:
                prev_x = (i - 1) * step
                prev_y = mid_y - self._samples[i - 1] * (h * 0.42)
                cx = (prev_x + x) / 2.0
                path.cubicTo(cx, prev_y, cx, y, x, y)

        glow_pen = QPen(self._NEON_CYAN, 4.0)
        glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        glow_color = QColor(self._NEON_CYAN)
        glow_color.setAlpha(55)
        glow_pen.setColor(glow_color)
        painter.setPen(glow_pen)
        painter.drawPath(path)

        line_grad = QLinearGradient(0, 0, w, 0)
        line_grad.setColorAt(0.0, self._NEON_CYAN)
        line_grad.setColorAt(0.45, self._NEON_MAGENTA)
        line_grad.setColorAt(1.0, self._NEON_GREEN)
        core_pen = QPen(QBrush(line_grad), 2.0)
        core_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(core_pen)
        painter.drawPath(path)

        fill_path = QPainterPath(path)
        fill_path.lineTo(w, mid_y)
        fill_path.lineTo(0, mid_y)
        fill_path.closeSubpath()
        fill_grad = QLinearGradient(0, mid_y - h * 0.45, 0, mid_y)
        fill_grad.setColorAt(0.0, QColor(0, 243, 255, 70))
        fill_grad.setColorAt(1.0, QColor(0, 243, 255, 0))
        painter.fillPath(fill_path, fill_grad)


class BeveledButton(QPushButton):
    """Premium push button with primary / secondary / ghost tiers."""

    def __init__(
        self,
        text: str,
        parent: QWidget | None = None,
        accent_color: QColor | None = None,
        *,
        variant: Literal["primary", "secondary", "ghost"] = "secondary",
        glitch_hover: bool = False,
    ) -> None:
        super().__init__(text, parent)
        self.accent_color = accent_color or QColor(HOLO.primary)
        self._variant = variant
        self._glitch_hover = glitch_hover and variant != "ghost"
        self.setMinimumSize(120, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hover_scale = 1.0
        self._scale_target = 1.0
        self._scale_timer = QTimer(self)
        self._scale_timer.timeout.connect(self._tick_scale)
        self._scale_timer.start(16)
        self._glitch_timer = QTimer(self)
        self._glitch_timer.timeout.connect(self._glitch_tick)
        self._glitch_border = self.accent_color
        self._glitch_offset = QPointF(0.0, 0.0)
        self._glitch_palette = (
            QColor(HOLO.primary),
            QColor(HOLO.secondary),
            QColor(HOLO.success),
            QColor("#FFAA00"),
            QColor(HOLO.danger),
        )

    def _tick_scale(self) -> None:
        diff = self._scale_target - self._hover_scale
        if abs(diff) < 0.005:
            self._hover_scale = self._scale_target
            return
        self._hover_scale += diff * 0.22
        self.update()

    def enterEvent(self, event: QEvent) -> None:
        if self._variant == "secondary":
            self._scale_target = 1.05
        if self._glitch_hover:
            self._glitch_timer.start(55)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._scale_target = 1.0
        self._glitch_timer.stop()
        self._glitch_border = self.accent_color
        self._glitch_offset = QPointF(0.0, 0.0)
        super().leaveEvent(event)

    def _glitch_tick(self) -> None:
        self._glitch_border = random.choice(self._glitch_palette)
        if random.random() < 0.35:
            self._glitch_offset = QPointF(
                random.choice((-1.5, 0.0, 1.5)),
                random.choice((-1.0, 0.0, 1.0)),
            )
        else:
            self._glitch_offset = QPointF(0.0, 0.0)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 8.0
        ox = self._glitch_offset.x()
        oy = self._glitch_offset.y()
        scale = self._hover_scale
        cx, cy = w / 2.0, h / 2.0
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.translate(-cx, -cy)

        path = QPainterPath()
        path.moveTo(ox + 0.0, oy + bevel)
        path.lineTo(ox + bevel, oy + 0.0)
        path.lineTo(ox + w - bevel, oy + 0.0)
        path.lineTo(ox + w, oy + bevel)
        path.lineTo(ox + w, oy + h - bevel)
        path.lineTo(ox + w - bevel, oy + h)
        path.lineTo(ox + bevel, oy + h)
        path.lineTo(ox + 0.0, oy + h - bevel)
        path.closeSubpath()

        hovered = self.underMouse()
        pressed = self.isDown()

        if self._variant == "primary":
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor(HOLO.primary))
            grad.setColorAt(1.0, QColor(HOLO.secondary))
            bg = grad
            if pressed:
                painter.fillPath(path, QColor(10, 14, 24, 220))
            else:
                painter.fillPath(path, bg)
            if hovered and not pressed:
                glow = QPen(QColor(HOLO.primary), 3.0)
                glow.setColor(QColor(HOLO.primary.red(), HOLO.primary.green(), HOLO.primary.blue(), 60))
                painter.setPen(glow)
                painter.drawPath(path.translated(0, 0))
        elif self._variant == "ghost":
            painter.fillPath(path, QColor(0, 0, 0, 0))
        elif pressed:
            painter.fillPath(path, QColor(20, 30, 50, 220))
        elif hovered:
            painter.fillPath(path, QColor(20, 30, 50, 180))
        else:
            painter.fillPath(path, QColor(10, 14, 24, 120))

        if hovered and self._glitch_hover:
            pen_color = self._glitch_border
            if random.random() < 0.2:
                ghost = QColor(random.choice(self._glitch_palette))
                ghost.setAlpha(90)
                painter.setPen(QPen(ghost, 1.8))
                painter.drawPath(path.translated(1.5, -0.5))
        elif hovered and self._variant == "primary":
            pen_color = QColor(HOLO.text_primary)
        elif hovered:
            pen_color = QColor(HOLO.secondary)
        else:
            pen_color = self.accent_color

        border_w = 2.2 if hovered and self._glitch_hover else (1.8 if self._variant == "primary" else 1.2)
        painter.setPen(QPen(pen_color, border_w))
        painter.drawPath(path)

        corner_pen = QPen(pen_color, 2.0 if hovered else 1.5)
        painter.setPen(corner_pen)
        painter.drawLine(QPointF(ox + 0.0, oy + bevel), QPointF(ox + bevel, oy + 0.0))
        painter.drawLine(QPointF(ox + w - bevel, oy + 0.0), QPointF(ox + w, oy + bevel))
        painter.drawLine(QPointF(ox + 0.0, oy + h - bevel), QPointF(ox + bevel, oy + h))
        painter.drawLine(QPointF(ox + w - bevel, oy + h), QPointF(ox + w, oy + h - bevel))

        painter.setFont(QFont(HOLO.font_heading, 8, QFont.Weight.Bold))
        painter.setPen(QColor(HOLO.text_primary))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class WireframeGlobe(QWidget):
    """Real-time 3D projected rotating wireframe hologram globe."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(100, 100)
        self.angle_y = 0.0
        self.angle_x = 18.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.rotate)
        self.timer.start(40)

    def rotate(self) -> None:
        self.angle_y += 1.0
        if self.angle_y >= 360.0:
            self.angle_y -= 360.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r = min(self.width(), self.height()) / 2.0 - 10.0

        glow = QRadialGradient(cx, cy, r * 1.15)
        glow.setColorAt(0.0, QColor(0, 242, 255, 25))
        glow.setColorAt(0.7, QColor(176, 38, 255, 12))
        glow.setColorAt(1.0, QColor(5, 7, 13, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), r * 1.08, r * 1.08)

        painter.setPen(QPen(QColor(0, 242, 255, 40), 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        front_pen = QPen(QColor(0, 242, 255, 200), 1.1)
        back_pen = QPen(QColor(0, 242, 255, 35), 0.8)
        arc_pen = QPen(QColor(176, 38, 255, 120), 1.0)

        for lat in range(-75, 90, 15):
            lat_rad = math.radians(lat)
            lat_r = r * math.cos(lat_rad)
            lat_y = r * math.sin(lat_rad)
            points_front: list[QPointF] = []
            points_back: list[QPointF] = []

            for lon in range(0, 361, 6):
                lon_rad = math.radians(lon + self.angle_y)
                x3 = lat_r * math.cos(lon_rad)
                y3 = lat_y
                z3 = lat_r * math.sin(lon_rad)

                tilt_rad = math.radians(self.angle_x)
                x_rot = x3
                y_rot = y3 * math.cos(tilt_rad) - z3 * math.sin(tilt_rad)
                z_rot = y3 * math.sin(tilt_rad) + z3 * math.cos(tilt_rad)

                pt = QPointF(cx + x_rot, cy - y_rot)
                if z_rot >= 0:
                    points_front.append(pt)
                else:
                    points_back.append(pt)

            painter.setPen(front_pen)
            self._draw_polyline(painter, points_front)
            painter.setPen(back_pen)
            self._draw_polyline(painter, points_back)

        for lon in range(0, 180, 30):
            points_front = []
            points_back = []
            for lat in range(-90, 91, 5):
                lat_rad = math.radians(lat)
                lon_rad = math.radians(lon + self.angle_y)

                x3 = r * math.cos(lat_rad) * math.cos(lon_rad)
                y3 = r * math.sin(lat_rad)
                z3 = r * math.cos(lat_rad) * math.sin(lon_rad)

                tilt_rad = math.radians(self.angle_x)
                x_rot = x3
                y_rot = y3 * math.cos(tilt_rad) - z3 * math.sin(tilt_rad)
                z_rot = y3 * math.sin(tilt_rad) + z3 * math.cos(tilt_rad)

                pt = QPointF(cx + x_rot, cy - y_rot)
                if z_rot >= 0:
                    points_front.append(pt)
                else:
                    points_back.append(pt)

            painter.setPen(arc_pen if lon % 60 == 0 else front_pen)
            self._draw_polyline(painter, points_front)
            painter.setPen(back_pen)
            self._draw_polyline(painter, points_back)

    def _draw_polyline(self, painter: QPainter, points: list[QPointF]) -> None:
        if len(points) < 2:
            return
        for i in range(len(points) - 1):
            p1 = points[i]
            p2 = points[i + 1]
            if math.hypot(p1.x() - p2.x(), p1.y() - p2.y()) < 40.0:
                painter.drawLine(p1, p2)


class TelemetryGlobeWidget(QWidget):
    """Standalone telemetry globe panel for center-right HUD placement."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(220, 220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        self.globe = WireframeGlobe(self)
        self.globe.setMinimumSize(200, 200)
        layout.addWidget(self.globe, 1)


class DataStreamWidget(QWidget):
    """Matrix-style vertical scrolling event log."""

    _MAX_LINES = 40
    _LINE_HEIGHT = 16

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lines: list[str] = []
        self._scroll_offset = 0.0
        self.setMinimumHeight(80)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.timeout.connect(self._tick_scroll)
        self._scroll_timer.start(40)

        self.push_line("System: HolographicShell initialized")
        self.push_line("EventBus: awaiting telemetry stream")

    def push_line(self, text: str) -> None:
        self._lines.append(text[:120])
        if len(self._lines) > self._MAX_LINES:
            self._lines.pop(0)
        self.update()

    def seed_lines(self, lines: list[str]) -> None:
        for line in lines:
            self.push_line(line)

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.event_logged.connect(self._on_event_logged)

    def _on_event_logged(self, ev: object) -> None:
        if not isinstance(ev, EventLogEntry):
            return
        self.push_line(f"EventBus: {ev.event_type}")

    def _tick_scroll(self) -> None:
        self._scroll_offset += 0.6
        if self._scroll_offset >= self._LINE_HEIGHT:
            self._scroll_offset -= self._LINE_HEIGHT
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 60))

        font = QFont("Consolas", 8)
        painter.setFont(font)
        y = float(self.height()) - self._scroll_offset
        for line in reversed(self._lines):
            y -= self._LINE_HEIGHT
            if y + self._LINE_HEIGHT < 0:
                break
            if y > self.height():
                continue
            color = QColor(0, 255, 120, 200) if "Telemetry" in line else QColor(0, 243, 255, 180)
            painter.setPen(color)
            painter.drawText(8, int(y + self._LINE_HEIGHT - 4), line)


class CommandDeckGlassPanel(QWidget):
    """Semi-transparent glass base plate for the command deck."""

    def __init__(
        self,
        parent: QWidget | None = None,
        border_color: QColor | None = None,
    ) -> None:
        super().__init__(parent)
        self.border_color = border_color or QColor("#00F3FF")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 18.0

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

        painter.fillPath(path, QColor(12, 15, 28, 120))
        bc = self.border_color
        painter.setPen(QPen(QColor(bc.red(), bc.green(), bc.blue(), 80), 1.5))
        painter.drawPath(path)


class CpuRamTelemetryWidget(QWidget):
    """PyQtGraph System Status component."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        info_layout = QHBoxLayout()
        self.cpu_lbl = QLabel("CPU: 0%", self)
        self.ram_lbl = QLabel("RAM: 0%", self)
        for lbl in (self.cpu_lbl, self.ram_lbl):
            lbl.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #e8eaef;")
        info_layout.addWidget(self.cpu_lbl)
        info_layout.addStretch()
        info_layout.addWidget(self.ram_lbl)
        layout.addLayout(info_layout)

        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(None)
        self.plot_widget.getPlotItem().showGrid(x=True, y=True, alpha=0.15)
        self.plot_widget.getPlotItem().getAxis("bottom").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("left").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("bottom").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.getPlotItem().getAxis("left").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)

        self.cpu_data = [0.0] * 50
        self.ram_data = [0.0] * 50
        self.cpu_curve = self.plot_widget.plot(
            self.cpu_data,
            pen=pg.mkPen(color="#00F3FF", width=1.5),
            fillLevel=0,
            fillBrush=(0, 243, 255, 25),
        )
        self.ram_curve = self.plot_widget.plot(
            self.ram_data,
            pen=pg.mkPen(color="#FF00FF", width=1.5),
            fillLevel=0,
            fillBrush=(255, 0, 255, 15),
        )
        layout.addWidget(self.plot_widget, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_stats)
        self.timer.start(1000)

    def poll_stats(self) -> None:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        self.cpu_lbl.setText(f"CPU: {int(cpu)}%")
        self.ram_lbl.setText(f"RAM: {int(ram)}%")
        self.cpu_data.pop(0)
        self.cpu_data.append(cpu)
        self.ram_data.pop(0)
        self.ram_data.append(ram)
        self.cpu_curve.setData(self.cpu_data)
        self.ram_curve.setData(self.ram_data)


class NetworkTelemetryWidget(QWidget):
    """PyQtGraph Network telemetry component."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        info_layout = QHBoxLayout()
        self.down_lbl = QLabel("DOWN: 0.0 Mbps", self)
        self.up_lbl = QLabel("UP: 0.0 Mbps", self)
        for lbl in (self.down_lbl, self.up_lbl):
            lbl.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #e8eaef;")
        info_layout.addWidget(self.down_lbl)
        info_layout.addStretch()
        info_layout.addWidget(self.up_lbl)
        layout.addLayout(info_layout)

        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(None)
        self.plot_widget.getPlotItem().showGrid(x=True, y=True, alpha=0.15)
        self.plot_widget.getPlotItem().getAxis("bottom").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("left").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("bottom").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.getPlotItem().getAxis("left").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)

        self.down_data = [0.0] * 50
        self.up_data = [0.0] * 50
        self.down_curve = self.plot_widget.plot(
            self.down_data,
            pen=pg.mkPen(color="#00F3FF", width=1.5),
            fillLevel=0,
            fillBrush=(0, 243, 255, 25),
        )
        self.up_curve = self.plot_widget.plot(
            self.up_data,
            pen=pg.mkPen(color="#FF00FF", width=1.5),
            fillLevel=0,
            fillBrush=(255, 0, 255, 15),
        )
        layout.addWidget(self.plot_widget, 1)

        net_io = psutil.net_io_counters()
        self.last_recv = net_io.bytes_recv
        self.last_sent = net_io.bytes_sent
        self.last_time = time.time()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_network)
        self.timer.start(1000)

    def poll_network(self) -> None:
        net_io = psutil.net_io_counters()
        curr_time = time.time()
        dt = max(curr_time - self.last_time, 1.0)

        down_bps = (net_io.bytes_recv - self.last_recv) / dt
        up_bps = (net_io.bytes_sent - self.last_sent) / dt

        self.last_recv = net_io.bytes_recv
        self.last_sent = net_io.bytes_sent
        self.last_time = curr_time

        down_mbps = (down_bps * 8.0) / (1024.0 * 1024.0)
        up_mbps = (up_bps * 8.0) / (1024.0 * 1024.0)

        self.down_lbl.setText(f"DOWN: {down_mbps:.1f} Mbps")
        self.up_lbl.setText(f"UP: {up_mbps:.1f} Mbps")

        self.down_data.pop(0)
        self.down_data.append(down_mbps)
        self.up_data.pop(0)
        self.up_data.append(up_mbps)
        self.down_curve.setData(self.down_data)
        self.up_curve.setData(self.up_data)


class DiagnosticsWidget(QWidget):
    """Diagnostics module with system metrics (globe lives in TelemetryGlobeWidget)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(140, 80)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.proc_lbl = QLabel("PROCESSES: 0", self)
        self.temp_lbl = QLabel("SYS TEMP: 39°C", self)
        self.disk_lbl = QLabel("DISK C: 0 GB", self)

        for lbl in (self.proc_lbl, self.temp_lbl, self.disk_lbl):
            lbl.setFont(QFont("Orbitron", 8, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #7a8499; letter-spacing: 1px;")
            layout.addWidget(lbl)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_diagnostics)
        self.timer.start(2000)
        self.poll_diagnostics()

    def poll_diagnostics(self) -> None:
        try:
            self.proc_lbl.setText(f"PROCESSES: {len(psutil.pids())}")
        except Exception:
            pass
        temp = self._read_cpu_temp()
        self.temp_lbl.setText(f"SYS TEMP: {temp}")
        try:
            _, _, free = shutil.disk_usage("c:\\")
            free_gb = free / (1024.0 * 1024.0 * 1024.0)
            self.disk_lbl.setText(f"DISK C: {free_gb:.1f} GB")
        except Exception:
            self.disk_lbl.setText("DISK C: N/A")

    @staticmethod
    def _read_cpu_temp() -> str:
        try:
            temps = psutil.sensors_temperatures()
            if temps:
                for entries in temps.values():
                    for entry in entries:
                        if entry.current is not None:
                            return f"{int(entry.current)}°C"
        except Exception:
            pass
        return "39°C"


class ModuleRegistryDialog(QDialog):
    """Dialog listing and toggling active system plugins."""

    def __init__(self, registry: ModuleRegistry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.setWindowTitle("Module Registry Control")
        self.resize(500, 420)
        self.setStyleSheet("""
            QDialog {
                background-color: #05050c;
                color: #e8eaef;
                border: 2px solid #00F3FF;
            }
            QLabel {
                color: #00F3FF;
                font-weight: bold;
                font-family: Orbitron;
            }
            QListWidget {
                background-color: #0a0a18;
                border: 1px solid rgba(0, 243, 255, 0.4);
                color: #e8eaef;
            }
            QPushButton {
                background-color: #0a1024;
                border: 1.5px solid #00F3FF;
                color: #00F3FF;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #00F3FF;
                color: #05050c;
            }
        """)

        layout = QVBoxLayout(self)
        title = QLabel("SYSTEM CONFIGURATION MATRIX", self)
        title.setFont(QFont("Orbitron", 12))
        layout.addWidget(title)

        self.list_widget = QListWidget(self)
        layout.addWidget(self.list_widget)
        self.update_list()

        btn_row = QHBoxLayout()
        toggle_btn = QPushButton("Toggle Module", self)
        toggle_btn.clicked.connect(self.toggle_module)
        btn_row.addWidget(toggle_btn)
        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def update_list(self) -> None:
        self.list_widget.clear()
        for mod in self.registry.list_module_status():
            state = "ACTIVE" if mod["enabled"] else "INACTIVE"
            text = f"[{mod['kind'].upper()}] {mod['module_id']} — {state}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, mod["module_id"])
            item.setForeground(
                QColor("#00F3FF") if mod["enabled"] else QColor("#7a8499")
            )
            self.list_widget.addItem(item)

    def toggle_module(self) -> None:
        current = self.list_widget.currentItem()
        if current is None:
            return
        mod_id = current.data(Qt.ItemDataRole.UserRole)
        self.registry.set_enabled(mod_id, not self.registry.is_enabled(mod_id))
        self.update_list()
