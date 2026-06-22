"""AURA scene background: deep gradient with subtle grid."""

from __future__ import annotations

import random

from PyQt6.QtCore import QTimer, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsScene

from girlfriend.ui.shell.aura.layout_spec import DESIGN_H, DESIGN_W


class AuraScene(QGraphicsScene):
    """Dark cyberpunk canvas for the AURA dashboard."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSceneRect(0, 0, DESIGN_W, DESIGN_H)
        self._drift = 0.0
        self._particles: list[list[float]] = []
        for _ in range(30):
            self._particles.append([
                random.uniform(0, DESIGN_W),
                random.uniform(0, DESIGN_H),
                random.uniform(0.1, 0.5),
            ])

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(100)

    def _animate(self) -> None:
        self._drift = (self._drift + 0.02) % 1.0
        for p in self._particles:
            p[1] -= p[2]
            if p[1] < 0:
                p[0] = random.uniform(0, DESIGN_W)
                p[1] = DESIGN_H
        self.update(0, 0, DESIGN_W, DESIGN_H)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        grad = QLinearGradient(0.0, 0.0, 0.0, DESIGN_H)
        grad.setColorAt(0.0, QColor(5, 7, 10))
        grad.setColorAt(0.5, QColor(8, 10, 18))
        grad.setColorAt(1.0, QColor(5, 7, 10))
        painter.fillRect(rect, grad)

        painter.setPen(QPen(QColor(0, 210, 255, 8), 1.0))
        grid = 48
        for x in range(0, int(DESIGN_W) + 1, grid):
            painter.drawLine(x, 0, x, int(DESIGN_H))
        for y in range(0, int(DESIGN_H) + 1, grid):
            painter.drawLine(0, y, int(DESIGN_W), y)

        for px, py, _ in self._particles:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 210, 255, 30))
            painter.drawEllipse(int(px), int(py), 2, 2)
