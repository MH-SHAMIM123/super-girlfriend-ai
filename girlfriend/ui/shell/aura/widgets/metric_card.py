"""Compact 2x2 metric card with sparkline."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from girlfriend.ui.themes.aura_tokens import AURA


def _font(size: int = 10, bold: bool = False) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(AURA.font_body, size, weight)


def _pg_brush(hex_str: str, alpha: int = 64):
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return pg.mkBrush(c)


class MetricCardWidget(QWidget):
    def __init__(self, name: str, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AuraMetricCard")
        self._color = color
        self._data: deque[float] = deque([0.0] * 40, maxlen=40)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 4)
        layout.setSpacing(2)

        header = QHBoxLayout()
        self._name = QLabel(name, self)
        self._name.setFont(_font(9, True))
        self._name.setStyleSheet(f"color: {color};")
        self._pct = QLabel("0%", self)
        self._pct.setFont(_font(16, True))
        self._pct.setStyleSheet(f"color: {AURA.text_primary};")
        header.addWidget(self._name)
        header.addStretch()
        header.addWidget(self._pct)
        layout.addLayout(header)

        self._spec = QLabel("", self)
        self._spec.setFont(_font(8))
        self._spec.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(self._spec)

        pg.setConfigOptions(antialias=True)
        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(QColor(0, 0, 0, 0))
        self._plot.setFixedHeight(32)
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(False, False)
        self._curve = self._plot.plot(
            list(self._data),
            pen=pg.mkPen(color=color, width=1.5),
            fillLevel=0,
            fillBrush=_pg_brush(color, 50),
        )
        layout.addWidget(self._plot)

    def update_metric(self, pct: float, spec: str) -> None:
        self._data.append(pct)
        self._pct.setText(f"{int(pct)}%")
        self._spec.setText(spec)
        self._curve.setData(list(self._data))
