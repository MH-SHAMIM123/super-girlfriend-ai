"""Native QGraphicsItem HUD elements (scanlines, radar, header frame)."""

from __future__ import annotations

import math
import random
from collections import deque

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject, QWidget

from girlfriend.ui.shell.holographic.layout_spec import (
    DESIGN_H,
    DESIGN_W,
    LayoutSpec,
    Z_BACKGROUND,
    Z_LAYOUT_DEBUG,
    Z_SCANLINE,
    iter_layout_regions,
)


class ScanlineOverlayItem(QGraphicsObject):
    """Full-scene CRT scanline overlay with continuous top-to-bottom sweep."""

    def __init__(self, width: float = DESIGN_W, height: float = DESIGN_H) -> None:
        super().__init__()
        self._width = width
        self._height = height
        self._scroll_y = 0.0
        self._sweep_y = 0.0
        self.setZValue(Z_SCANLINE)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, False)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    def _tick(self) -> None:
        self._scroll_y = (self._scroll_y + 1.0) % 6.0
        self._sweep_y = (self._sweep_y + 2.5) % self._height
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._width, self._height)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        spacing = 3
        for y in range(int(self._scroll_y), int(self._height), spacing):
            painter.fillRect(QRectF(0, y, self._width, 1), QColor(0, 0, 0, 10))

        sweep_h = 4.0
        grad_alpha = 22
        for i in range(int(sweep_h)):
            sy = self._sweep_y + i
            if sy >= self._height:
                continue
            alpha = int(grad_alpha * (1.0 - i / sweep_h))
            painter.drawRect(QRectF(0, sy, self._width, 1), QColor(0, 243, 255, alpha))


def _spawn_radar_blip() -> list[float]:
    return [
        random.uniform(-0.72, 0.72),
        random.uniform(-0.72, 0.72),
        random.uniform(0.35, 1.0),
        random.uniform(0.04, 0.12),
        random.randint(8, 28),
    ]


def _tick_radar_state(angle: float, trail: deque[float], blips: list[list[float]]) -> float:
    angle = (angle + 2.8) % 360.0
    trail.append(angle)
    for blip in blips:
        blip[4] -= 1.0
        if blip[4] <= 0.0:
            blip[0] = random.uniform(-0.72, 0.72)
            blip[1] = random.uniform(-0.72, 0.72)
            blip[2] = random.uniform(0.55, 1.0)
            blip[3] = random.uniform(0.05, 0.14)
            blip[4] = random.randint(10, 36)
        blip[2] = max(0.12, min(1.0, blip[2] + random.uniform(-0.08, 0.08)))
        if random.random() < blip[3]:
            blip[2] = random.uniform(0.75, 1.0)
        blip_angle = math.degrees(math.atan2(blip[1], blip[0]))
        if blip_angle < 0:
            blip_angle += 360.0
        diff = abs(angle - blip_angle)
        diff = min(diff, 360.0 - diff)
        if diff < 10.0:
            blip[2] = 1.0
    return angle


def _paint_radar_scene(
    painter: QPainter,
    width: float,
    height: float,
    angle: float,
    trail: deque[float],
    blips: list[list[float]],
) -> None:
    from girlfriend.ui.themes.holographic_tokens import HOLO

    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    size = min(width, height) - 8.0
    cx = size / 2.0 + max(0.0, (width - size) / 2.0)
    cy = height / 2.0
    r = size / 2.0 - 4.0
    pie_rect = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)

    painter.fillRect(QRectF(0, 0, width, height), QColor(0, 0, 0, 0))

    bg = QColor(4, 10, 22, 185)
    painter.setBrush(QBrush(bg))
    painter.setPen(QPen(QColor(0, 242, 255, 55), 1.2))
    painter.drawEllipse(pie_rect)

    painter.setPen(QPen(QColor(0, 242, 255, 45), 1.0))
    for rf in (0.25, 0.5, 0.75, 1.0):
        painter.drawEllipse(QRectF(cx - r * rf, cy - r * rf, r * rf * 2, r * rf * 2))

    painter.setPen(QPen(QColor(0, 242, 255, 30), 1.0))
    painter.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
    painter.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))

    for deg in range(0, 360, 30):
        rad = math.radians(deg)
        inner = 0.88
        x1 = cx + r * inner * math.cos(rad)
        y1 = cy + r * inner * math.sin(rad)
        x2 = cx + r * math.cos(rad)
        y2 = cy + r * math.sin(rad)
        painter.setPen(QPen(QColor(0, 242, 255, 35), 1.0))
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    trail_list = list(trail)
    for idx, trail_angle in enumerate(trail_list):
        fade = (idx + 1) / max(1, len(trail_list))
        alpha = int(110 * fade)
        wedge = QConicalGradient(cx, cy, trail_angle)
        wedge.setColorAt(0.0, QColor(0, 242, 255, alpha))
        wedge.setColorAt(0.06, QColor(0, 242, 255, int(alpha * 0.45)))
        wedge.setColorAt(0.14, QColor(0, 242, 255, 0))
        wedge.setColorAt(1.0, QColor(0, 242, 255, 0))
        painter.setBrush(QBrush(wedge))
        painter.setPen(Qt.PenStyle.NoPen)
        span = int(max(16, 36 * fade) * 16)
        painter.drawPie(pie_rect, int(trail_angle * 16), -span)

    for idx, trail_angle in enumerate(trail_list[-6:]):
        fade = (idx + 1) / 6.0
        sweep_rad = math.radians(-trail_angle)
        sx = cx + r * math.cos(sweep_rad)
        sy = cy + r * math.sin(sweep_rad)
        line_alpha = int(35 + 150 * fade)
        painter.setPen(QPen(QColor(0, 242, 255, line_alpha), 1.0 + fade * 1.2))
        painter.drawLine(QPointF(cx, cy), QPointF(sx, sy))

    sweep_rad = math.radians(-angle)
    sx = cx + r * math.cos(sweep_rad)
    sy = cy + r * math.sin(sweep_rad)
    painter.setPen(QPen(QColor(0, 242, 255, 240), 2.0))
    painter.drawLine(QPointF(cx, cy), QPointF(sx, sy))
    painter.setBrush(QBrush(QColor(0, 242, 255, 230)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(QPointF(sx, sy), 2.5, 2.5)

    for blip_idx, blip in enumerate(blips):
        bx = cx + blip[0] * r * 0.92
        by = cy + blip[1] * r * 0.92
        intensity = blip[2]
        if intensity <= 0.0:
            continue
        use_magenta = blip_idx % 3 == 1
        core_color = QColor(255, 79, 216, int(intensity * 255)) if use_magenta else QColor(0, 242, 255, int(intensity * 255))
        painter.setBrush(QBrush(core_color))
        painter.setPen(Qt.PenStyle.NoPen)
        size_px = 3.5 + intensity * 3.5
        painter.drawEllipse(QRectF(bx - size_px, by - size_px, size_px * 2, size_px * 2))
        ring = (8.0 + (blip_idx % 2) * 2.0) * intensity
        ring_color = QColor(176, 38, 255, int(intensity * 120)) if use_magenta else QColor(0, 242, 255, int(intensity * 100))
        painter.setPen(QPen(ring_color, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(bx - ring, by - ring, ring * 2, ring * 2))


class RadarScanWidget(QWidget):
    """Panel-hosted radar visual for the telemetry globe column."""

    _TRAIL_LEN = 28

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(120, 80)
        self.setStyleSheet("background: transparent;")
        self.angle = 0.0
        self._trail: deque[float] = deque(maxlen=self._TRAIL_LEN)
        self.blips = [_spawn_radar_blip() for _ in range(7)]
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def _tick(self) -> None:
        self.angle = _tick_radar_state(self.angle, self._trail, self.blips)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        _paint_radar_scene(
            painter,
            float(self.width()),
            float(self.height()),
            self.angle,
            self._trail,
            self.blips,
        )


class RadarHudItem(QGraphicsObject):
    """Rotating radar HUD with fading sweep trail and blinking target blips."""

    _TRAIL_LEN = 28

    def __init__(self, width: float = 300, height: float = 140) -> None:
        super().__init__()
        self._width = width
        self._height = height
        self.setOpacity(1.0)
        self.setVisible(True)
        self.angle = 0.0
        self._trail: deque[float] = deque(maxlen=self._TRAIL_LEN)
        self.blips = [_spawn_radar_blip() for _ in range(6)]

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def _tick(self) -> None:
        self.angle = _tick_radar_state(self.angle, self._trail, self.blips)
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._width, self._height)

    def resize_item(self, width: float, height: float) -> None:
        self.prepareGeometryChange()
        self._width = max(1.0, width)
        self._height = max(1.0, height)
        self.update()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        _paint_radar_scene(
            painter,
            self._width,
            self._height,
            self.angle,
            self._trail,
            self.blips,
        )


class HudHeaderFrameItem(QGraphicsItem):
    """Decorative HUD frame lines flanking the header title block."""

    def __init__(self, width: float = DESIGN_W, height: float = 120) -> None:
        super().__init__()
        self._width = width
        self._height = height
        self.setZValue(Z_BACKGROUND)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._width, self._height)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(0, 243, 255, 45), 1.0)
        painter.setPen(pen)

        # Left header bracket
        painter.drawLine(120, 60, 620, 60)
        painter.drawLine(620, 60, 660, 90)
        painter.drawEllipse(660, 88, 4, 4)

        # Right header bracket
        painter.drawLine(1800, 60, 1300, 60)
        painter.drawLine(1300, 60, 1260, 90)
        painter.drawEllipse(1258, 88, 4, 4)

        # Top accent lines
        painter.setPen(QPen(QColor(255, 0, 255, 35), 1.0))
        painter.drawLine(700, 130, 1220, 130)


_DEBUG_COLORS = (
    QColor(0, 243, 255, 60),
    QColor(255, 0, 255, 60),
    QColor(0, 255, 120, 60),
    QColor(255, 170, 0, 60),
    QColor(120, 120, 255, 60),
)


class LayoutDebugOverlayItem(QGraphicsObject):
    """Draws colored boundary rects for every layout slot (SGF_DEBUG only)."""

    def __init__(self, spec: LayoutSpec) -> None:
        super().__init__()
        self._spec = spec
        self._width = DESIGN_W
        self._height = DESIGN_H
        self.setZValue(Z_LAYOUT_DEBUG)
        self.setVisible(True)
        self.setOpacity(1.0)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._width, self._height)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for idx, (name, rect) in enumerate(iter_layout_regions(self._spec)):
            color = _DEBUG_COLORS[idx % len(_DEBUG_COLORS)]
            fill = QColor(color.red(), color.green(), color.blue(), 35)
            border = QColor(color.red(), color.green(), color.blue(), 180)
            box = QRectF(rect.x, rect.y, rect.w, rect.h)
            painter.fillRect(box, fill)
            painter.setPen(QPen(border, 2.0))
            painter.drawRect(box)
            painter.setPen(QPen(border, 1.0))
            painter.drawText(box.adjusted(4, 4, -4, -4), int(Qt.AlignmentFlag.AlignTop), name)
