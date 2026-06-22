"""AURA scene background: deep navy, ambient cyan overlay, subtle grid."""

from __future__ import annotations

import random

from PyQt6.QtCore import QTimer, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QGraphicsScene

from girlfriend.ui.shell.aura.layout_spec import DESIGN_H, DESIGN_W

_BG = QColor(10, 15, 31)
_CYAN_OVERLAY_ALPHA = int(255 * 0.08)


class AuraScene(QGraphicsScene):
    """Dark cyberpunk canvas for the AURA dashboard."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSceneRect(0, 0, DESIGN_W, DESIGN_H)
        self._drift = 0.0
        self._particles: list[list[float]] = []
        for _ in range(40):
            self._particles.append([
                random.uniform(0, DESIGN_W),
                random.uniform(0, DESIGN_H),
                random.uniform(0.15, 0.65),
            ])

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(80)

    def _animate(self) -> None:
        self._drift = (self._drift + 0.025) % 1.0
        for p in self._particles:
            p[1] -= p[2]
            if p[1] < 0:
                p[0] = random.uniform(0, DESIGN_W)
                p[1] = DESIGN_H
        self.update(0, 0, DESIGN_W, DESIGN_H)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        grad = QLinearGradient(0.0, 0.0, 0.0, DESIGN_H)
        grad.setColorAt(0.0, _BG)
        grad.setColorAt(0.5, _BG)
        grad.setColorAt(1.0, _BG)
        painter.fillRect(rect, grad)

        ambient = QRadialGradient(DESIGN_W * 0.5, DESIGN_H * 0.38, DESIGN_W * 0.55)
        ambient.setColorAt(0.0, QColor(0, 255, 255, _CYAN_OVERLAY_ALPHA))
        ambient.setColorAt(0.55, QColor(160, 32, 240, 8))
        ambient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, ambient)

        painter.fillRect(rect, QColor(0, 255, 255, _CYAN_OVERLAY_ALPHA))

        painter.setPen(QPen(QColor(0, 255, 255, 18), 1.0))
        grid = 48
        for x in range(0, int(DESIGN_W) + 1, grid):
            painter.drawLine(x, 0, x, int(DESIGN_H))
        for y in range(0, int(DESIGN_H) + 1, grid):
            painter.drawLine(0, y, int(DESIGN_W), y)

        for px, py, speed in self._particles:
            alpha = int(35 + 25 * (speed / 0.65))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 255, 255, alpha))
            painter.drawEllipse(int(px), int(py), 3, 3)
