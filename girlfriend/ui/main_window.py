"""
Primary PyQt6 shell: avatar, chat stream, waveform, and threaded orchestration.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from girlfriend.core.ai_orchestrator import AIOrchestrator
from girlfriend.plugins.plugin_manager import PluginManager
from girlfriend.services.event_bus import EventBus
from girlfriend.services.events import AssistantResponseGenerated, EmotionChanged, MessageReceived
from girlfriend.services.orchestration_service import OrchestrationRequest
from girlfriend.ui.girlfriend_animation import GirlfriendAnimationWidget
from girlfriend.ui.widgets import ChatBubbleWidget, WaveformWidget
from girlfriend.utils.background_tasks import BackgroundTaskRunner
from girlfriend.utils.config_manager import ConfigManager

logger = logging.getLogger(__name__)


def _styles_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "girlfriend" / "ui" / "styles.qss"
        if bundled.is_file():
            return bundled
    return Path(__file__).resolve().parent / "styles.qss"


_STYLES_PATH = _styles_path()


class _TtsSignals(QObject):
    started = pyqtSignal(str)
    finished = pyqtSignal(str)


class _EmotionSignals(QObject):
    changed = pyqtSignal(str)


class _EventUiBridge(QObject):
    """Marshals bus events onto the GUI thread via Qt signals."""

    assistant_response = pyqtSignal(object)
    emotion_changed = pyqtSignal(str)


class MainWindow(QMainWindow):
    """Hosts the animated partner UI and bridges worker threads via Qt signals."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config = config or ConfigManager()
        self.setWindowTitle("Super Girlfriend")
        self.resize(
            self._config.get_int("window_width", 1280),
            self._config.get_int("window_height", 800),
        )

        self._tts_signals = _TtsSignals(self)
        self._emotion_signals = _EmotionSignals(self)

        self._avatar = GirlfriendAnimationWidget(self)
        self._wave = WaveformWidget(self)
        self._thinking_label = QLabel("", self)
        self._thinking_label.setObjectName("SubtitleLabel")

        self._plugins = PluginManager()
        self._plugins.load_builtin_examples()

        self._event_bus = EventBus()
        self._event_bridge = _EventUiBridge(self)
        self._event_bridge.assistant_response.connect(self._on_bus_assistant_response)
        self._event_bridge.emotion_changed.connect(self._emotion_signals.changed.emit)

        def _forward_assistant(ev: AssistantResponseGenerated) -> None:
            self._event_bridge.assistant_response.emit(ev)

        def _forward_emotion(ev: EmotionChanged) -> None:
            self._event_bridge.emotion_changed.emit(ev.new_emotion)

        self._event_bus.subscribe(EmotionChanged, _forward_emotion)
        self._event_bus.subscribe(
            MessageReceived,
            lambda ev: logger.debug(
                "event_bus: message_received sender=%s chars=%d",
                ev.sender,
                len(ev.content or ""),
            ),
        )
        self._event_bus.subscribe(
            AssistantResponseGenerated,
            lambda ev: logger.info(
                "event_bus: assistant_response source=%s emotion=%s chars=%d",
                ev.source,
                ev.emotion,
                len(ev.response_text or ""),
            ),
        )
        self._event_bus.subscribe(AssistantResponseGenerated, _forward_assistant)

        self._orchestrator = AIOrchestrator(
            require_wake_word=self._config.get_bool("require_wake_word", True),
            voice_enabled=self._config.get_bool("voice_enabled", True),
            plugin_manager=self._plugins,
            event_bus=self._event_bus,
            on_emotion=None,
            on_tts_start=lambda t: self._tts_signals.started.emit(t),
            on_tts_done=lambda t: self._tts_signals.finished.emit(t),
        )

        self._tts_signals.started.connect(self._avatar.begin_speaking)
        self._tts_signals.finished.connect(self._avatar.end_speaking)
        self._emotion_signals.changed.connect(self._avatar.set_emotion)

        self._runner = BackgroundTaskRunner(self)
        self._runner.signals.finished.connect(
            self._on_pipeline_finished, Qt.ConnectionType.QueuedConnection
        )
        self._runner.signals.failed.connect(
            self._on_pipeline_failed, Qt.ConnectionType.QueuedConnection
        )

        self._build_ui()
        self._apply_stylesheet()
        self._wire_menu()

        if self._config.get_bool("voice_enabled", True):
            self._orchestrator.start_voice_pipeline()
        else:
            self._voice_toggle.setChecked(False)
            self._voice_toggle.setText("Listening: Off")

    def _apply_stylesheet(self) -> None:
        if _STYLES_PATH.exists():
            self.setStyleSheet(_STYLES_PATH.read_text(encoding="utf-8"))
        else:
            logger.error("Missing stylesheet at %s", _STYLES_PATH)

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("RootGlass")
        self.setCentralWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Super Girlfriend")
        title.setObjectName("TitleLabel")
        sub = QLabel("Always here. Never blocking your thread.")
        sub.setObjectName("SubtitleLabel")
        vtitle = QVBoxLayout()
        vtitle.addWidget(title)
        vtitle.addWidget(sub)
        header.addLayout(vtitle)
        header.addStretch(1)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)

        left = QWidget(self)
        left.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self._avatar, 3)
        lv.addWidget(self._wave, 0)
        splitter.addWidget(left)

        right = QWidget(self)
        right.setObjectName("ChatGlass")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(14, 14, 14, 14)
        rv.setSpacing(10)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._chat_host = QWidget(self)
        self._chat_layout = QVBoxLayout(self._chat_host)
        self._chat_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._chat_layout.setSpacing(8)
        self._scroll.setWidget(self._chat_host)
        rv.addWidget(self._scroll, 1)

        rv.addWidget(self._thinking_label)

        input_row = QHBoxLayout()
        self._input = QLineEdit(self)
        self._input.setObjectName("ChatInput")
        self._input.setPlaceholderText("Type a message, or use your microphone with the wake phrase…")
        self._input.returnPressed.connect(self._on_send_clicked)
        send = QPushButton("Send", self)
        send.setObjectName("SendButton")
        send.clicked.connect(self._on_send_clicked)
        input_row.addWidget(self._input, 1)
        input_row.addWidget(send, 0)
        rv.addLayout(input_row)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 45)
        splitter.setStretchFactor(1, 55)
        layout.addWidget(splitter, 1)

        self.statusBar().showMessage("Ready.")

    def _wire_menu(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("File")
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        voice_menu = bar.addMenu("Voice")
        self._voice_toggle = QAction("Listening: On", self)
        self._voice_toggle.setCheckable(True)
        self._voice_toggle.setChecked(self._config.get_bool("voice_enabled", True))
        self._voice_toggle.toggled.connect(self._on_voice_toggled)
        voice_menu.addAction(self._voice_toggle)

        help_menu = bar.addMenu("Help")
        diag = QAction("Run diagnostics…", self)
        diag.triggered.connect(self._show_diagnostics)
        help_menu.addAction(diag)

    def _on_voice_toggled(self, checked: bool) -> None:
        self._config.set("voice_enabled", checked)
        if checked:
            self._orchestrator.start_voice_pipeline()
            self._voice_toggle.setText("Listening: On")
            self.statusBar().showMessage("Voice pipeline started.")
        else:
            self._orchestrator.stop_voice_pipeline()
            self._voice_toggle.setText("Listening: Off")
            self.statusBar().showMessage("Voice pipeline stopped.")

    def _show_diagnostics(self) -> None:
        report = self._orchestrator.diagnostics()
        text = "\n".join(f"{k}: {v}" for k, v in report.items())
        QMessageBox.information(self, "Diagnostics", text[:8000])

    def _append_bubble(self, role: str, text: str) -> None:
        bubble = ChatBubbleWidget(text, role)  # type: ignore[arg-type]
        self._chat_layout.addWidget(bubble)

        def _scroll_to_bottom() -> None:
            bar = self._scroll.verticalScrollBar()
            bar.setValue(bar.maximum())

        _scroll_to_bottom()
        QTimer.singleShot(0, _scroll_to_bottom)

    def _on_send_clicked(self) -> None:
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._append_bubble("user", text)
        self._thinking_label.setText("Thinking…")
        self._wave.set_active(True)
        self._runner.run(self._execute_pipeline, text)

    def _execute_pipeline(self, text: str) -> dict[str, Any]:
        self._orchestrator.orchestration_service.process(OrchestrationRequest(text=text))
        return {"kind": "orchestrator", "user": text}

    def _on_bus_assistant_response(self, ev: object) -> None:
        if not isinstance(ev, AssistantResponseGenerated):
            return
        self._append_bubble("assistant", ev.response_text)
        meta = ev.router_metadata or {}
        prov = ev.router_provider or ""
        self.statusBar().showMessage(
            f"Source={ev.source} emotion={ev.emotion} provider={prov}"
        )
        if meta:
            logger.debug("Router metadata: %s", meta)

    def _on_pipeline_finished(self, payload: object) -> None:
        self._thinking_label.setText("")
        self._wave.set_active(False)
        if not isinstance(payload, dict):
            logger.error("Unexpected payload from worker: %r", payload)
            return
        kind = payload.get("kind")
        if kind != "orchestrator":
            logger.error("Unexpected pipeline kind: %s", kind)
            return

    def _on_pipeline_failed(self, message: str) -> None:
        self._thinking_label.setText("")
        self._wave.set_active(False)
        self._append_bubble("assistant", f"Something went wrong: {message}")
        logger.error("Pipeline failure: %s", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._orchestrator.shutdown()
        self._config.set("window_width", self.width())
        self._config.set("window_height", self.height())
        self._config.save()
        super().closeEvent(event)
