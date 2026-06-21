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
        self._particles: list[list[float | str | int]] = []
        self._drift = 0.0
        for _ in range(45):
            self._particles.append([
                random.uniform(0, DESIGN_W),
                random.uniform(0, DESIGN_H),
                random.uniform(-0.4, 0.4),
                random.uniform(0.2, 1.0),
                random.choice(["dot", "cross"]),
                random.choice([0, 1]),
            ])

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate_particles)
        self._timer.start(80)

        self._drift_timer = QTimer(self)
        self._drift_timer.timeout.connect(self._tick_drift)
        self._drift_timer.start(1000)

    def _tick_drift(self) -> None:
        self._drift = (self._drift + 0.033) % 1.0
        self.update(0, 0, DESIGN_W, DESIGN_H)

    def _animate_particles(self) -> None:
        for p in self._particles:
            px, py, vx, vy = float(p[0]), float(p[1]), float(p[2]), float(p[3])
            px += vx
            py -= vy
            if py < 0:
                p[0] = random.uniform(0, DESIGN_W)
                p[1] = DESIGN_H
                p[2] = random.uniform(-0.4, 0.4)
                p[3] = random.uniform(0.2, 1.0)
            elif py > DESIGN_H:
                p[1] = 0
            if px < 0:
                p[0] = DESIGN_W
            elif px > DESIGN_W:
                p[0] = 0
            else:
                p[0] = px
                p[1] = py
        self.update(0, 0, DESIGN_W, DESIGN_H)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        grad = QLinearGradient(0.0, 0.0, 0.0, DESIGN_H)
        d = self._drift
        grad.setColorAt(0.0, QColor(5, 7, 13))
        grad.setColorAt(0.35 + d * 0.05, QColor(2 + int(d * 8), 2, 18 + int(d * 12)))
        grad.setColorAt(0.65 - d * 0.05, QColor(0, 0, 35 + int(d * 10)))
        grad.setColorAt(1.0, QColor(5, 7, 13))
        painter.fillRect(rect, grad)

        grid_pen = QPen(QColor(0, 245, 255, 6), 1.0)
        painter.setPen(grid_pen)
        grid_sz = 60
        for x in range(0, int(DESIGN_W) + 1, grid_sz):
            painter.drawLine(x, 0, x, int(DESIGN_H))
        for y in range(0, int(DESIGN_H) + 1, grid_sz):
            painter.drawLine(0, y, int(DESIGN_W), y)

        circuit_pen = QPen(QColor(0, 245, 255, 22), 1.0)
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

        for p in self._particles:
            px, py = float(p[0]), float(p[1])
            shape = p[4]
            palette = p[5]
            alpha = random.randint(25, 70) if palette == 0 else random.randint(20, 55)
            if palette == 0:
                color = QColor(0, 243, 255, alpha)
            else:
                color = QColor(255, 0, 255, alpha)

            painter.setPen(QPen(color, 1.0))
            if shape == "cross":
                size = 3.0
                painter.drawLine(QPointF(px - size, py), QPointF(px + size, py))
                painter.drawLine(QPointF(px, py - size), QPointF(px, py + size))
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(QPointF(px, py), 1.5, 1.5)
