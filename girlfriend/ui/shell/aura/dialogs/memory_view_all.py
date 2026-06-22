"""View-all dialog for AI Memory Core."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QScrollArea, QVBoxLayout, QWidget

from girlfriend.ui.shell.aura.helpers import relative_time
from girlfriend.ui.shell.aura.widgets.row_widgets import ChatTurnWidget
from girlfriend.ui.themes.aura_tokens import AURA


class MemoryViewAllDialog(QDialog):
    def __init__(self, bootstrap, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI Memory Core — All Memories")
        self.resize(560, 520)
        outer = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        host = QWidget()
        layout = QVBoxLayout(host)
        mem = bootstrap.orchestrator.memory
        colors = [AURA.secondary, AURA.primary, AURA.metric_gpu, AURA.metric_cpu]
        for i, row in enumerate(reversed(mem.recent_conversations(limit=50))):
            layout.addWidget(
                ChatTurnWidget(
                    (row.get("user_message") or "").strip(),
                    (row.get("ai_response") or "").strip(),
                    relative_time(row.get("timestamp")),
                    user_color=colors[i % 4],
                    aura_color=AURA.primary,
                )
            )
        layout.addStretch()
        scroll.setWidget(host)
        outer.addWidget(scroll)
