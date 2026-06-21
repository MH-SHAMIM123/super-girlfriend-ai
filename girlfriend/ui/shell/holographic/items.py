"""Native QGraphicsItem HUD elements (scanlines, radar, header frame)."""

from __future__ import annotations

import math
import random

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject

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
            painter.fillRect(QRectF(0, y, self._width, 1), QColor(0, 0, 0, 18))

        sweep_h = 4.0
        grad_alpha = 35
        for i in range(int(sweep_h)):
            sy = self._sweep_y + i
            if sy >= self._height:
                continue
            alpha = int(grad_alpha * (1.0 - i / sweep_h))
            painter.fillRect(QRectF(0, sy, self._width, 1), QColor(0, 243, 255, alpha))


class RadarHudItem(QGraphicsObject):
    """Rotating radar HUD with sweep sector and target blips."""

    def __init__(self, width: float = 300, height: float = 140) -> None:
        super().__init__()
        self._width = width
        self._height = height
        self.setOpacity(1.0)
        self.setVisible(True)
        self.angle = 0.0
        self.blips = [
            [0.4, -0.5, 0.8],
            [-0.3, 0.6, 0.5],
            [0.1, 0.3, 0.9],
            [-0.6, -0.4, 0.6],
        ]

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def _tick(self) -> None:
        self.angle += 2.5
        if self.angle >= 360.0:
            self.angle -= 360.0
            for blip in self.blips:
                blip[0] = random.uniform(-0.75, 0.75)
                blip[1] = random.uniform(-0.75, 0.75)
                blip[2] = 1.0
        for blip in self.blips:
            blip[2] = max(0.0, blip[2] - 0.005)
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._width, self._height)

    def resize_item(self, width: float, height: float) -> None:
        self.prepareGeometryChange()
        self._width = max(1.0, width)
        self._height = max(1.0, height)
        self.update()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self._width / 2.0
        cy = self._height / 2.0
        r = min(self._width, self._height) / 2.0 - 5.0

        painter.setPen(QPen(QColor(0, 243, 255, 35), 1.0))
        for rf in (0.2, 0.4, 0.6, 0.8, 1.0):
            painter.drawEllipse(QRectF(cx - r * rf, cy - r * rf, r * rf * 2, r * rf * 2))

        painter.setPen(QPen(QColor(0, 243, 255, 25), 1.0))
        painter.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        painter.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))

        grad = QConicalGradient(cx, cy, self.angle)
        grad.setColorAt(0.0, QColor(0, 243, 255, 70))
        grad.setColorAt(0.15, QColor(0, 243, 255, 0))
        grad.setColorAt(1.0, QColor(0, 243, 255, 0))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPie(QRectF(cx - r, cy - r, r * 2.0, r * 2.0), int(self.angle * 16.0), -60 * 16)

        sweep_rad = math.radians(-self.angle)
        sx = cx + r * math.cos(sweep_rad)
        sy = cy + r * math.sin(sweep_rad)
        painter.setPen(QPen(QColor(0, 243, 255, 200), 2.0))
        painter.drawLine(QPointF(cx, cy), QPointF(sx, sy))

        for blip in self.blips:
            bx = cx + blip[0] * r
            by = cy + blip[1] * r
            intensity = blip[2]
            if intensity <= 0.0:
                continue

            blip_angle = math.degrees(math.atan2(blip[1], blip[0]))
            if blip_angle < 0:
                blip_angle += 360.0
            diff = abs(self.angle - blip_angle)
            if diff < 12.0 or (360.0 - diff) < 12.0:
                intensity = 1.0
                blip[2] = 1.0

            color = QColor(0, 243, 255, int(intensity * 255))
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(bx - 5, by - 5, 10, 10))
            painter.setPen(QPen(QColor(0, 243, 255, int(intensity * 120)), 1.0))
            ring = 12.0 * intensity
            painter.drawEllipse(QRectF(bx - ring, by - ring, ring * 2, ring * 2))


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
