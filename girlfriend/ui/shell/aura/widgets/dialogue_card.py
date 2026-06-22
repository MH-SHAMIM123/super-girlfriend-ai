"""AURA speech caption: glass dialogue card below the avatar (JARVIS-style)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from girlfriend.ui.shell.aura.visual_fx import body_font, heading_font, paint_glass_panel
from girlfriend.ui.themes.aura_tokens import AURA

_MAX_BODY_PX = 140
_TYPE_MS = 16


class _DialogueBody(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._label = QLabel("", self)
        self._label.setWordWrap(True)
        self._label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._label.setFont(body_font(10))
        self._label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._label.setStyleSheet(f"color: {AURA.text_primary}; background: transparent;")
        layout.addWidget(self._label)

    def set_plain_text(self, text: str) -> None:
        self._label.setText(text)


class AuraDialogueCard(QFrame):
    """Glass caption: AURA tag + scrollable subtitle body + typewriter for short replies."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AuraDialogueCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._full_text = ""
        self._typed_index = 0
        self._speaking = False
        self._local_voice = False

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        tag_layout = QHBoxLayout()
        tag_layout.setSpacing(6)
        self._dot = QLabel("●", self)
        self._dot.setFixedWidth(12)
        self._dot.setStyleSheet(f"color: {AURA.primary}; font-size: 8px; background: transparent;")
        self._speaker = QLabel("AURA", self)
        self._speaker.setFont(heading_font(8, bold=True))
        self._speaker.setStyleSheet(f"color: {AURA.primary}; background: transparent; letter-spacing: 1px;")
        self._mode = QLabel("Companion", self)
        self._mode.setFont(body_font(8))
        self._mode.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        tag_layout.addWidget(self._dot)
        tag_layout.addWidget(self._speaker)
        tag_layout.addWidget(self._mode)
        tag_layout.addStretch()
        root.addLayout(tag_layout)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setMinimumHeight(52)
        self._scroll.setMaximumHeight(_MAX_BODY_PX)
        self._scroll.setStyleSheet("background: transparent; border: none;")
        self._body = _DialogueBody(self)
        self._scroll.setWidget(self._body)
        root.addWidget(self._scroll)

        self._placeholder = QLabel("Ready when you are.", self)
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._placeholder.setFont(body_font(9))
        self._placeholder.setStyleSheet(f"color: {AURA.text_muted}; background: transparent; padding: 8px 0;")
        root.addWidget(self._placeholder)

        self._type_timer = QTimer(self)
        self._type_timer.timeout.connect(self._type_tick)
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._pulse_dot)
        self._pulse_phase = 0

        self._show_placeholder()

    def _show_placeholder(self) -> None:
        self._scroll.hide()
        self._placeholder.show()

    def _show_message(self) -> None:
        self._placeholder.hide()
        self._scroll.show()

    def _pulse_dot(self) -> None:
        self._pulse_phase = (self._pulse_phase + 1) % 20
        alpha = 120 + int(80 * abs(10 - self._pulse_phase) / 10)
        self._dot.setStyleSheet(
            f"color: rgba(0,255,255,{alpha}); font-size: 8px; background: transparent;"
        )

    def set_link_mode(self, *, local: bool) -> None:
        """Subtle status: cloud LLM vs on-device companion voice."""
        self._local_voice = local
        if self._speaking:
            return
        if local:
            self._mode.setText("Local · Companion")
            self._mode.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")
        else:
            self._mode.setText("Companion")
            self._mode.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")

    def set_processing(self, hint: str = "Thinking…") -> None:
        self._type_timer.stop()
        self._full_text = ""
        self._placeholder.setText(hint)
        self._show_placeholder()
        self._mode.setText("Processing…")
        self._mode.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")

    def clear_processing(self) -> None:
        """Return dialogue card to idle when thinking completes (not during TTS)."""
        if self._speaking:
            return
        self._type_timer.stop()
        if self._full_text:
            self._show_message()
        else:
            self._placeholder.setText("Ready when you are.")
            self._show_placeholder()
        if self._local_voice:
            self._mode.setText("Local · Companion")
            self._mode.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")
        else:
            self._mode.setText("Companion")
            self._mode.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")

    def set_speaking(self, active: bool) -> None:
        self._speaking = active
        if active:
            if not self._full_text:
                self._mode.setText("Listening…")
            else:
                self._mode.setText("Speaking…")
            self._mode.setStyleSheet(f"color: {AURA.primary}; background: transparent;")
            if not self._pulse_timer.isActive():
                self._pulse_timer.start(80)
        else:
            if self._local_voice:
                self._mode.setText("Local · Companion")
                self._mode.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")
            else:
                self._mode.setText("Companion")
                self._mode.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
            self._pulse_timer.stop()
            self._dot.setStyleSheet(
                f"color: {AURA.primary}; font-size: 8px; background: transparent;"
            )

    def set_message(self, text: str, *, animate: bool = True) -> None:
        clean = (text or "").strip()
        if not clean:
            self._type_timer.stop()
            self._full_text = ""
            self._show_placeholder()
            return

        self._full_text = clean
        self._typed_index = len(clean)
        self._type_timer.stop()
        self._show_message()
        self._body.set_plain_text(clean)
        if self._speaking:
            self._mode.setText("Speaking…")
            self._mode.setStyleSheet(f"color: {AURA.primary}; background: transparent;")
        elif self._local_voice:
            self._mode.setText("Local · Companion")
            self._mode.setStyleSheet(f"color: {AURA.secondary}; background: transparent;")
        else:
            self._mode.setText("Companion")
            self._mode.setStyleSheet(f"color: {AURA.text_muted}; background: transparent;")
        bar = self._scroll.verticalScrollBar()
        bar.setValue(0)

    def _type_tick(self) -> None:
        """Legacy hook — typewriter disabled; text renders immediately in set_message."""
        self._type_timer.stop()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_glass_panel(
            painter,
            float(self.width()),
            float(self.height()),
            AURA.primary,
            radius=12.0,
        )
