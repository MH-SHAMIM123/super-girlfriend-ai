"""Structured row widgets for Memory Core and Mission Log."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from girlfriend.ui.shell.aura.visual_fx import body_font, heading_font
from girlfriend.ui.themes.aura_tokens import AURA


def _font(size: int = 10, bold: bool = False) -> QFont:
    if bold:
        return heading_font(size, bold=True)
    return body_font(size)


class _IconBox(QWidget):
    def __init__(self, color: str, glyph: str = "◆", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self._glyph = glyph
        self.setFixedSize(28, 28)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self._color)
        c.setAlpha(60)
        painter.setBrush(c)
        painter.setPen(QPen(QColor(self._color), 1.0))
        painter.drawRoundedRect(0, 0, 28, 28, 6, 6)
        painter.setPen(QColor(self._color))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._glyph)


class ChatBubble(QWidget):
    """Single chat bubble — user (right) or assistant (left)."""

    def __init__(
        self,
        text: str,
        *,
        role: str = "assistant",
        accent: str = AURA.primary,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        is_user = role == "user"
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 2, 0, 2)
        if is_user:
            outer.addStretch(1)

        bubble = QFrame(self)
        bubble.setMaximumWidth(260)
        bg = QColor(accent)
        bg.setAlpha(38 if is_user else 48)
        border = QColor(accent)
        border.setAlpha(90)
        bubble.setStyleSheet(
            f"QFrame {{ background: {bg.name(QColor.NameFormat.HexArgb)}; "
            f"border: 1px solid {border.name(QColor.NameFormat.HexArgb)}; "
            f"border-radius: 10px; }}"
        )
        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(8, 6, 8, 6)
        inner.setSpacing(2)

        who = QLabel("You" if is_user else "AURA", bubble)
        who.setFont(_font(8, bold=True))
        who.setStyleSheet(f"color: {accent}; background: transparent;")
        inner.addWidget(who)

        body = QLabel(text, bubble)
        body.setFont(_font(9))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        inner.addWidget(body)

        outer.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight if is_user else Qt.AlignmentFlag.AlignLeft)
        if not is_user:
            outer.addStretch(1)


class ChatTurnWidget(QWidget):
    """User + assistant pair for Memory Core (industry-standard chat layout)."""

    def __init__(
        self,
        user_message: str,
        ai_response: str,
        rel_time: str,
        *,
        user_color: str = AURA.secondary,
        aura_color: str = AURA.primary,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(4)

        ts = QLabel(rel_time, self)
        ts.setFont(_font(8))
        ts.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ts.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(ts)

        user_text = (user_message or "").strip() or "…"
        ai_text = (ai_response or "").strip() or "…"
        layout.addWidget(ChatBubble(user_text[:220], role="user", accent=user_color))
        layout.addWidget(ChatBubble(ai_text[:280], role="assistant", accent=aura_color))


class MemoryRowWidget(QWidget):
    def __init__(self, message: str, rel_time: str, color: str = AURA.secondary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(_IconBox(color, "💭"))
        msg = QLabel(message, self)
        msg.setFont(_font(10))
        msg.setStyleSheet(f"color: {AURA.text_primary};")
        msg.setWordWrap(False)
        msg.setTextFormat(Qt.TextFormat.PlainText)
        fm = msg.fontMetrics()
        msg.setText(fm.elidedText(message, Qt.TextElideMode.ElideRight, 220))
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
        layout.setContentsMargins(2, 2, 2, 2)
        ts = QLabel(time_str, self)
        ts.setFont(_font(9))
        ts.setFixedWidth(72)
        ts.setStyleSheet(f"color: {AURA.text_muted};")
        layout.addWidget(ts)
        layout.addWidget(_IconBox(icon_color, "▸"))
        msg = QLabel(message, self)
        msg.setFont(_font(10))
        msg.setStyleSheet(f"color: {AURA.text_primary};")
        msg.setWordWrap(False)
        msg.setTextFormat(Qt.TextFormat.PlainText)
        fm = msg.fontMetrics()
        msg.setText(fm.elidedText(message, Qt.TextElideMode.ElideRight, 220))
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
        title_lbl.setFont(heading_font(11, bold=True))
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
