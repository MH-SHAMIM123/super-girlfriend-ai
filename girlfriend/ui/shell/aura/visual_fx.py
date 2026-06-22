"""Shared visual effects: glass panels, neon glow, typography."""

from __future__ import annotations

import pyqtgraph as pg
from PyQt6.QtCore import QEasingCurve, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QLabel, QWidget

from girlfriend.ui.themes.aura_tokens import AURA

_EASE = QEasingCurve(QEasingCurve.Type.InOutQuad)


def _qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


def heading_font(size: int = 12, *, bold: bool = True) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.DemiBold
    font = QFont(AURA.font_heading, size, weight)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def body_font(size: int = 11, *, semibold: bool = False) -> QFont:
    weight = QFont.Weight.DemiBold if semibold else QFont.Weight.Normal
    font = QFont(AURA.font_body, size, weight)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def apply_cyan_glow(widget: QWidget, *, blur: int = 14, alpha: int = 168) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setColor(_qcolor(AURA.primary, alpha))
    effect.setOffset(0, 0)
    widget.setGraphicsEffect(effect)


def apply_heading_glow(label: QLabel, *, size: int = 11, blur: int = 8) -> None:
    label.setFont(heading_font(size, bold=True))
    label.setStyleSheet(f"color: {AURA.text_primary};")
    apply_cyan_glow(label, blur=blur, alpha=int(100 * AURA.glow_intensity))


def eased_step(start: float, target: float, progress: float) -> float:
    t = _EASE.valueForProgress(min(1.0, max(0.0, progress)))
    return start + (target - start) * t


class SmoothValueAnimator:
    """Timer-driven value interpolation with InOutQuad easing."""

    def __init__(self, *, duration_ms: int = 1000, tick_ms: int = 80) -> None:
        self._start = 0.0
        self._display = 0.0
        self._target = 0.0
        self._progress = 1.0
        self._step = tick_ms / max(1, duration_ms)

    @property
    def display(self) -> float:
        return self._display

    @property
    def target(self) -> float:
        return self._target

    def set_target(self, value: float) -> None:
        if abs(value - self._target) > 0.001:
            self._start = self._display
            self._target = value
            self._progress = 0.0

    def tick(self) -> float:
        if self._progress >= 1.0:
            self._display = self._target
            return self._display
        self._progress = min(1.0, self._progress + self._step)
        self._display = eased_step(self._start, self._target, self._progress)
        return self._display


def paint_glass_panel(
    painter: QPainter,
    width: float,
    height: float,
    border_color: str,
    *,
    radius: float | None = None,
) -> None:
    """Glassmorphism card: translucent fill, inner highlight, neon border."""
    if not painter.isActive():
        return
    r = radius if radius is not None else float(AURA.radius_md)
    path = QPainterPath()
    path.addRoundedRect(0.0, 0.0, width, height, r, r)

    painter.fillPath(path, QColor(20, 20, 30, int(255 * 0.3)))

    inner = QLinearGradient(0, 0, 0, height)
    inner.setColorAt(0.0, _qcolor("#ffffff", 42))
    inner.setColorAt(0.10, _qcolor("#ffffff", 12))
    inner.setColorAt(0.50, _qcolor("#ffffff", 0))
    inner.setColorAt(0.88, _qcolor("#000000", 28))
    inner.setColorAt(1.0, _qcolor("#000000", 48))
    painter.fillPath(path, inner)

    glow_alpha = int(72 * AURA.glow_intensity)
    painter.setPen(QPen(_qcolor(border_color, glow_alpha), 1.6))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)

    painter.setPen(QPen(_qcolor(border_color, int(48 * AURA.contrast_boost)), 1.0))
    painter.drawPath(path)


def neon_plot_pen(color: str, *, width: float = 2.6) -> object:
    c = QColor(color)
    return pg.mkPen(color=c, width=width, cosmetic=True)


def neon_fill_brush(color: str, alpha: int = 72) -> object:
    c = QColor(color)
    c.setAlpha(alpha)
    return pg.mkBrush(c)
