"""Photorealistic AURA portrait with rotating HUD rings."""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QWidget

from girlfriend.ui.themes.aura_tokens import AURA


def _aura_portrait_path() -> Path:
    base = Path(__file__).resolve().parents[3] / "assets" / "aura" / "avatar_portrait.png"
    if base.is_file():
        return base
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        alt = Path(sys._MEIPASS) / "girlfriend" / "ui" / "assets" / "aura" / "avatar_portrait.png"
        if alt.is_file():
            return alt
    return base


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


class AuraAvatarHudWidget(QWidget):
    """Reference-style avatar: cosmic background, HUD rings, portrait PNG."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 320)
        self._speaking = False
        self._angle_outer = 0.0
        self._angle_mid = 0.0
        self._angle_inner = 0.0
        self._pulse = 0.0
        self._portrait = QPixmap(str(_aura_portrait_path()))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_speaking(self, active: bool) -> None:
        self._speaking = active

    def _tick(self) -> None:
        speed = 0.6 if self._speaking else 0.35
        self._angle_outer = (self._angle_outer + speed) % 360.0
        self._angle_mid = (self._angle_mid - speed * 1.4) % 360.0
        self._angle_inner = (self._angle_inner + speed * 2.0) % 360.0
        self._pulse = (self._pulse + 0.07) % (2 * math.pi)
        self.update()

    def _draw_rings(self, painter: QPainter, cx: float, cy: float, base_r: float) -> None:
        pulse_a = int(130 + 70 * math.sin(self._pulse)) if self._speaking else 100
        for idx, (rf, angle, color) in enumerate([
            (1.0, self._angle_outer, AURA.primary),
            (0.82, self._angle_mid, AURA.secondary),
            (0.64, self._angle_inner, AURA.primary),
        ]):
            radius = base_r * rf
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(angle)
            painter.translate(-cx, -cy)
            pen = QPen(_color(color, pulse_a - idx * 20), 1.8)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))
            dash_pen = QPen(_color(color, pulse_a // 2), 1.0, Qt.PenStyle.DashLine)
            painter.setPen(dash_pen)
            painter.drawEllipse(int(cx - radius * 0.92), int(cy - radius * 0.92), int(radius * 1.84), int(radius * 1.84))
            for tick in range(0, 360, 24):
                rad = math.radians(tick)
                x1 = cx + (radius - 8) * math.cos(rad)
                y1 = cy + (radius - 8) * math.sin(rad)
                x2 = cx + radius * math.cos(rad)
                y2 = cy + radius * math.sin(rad)
                painter.setPen(QPen(_color(color, pulse_a - 30), 1.2))
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            painter.restore()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h * 0.46

        bg = QRadialGradient(cx, cy, min(w, h) * 0.55)
        bg.setColorAt(0.0, _color("#0A1A2E", 180))
        bg.setColorAt(0.5, _color(AURA.bg_deep, 120))
        bg.setColorAt(1.0, _color(AURA.bg_deep, 0))
        painter.fillRect(self.rect(), bg)

        base_r = min(w, h) * 0.38
        self._draw_rings(painter, cx, cy, base_r)

        if not self._portrait.isNull():
            pw = int(w * 0.48)
            ph = int(h * 0.58)
            scaled = self._portrait.scaled(
                pw, ph, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            px = int(cx - scaled.width() / 2)
            py = int(cy - scaled.height() / 2 - 10)
            painter.drawPixmap(px, py, scaled)

        platform_y = cy + base_r * 0.55
        arc_pen = QPen(_color(AURA.primary, 120), 2.0)
        painter.setPen(arc_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(int(cx - base_r * 0.7), int(platform_y - 8), int(base_r * 1.4), int(base_r * 0.25), 0, 180 * 16)

        if self._speaking:
            glow = QRadialGradient(cx, cy + base_r * 0.3, base_r * 0.5)
            glow.setColorAt(0.0, _color(AURA.primary, 80))
            glow.setColorAt(1.0, _color(AURA.primary, 0))
            painter.setBrush(QBrush(glow))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(int(cx - base_r * 0.5), int(cy), int(base_r), int(base_r * 0.4))
