"""Structured row widgets for Memory Core and Mission Log."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from girlfriend.ui.themes.aura_tokens import AURA


def _font(size: int = 10, bold: bool = False) -> QFont:
    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    return QFont(AURA.font_body, size, weight)


class _IconBox(QWidget):
    def __init__(self, color: str, glyph: str = "◆", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self._glyph = glyph
        self.setFixedSize(28, 28)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self._color)
        c.setAlpha(60)
        painter.setBrush(c)
        painter.setPen(QPen(QColor(self._color), 1.0))
        painter.drawRoundedRect(0, 0, 28, 28, 6, 6)
        painter.setPen(QColor(self._color))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._glyph)


class MemoryRowWidget(QWidget):
    def __init__(self, message: str, rel_time: str, color: str = AURA.secondary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(_IconBox(color, "💭"))
        msg = QLabel(message, self)
        msg.setFont(_font(10))
        msg.setStyleSheet(f"color: {AURA.text_primary};")
        msg.setWordWrap(True)
        layout.addWidget(msg, 1)
        ts = QLabel(rel_time, self)
        ts.setFont(_font(9))
        ts.setStyleSheet(f"color: {AURA.text_muted};")
        ts.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(ts)


class MissionRowWidget(QWidget):
    def __init__(self, time_str: str, message: str, icon_color: str = AURA.primary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        ts = QLabel(time_str, self)
        ts.setFont(_font(9))
        ts.setFixedWidth(72)
        ts.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(ts)
        layout.addWidget(_IconBox(icon_color, "▸"))
        msg = QLabel(message, self)
        msg.setFont(_font(10))
        msg.setStyleSheet(f"color: {AURA.text_primary};")
        msg.setWordWrap(True)
        layout.addWidget(msg, 1)


class PanelHeaderWidget(QWidget):
    """Title + subtitle + optional View All link."""

    view_all_clicked = None  # set by parent

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        show_view_all: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(0)
        top = QHBoxLayout()
        title_lbl = QLabel(title, self)
        title_lbl.setFont(_font(11, True))
        title_lbl.setStyleSheet(f"color: {AURA.text_primary};")
        top.addWidget(title_lbl)
        top.addStretch()
        if show_view_all:
            self._view_all = QPushButton("View All", self)
            self._view_all.setFlat(True)
            self._view_all.setCursor(Qt.CursorShape.PointingHandCursor)
            self._view_all.setStyleSheet(f"color: {AURA.primary}; border: none; font-size: 10px;")
            top.addWidget(self._view_all)
        else:
            self._view_all = None
        layout.addLayout(top)
        if subtitle:
            sub = QLabel(subtitle, self)
            sub.setFont(_font(8))
            sub.setStyleSheet(f"color: {AURA.text_muted};")
            layout.addWidget(sub)

    def connect_view_all(self, slot) -> None:
        if self._view_all is not None:
            self._view_all.clicked.connect(slot)
