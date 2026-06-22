"""Compact metric card with glass border and animated sparkline."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from girlfriend.ui.shell.aura.visual_fx import (
    SmoothValueAnimator,
    body_font,
    heading_font,
    neon_fill_brush,
    neon_plot_pen,
    paint_glass_panel,
)
from girlfriend.ui.themes.aura_tokens import AURA

_CARD_H = 88


class MetricCardWidget(QWidget):
    def __init__(self, name: str, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AuraMetricCard")
        self._color = color
        self._data: deque[float] = deque([0.0] * 48, maxlen=48)
        self._animator = SmoothValueAnimator()
        self._spec_text = ""
        self.setFixedHeight(_CARD_H)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 7, 8, 5)
        layout.setSpacing(1)

        header = QHBoxLayout()
        header.setSpacing(2)
        self._name = QLabel(name, self)
        self._name.setFont(heading_font(8))
        self._name.setStyleSheet(f"color: {color}; background: transparent;")
        self._pct = QLabel("0%", self)
        self._pct.setFont(heading_font(12))
        self._pct.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        self._pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._name)
        header.addStretch()
        header.addWidget(self._pct)
        layout.addLayout(header)

        self._spec = QLabel("", self)
        self._spec.setFont(body_font(7))
        self._spec.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        self._spec.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._spec)

        layout.addStretch(1)

        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(QColor(0, 0, 0, 0))
        self._plot.setFixedHeight(24)
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(False, False)
        self._curve = self._plot.plot(
            list(self._data),
            pen=neon_plot_pen(color, width=2.0),
            fillLevel=0,
            fillBrush=neon_fill_brush(color, 56),
        )
        layout.addWidget(self._plot)

        self._anim = QTimer(self)
        self._anim.timeout.connect(self._tick_anim)
        self._anim.start(80)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_glass_panel(painter, float(self.width()), float(self.height()), self._color, radius=10.0)

    def _tick_anim(self) -> None:
        display = self._animator.tick()
        self._data.append(display)
        self._curve.setData(list(self._data))

    def update_metric(self, pct: float, spec: str) -> None:
        self._animator.set_target(pct)
        self._pct.setText(f"{int(pct)}%")
        self._spec_text = spec
        self._apply_spec_elide()

    def _apply_spec_elide(self) -> None:
        fm = self._spec.fontMetrics()
        self._spec.setText(
            fm.elidedText(self._spec_text, Qt.TextElideMode.ElideRight, max(60, self.width() - 16))
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._spec_text:
            self._apply_spec_elide()
