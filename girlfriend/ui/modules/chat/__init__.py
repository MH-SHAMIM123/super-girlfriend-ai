"""Chat stream module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from girlfriend.domain.modes import Breakpoint
from girlfriend.services.events import AssistantResponseGenerated
from girlfriend.ui.modules.base import DashboardModule, GlassPanel
from girlfriend.ui.widgets import ChatBubbleWidget

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class ChatModule:
    module_id = "chat"

    def __init__(self) -> None:
        self._panel: Optional[GlassPanel] = None
        self._scroll: Optional[QScrollArea] = None
        self._chat_host: Optional[QWidget] = None
        self._chat_layout: Optional[QVBoxLayout] = None
        self._input: Optional[QLineEdit] = None
        self._thinking_label: Optional[QWidget] = None
        self._on_send: Optional[Callable[[str], None]] = None

    def set_send_handler(self, handler: Callable[[str], None]) -> None:
        self._on_send = handler

    def create_holographic_widget(self, parent: QWidget | None = None) -> QWidget:
        """Body-only chat UI for BeveledNeonPanel embedding (no nested GlassPanel)."""
        body = QWidget(parent)
        body.setObjectName("ChatGlass")
        body.setStyleSheet("background: transparent;")
        rv = QVBoxLayout(body)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(8)

        self._scroll = QScrollArea(body)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("background: transparent; border: none;")
        self._chat_host = QWidget(body)
        self._chat_host.setStyleSheet("background: transparent;")
        self._chat_layout = QVBoxLayout(self._chat_host)
        self._chat_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._chat_layout.setSpacing(8)
        self._scroll.setWidget(self._chat_host)
        rv.addWidget(self._scroll, 1)

        from PyQt6.QtWidgets import QLabel

        self._thinking_label = QLabel("", body)
        self._thinking_label.setObjectName("SubtitleLabel")
        self._thinking_label.setStyleSheet("color: #7A8499; letter-spacing: 1px;")
        rv.addWidget(self._thinking_label)

        input_row = QHBoxLayout()
        self._input = QLineEdit(body)
        self._input.setObjectName("HoloChatInput")
        self._input.setPlaceholderText("Type a command or message…")
        self._input.returnPressed.connect(self._send)
        send = QPushButton("Send", body)
        send.setObjectName("HoloSendButton")
        send.clicked.connect(self._send)
        input_row.addWidget(self._input, 1)
        input_row.addWidget(send, 0)
        rv.addLayout(input_row)
        return body

    def create_widget(self, parent: QWidget) -> QWidget:
        self._panel = GlassPanel("Command Channel", parent, object_name="ChatGlass")
        body = self._panel.body
        body.setObjectName("ChatGlass")
        rv = self._panel.body_layout

        self._scroll = QScrollArea(body)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._chat_host = QWidget(body)
        self._chat_layout = QVBoxLayout(self._chat_host)
        self._chat_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._chat_layout.setSpacing(8)
        self._scroll.setWidget(self._chat_host)
        rv.addWidget(self._scroll, 1)

        from PyQt6.QtWidgets import QLabel

        self._thinking_label = QLabel("", body)
        self._thinking_label.setObjectName("SubtitleLabel")
        rv.addWidget(self._thinking_label)

        input_row = QHBoxLayout()
        self._input = QLineEdit(body)
        self._input.setObjectName("ChatInput")
        self._input.setPlaceholderText("Type a command or message…")
        self._input.returnPressed.connect(self._send)
        send = QPushButton("Send", body)
        send.setObjectName("SendButton")
        send.clicked.connect(self._send)
        input_row.addWidget(self._input, 1)
        input_row.addWidget(send, 0)
        rv.addLayout(input_row)
        return self._panel

    def _send(self) -> None:
        if self._input is None or self._on_send is None:
            return
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._append_bubble("user", text)
        self.set_thinking(True)
        self._on_send(text)

    def _append_bubble(self, role: str, text: str) -> None:
        if self._chat_layout is None:
            return
        bubble = ChatBubbleWidget(text, role, holographic=True)  # type: ignore[arg-type]
        self._chat_layout.addWidget(bubble)
        if self._scroll is not None:
            def _scroll() -> None:
                bar = self._scroll.verticalScrollBar()
                bar.setValue(bar.maximum())

            _scroll()
            QTimer.singleShot(0, _scroll)

    def set_thinking(self, active: bool) -> None:
        if self._thinking_label is not None:
            self._thinking_label.setText("● ● ●" if active else "")
            if active:
                self._thinking_label.setStyleSheet(
                    "color: #00F5FF; letter-spacing: 6px; font-weight: bold;"
                )
            else:
                self._thinking_label.setStyleSheet("color: #7A8499; letter-spacing: 1px;")

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None:
        bridge.assistant_response.connect(self._on_assistant)

    def _on_assistant(self, ev: object) -> None:
        if not isinstance(ev, AssistantResponseGenerated):
            return
        self.set_thinking(False)
        self._append_bubble("assistant", ev.response_text)

    def on_layout_breakpoint(self, bp: Breakpoint) -> None:
        pass

    def shutdown(self) -> None:
        self._panel = None


def register(registry) -> None:
    registry.register_dashboard_module(ChatModule())
