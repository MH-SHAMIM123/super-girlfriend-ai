"""Custom widgets for chat presentation and lightweight visualizers."""

from __future__ import annotations

import math
import random
from typing import Literal, Optional

from PyQt6.QtCore import QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget


class ChatBubbleWidget(QWidget):
    """Rounded bubble: user on the right, assistant (AI) on the left."""

    def __init__(
        self,
        text: str,
        role: Literal["user", "assistant"],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._role = role
        self._label = QLabel(text)
        self._label.setWordWrap(True)
        self._label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._label.setFont(QFont("Segoe UI", 11))
        self._label.setMaximumWidth(520 if role == "assistant" else 420)
        self._label.setMinimumWidth(120)
        self._apply_palette()

        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 6, 4)
        if role == "user":
            row.addStretch(1)
            row.addWidget(self._label, 0, Qt.AlignmentFlag.AlignRight)
        else:
            row.addWidget(self._label, 0, Qt.AlignmentFlag.AlignLeft)
            row.addStretch(1)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def _apply_palette(self) -> None:
        if self._role == "user":
            self._label.setStyleSheet(
                "color: #f3e8ff; background: qlineargradient(x1:0 y1:0, x2:1 y2:1, "
                "stop:0 #7c3aed, stop:1 #a855f7); "
                "border-radius: 18px; border: 1px solid rgba(255,255,255,0.18); "
                "padding: 10px 14px;"
            )
        else:
            self._label.setStyleSheet(
                "color: #1a0a1e; background: qlineargradient(x1:0 y1:0, x2:1 y2:1, "
                "stop:0 rgba(255, 200, 230, 0.95), stop:1 rgba(230, 180, 250, 0.85)); "
                "border-radius: 18px; border: 1px solid rgba(255,255,255,0.40); "
                "padding: 10px 14px;"
            )

    def sizeHint(self) -> QSize:
        hint = self._label.sizeHint()
        return QSize(min(hint.width() + 40, self._label.maximumWidth() + 40), hint.height() + 20)


class WaveformWidget(QWidget):
    """Decorative animated bars reacting to ``set_active`` voice/think state."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._active = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        self.setMinimumHeight(56)
        self._bars = [random.uniform(0.35, 0.9) for _ in range(48)]

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.update()

    def _tick(self) -> None:
        self._phase += 0.18
        if self._active:
            self._bars = [
                max(0.12, min(1.0, v + random.uniform(-0.08, 0.08))) for v in self._bars
            ]
        else:
            self._bars = [
                max(0.08, min(0.35, v * 0.92 + 0.02 * math.sin(self._phase + i)))
                for i, v in enumerate(self._bars)
            ]
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        grad = QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0.0, QColor(80, 20, 120, 90))
        grad.setColorAt(0.5, QColor(200, 60, 140, 120))
        grad.setColorAt(1.0, QColor(120, 40, 160, 90))
        painter.fillRect(self.rect(), grad)

        width = self.width()
        height = self.height() - 10
        n = len(self._bars)
        gap = 3
        bar_w = max(3, (width - (n - 1) * gap) // n)
        x0 = 8
        base_y = self.height() - 6
        for i, amp in enumerate(self._bars):
            h = int(height * amp)
            x = x0 + i * (bar_w + gap)
            color = QColor(255, 240, 255, 220 if self._active else 140)
            painter.fillRect(QRect(x, base_y - h, bar_w, h), color)
