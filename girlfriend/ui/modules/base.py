"""Dashboard module protocol and shared glass panel."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Protocol

from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from girlfriend.domain.modes import Breakpoint

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class DashboardModule(Protocol):
    """Contract for grid-hosted dashboard widgets."""

    module_id: str

    def create_widget(self, parent: QWidget) -> QWidget: ...

    def subscribe(self, bus: "EventBus", bridge: "EventUiBridge") -> None: ...

    def on_layout_breakpoint(self, bp: Breakpoint) -> None: ...

    def shutdown(self) -> None: ...


class GlassPanel(QFrame):
    """Frosted glass container with optional title header."""

    def __init__(
        self,
        title: str,
        parent: Optional[QWidget] = None,
        *,
        object_name: str = "GlassPanel",
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self._title_label = QLabel(title, self)
        self._title_label.setObjectName("PanelTitle")
        self._body = QWidget(self)
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)
        outer.addWidget(self._title_label)
        outer.addWidget(self._body, 1)

    @property
    def body_layout(self) -> QVBoxLayout:
        return self._body_layout

    @property
    def body(self) -> QWidget:
        return self._body
