"""Holographic scene background: gradient, grid, particles, circuit decorations."""

from __future__ import annotations

import random

from PyQt6.QtCore import QObject, QTimer, QRectF, QPointF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsScene

from girlfriend.ui.shell.holographic.layout_spec import DESIGN_H, DESIGN_W


class HolographicScene(QGraphicsScene):
    """Cyberpunk canvas background with animated floating particles."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.setSceneRect(0, 0, DESIGN_W, DESIGN_H)
        self._particles = [
            [random.uniform(0, DESIGN_W), random.uniform(0, DESIGN_H), random.uniform(0.3, 1.2)]
            for _ in range(30)
        ]

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate_particles)
        self._timer.start(80)

    def _animate_particles(self) -> None:
        for p in self._particles:
            p[1] -= p[2]
            if p[1] < 0:
                p[0] = random.uniform(0, DESIGN_W)
                p[1] = DESIGN_H
                p[2] = random.uniform(0.3, 1.2)
        self.update(0, 0, DESIGN_W, DESIGN_H)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        grad = QLinearGradient(0.0, 0.0, 0.0, DESIGN_H)
        grad.setColorAt(0.0, QColor(0, 0, 0))
        grad.setColorAt(0.35, QColor(2, 2, 18))
        grad.setColorAt(0.65, QColor(0, 0, 40))
        grad.setColorAt(1.0, QColor(0, 0, 20))
        painter.fillRect(rect, grad)

        grid_pen = QPen(QColor(0, 243, 255, 10), 1.0)
        painter.setPen(grid_pen)
        grid_sz = 60
        for x in range(0, int(DESIGN_W) + 1, grid_sz):
            painter.drawLine(x, 0, x, int(DESIGN_H))
        for y in range(0, int(DESIGN_H) + 1, grid_sz):
            painter.drawLine(0, y, int(DESIGN_W), y)

        circuit_pen = QPen(QColor(0, 243, 255, 30), 1.0)
        painter.setPen(circuit_pen)
        painter.drawLine(80, 150, 280, 150)
        painter.drawLine(280, 150, 320, 190)
        painter.drawEllipse(QPointF(320, 190), 2.5, 2.5)

        painter.drawLine(1840, 150, 1640, 150)
        painter.drawLine(1640, 150, 1600, 190)
        painter.drawEllipse(QPointF(1600, 190), 2.5, 2.5)

        painter.setPen(QPen(QColor(0, 243, 255, 15), 1.0))
        painter.drawEllipse(QPointF(960, 980), 240, 240)
        painter.drawEllipse(QPointF(960, 980), 360, 360)

        for px, py, _speed in self._particles:
            alpha = random.randint(20, 60)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 243, 255, alpha))
            painter.drawEllipse(QPointF(px, py), 1.5, 1.5)
