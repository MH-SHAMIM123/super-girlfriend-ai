"""Breakpoint-aware grid layout for dashboard modules."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtWidgets import QGridLayout, QSizePolicy, QWidget

from girlfriend.domain.modes import Breakpoint, breakpoint_for_width


class ResponsiveGridLayout(QWidget):
    """
    Hosts module widgets and rearranges columns at wide / medium / narrow breakpoints.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardRoot")
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(16, 16, 16, 16)
        self._grid.setSpacing(18)
        self._slots: dict[str, tuple[int, int, int, int]] = {}
        self._widgets: dict[str, QWidget] = {}
        self._breakpoint = Breakpoint.WIDE

    @property
    def breakpoint(self) -> Breakpoint:
        return self._breakpoint

    def add_module(self, module_id: str, widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._widgets[module_id] = widget
        self._relayout()

    def remove_module(self, module_id: str) -> None:
        widget = self._widgets.pop(module_id, None)
        if widget is not None:
            self._grid.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()
        self._relayout()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        bp = breakpoint_for_width(self.width())
        if bp != self._breakpoint:
            self._breakpoint = bp
            self._relayout()

    def _clear_grid(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().setParent(self)

    def _relayout(self) -> None:
        self._clear_grid()
        bp = breakpoint_for_width(max(self.width(), 800))
        self._breakpoint = bp

        if bp == Breakpoint.WIDE:
            layout = {
                "avatar": (0, 0, 2, 1),
                "chat": (0, 1, 2, 1),
                "telemetry": (0, 2, 1, 1),
                "system_health": (1, 2, 1, 1),
                "control_surface": (2, 0, 1, 1),
                "command_hierarchy": (2, 1, 1, 2),
                "memory": (0, 3, 1, 1),
                "whatsapp": (1, 3, 1, 1),
                "smart_home": (2, 3, 1, 1),
            }
        elif bp == Breakpoint.MEDIUM:
            layout = {
                "avatar": (0, 0, 1, 1),
                "telemetry": (0, 1, 1, 1),
                "system_health": (1, 0, 1, 1),
                "chat": (1, 1, 2, 1),
                "control_surface": (2, 0, 1, 1),
                "command_hierarchy": (3, 0, 1, 2),
                "memory": (0, 2, 1, 1),
                "whatsapp": (1, 2, 1, 1),
                "smart_home": (2, 2, 1, 1),
            }
        else:
            order = (
                "avatar",
                "chat",
                "telemetry",
                "control_surface",
                "command_hierarchy",
                "system_health",
                "memory",
                "whatsapp",
                "smart_home",
            )
            layout = {mid: (i, 0, 1, 1) for i, mid in enumerate(order)}

        for mid, widget in self._widgets.items():
            if mid not in layout:
                continue
            row, col, rs, cs = layout[mid]
            self._grid.addWidget(widget, row, col, rs, cs)

        for i in range(self._grid.rowCount()):
            self._grid.setRowStretch(i, 1)
        for j in range(self._grid.columnCount()):
            self._grid.setColumnStretch(j, 1)
