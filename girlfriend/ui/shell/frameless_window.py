"""Frameless window chrome with drag, edge resize, and title-bar controls."""

from __future__ import annotations

import sys
from enum import IntFlag
from typing import Optional

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt
from PyQt6.QtGui import QCursor, QMouseEvent
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

MIN_WINDOW_WIDTH = 960
MIN_WINDOW_HEIGHT = 540
RESIZE_MARGIN = 8


class _ResizeEdge(IntFlag):
    NONE = 0
    LEFT = 1
    TOP = 2
    RIGHT = 4
    BOTTOM = 8


class FramelessMainWindow(QMainWindow):
    """Custom title bar, drag-to-move, and edge/corner resize for frameless chrome."""

    def __init__(
        self,
        title: str = "Central Intelligence Dashboard",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        if sys.platform != "darwin":
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
            )

        self._drag_pos: Optional[QPoint] = None
        self._resize_edge = _ResizeEdge.NONE
        self._resize_start_geom = QRect()
        self._resize_start_global = QPoint()
        self._active_hover_edge = _ResizeEdge.NONE

        self._title_bar = QWidget(self)
        self._title_bar.setObjectName("TitleBar")
        self._title_bar.setFixedHeight(36)
        bar_layout = QHBoxLayout(self._title_bar)
        bar_layout.setContentsMargins(12, 0, 6, 0)
        bar_layout.setSpacing(4)

        self._title_label = QLabel(title, self._title_bar)
        self._title_label.setObjectName("PanelTitle")
        bar_layout.addWidget(self._title_label)
        bar_layout.addStretch(1)

        self._min_btn = QPushButton("—", self._title_bar)
        self._min_btn.setObjectName("TitleButton")
        self._min_btn.setToolTip("Minimize")
        self._min_btn.clicked.connect(self.showMinimized)

        self._max_btn = QPushButton("□", self._title_bar)
        self._max_btn.setObjectName("TitleButton")
        self._max_btn.setToolTip("Maximize")
        self._max_btn.clicked.connect(self._toggle_max)

        self._close_btn = QPushButton("×", self._title_bar)
        self._close_btn.setObjectName("TitleButton")
        self._close_btn.setToolTip("Close")
        self._close_btn.clicked.connect(self.close)

        for btn in (self._min_btn, self._max_btn, self._close_btn):
            btn.setFixedSize(36, 28)
            bar_layout.addWidget(btn)

        self._content_host = QWidget(self)
        self._content_host.setObjectName("ContentHost")
        self._content_layout = QHBoxLayout(self._content_host)
        self._content_layout.setContentsMargins(12, 0, 12, 12)
        self._content_layout.setSpacing(0)

        root = QWidget(self)
        root.setObjectName("RootGlass")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        vbox_parent = QWidget(root)
        vbox = QVBoxLayout(vbox_parent)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)
        vbox.addWidget(self._title_bar)
        vbox.addWidget(self._content_host, 1)
        outer.addWidget(vbox_parent)
        self.setCentralWidget(root)

        self.setMouseTracking(True)
        root.setMouseTracking(True)
        vbox_parent.setMouseTracking(True)
        self._content_host.setMouseTracking(True)
        self._title_bar.setMouseTracking(True)
        self.centralWidget().installEventFilter(self)

    def set_content_widget(self, widget: QWidget) -> None:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        widget.setMouseTracking(True)
        self._content_layout.addWidget(widget)

    def set_title_bar_visible(self, visible: bool) -> None:
        self._title_bar.setVisible(visible)

    def set_content_margins(self, left: int, top: int, right: int, bottom: int) -> None:
        self._content_layout.setContentsMargins(left, top, right, bottom)

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._sync_maximize_button()

    def _sync_maximize_button(self) -> None:
        if self.isMaximized():
            self._max_btn.setText("❐")
            self._max_btn.setToolTip("Restore")
        else:
            self._max_btn.setText("□")
            self._max_btn.setToolTip("Maximize")
        self._resize_edge = _ResizeEdge.NONE
        self._drag_pos = None
        self.unsetCursor()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_maximize_button()

    def _hit_test(self, pos: QPoint) -> _ResizeEdge:
        if self.isMaximized():
            return _ResizeEdge.NONE

        rect = self.rect()
        margin = RESIZE_MARGIN
        on_left = pos.x() <= margin
        on_right = pos.x() >= rect.width() - margin
        on_top = pos.y() <= margin
        on_bottom = pos.y() >= rect.height() - margin

        edge = _ResizeEdge.NONE
        if on_left:
            edge |= _ResizeEdge.LEFT
        if on_right:
            edge |= _ResizeEdge.RIGHT
        if on_top:
            edge |= _ResizeEdge.TOP
        if on_bottom:
            edge |= _ResizeEdge.BOTTOM
        return edge

    def _cursor_for_edge(self, edge: _ResizeEdge) -> Qt.CursorShape:
        if edge == (_ResizeEdge.LEFT | _ResizeEdge.TOP) or edge == (_ResizeEdge.RIGHT | _ResizeEdge.BOTTOM):
            return Qt.CursorShape.SizeFDiagCursor
        if edge == (_ResizeEdge.RIGHT | _ResizeEdge.TOP) or edge == (_ResizeEdge.LEFT | _ResizeEdge.BOTTOM):
            return Qt.CursorShape.SizeBDiagCursor
        if edge & (_ResizeEdge.LEFT | _ResizeEdge.RIGHT):
            return Qt.CursorShape.SizeHorCursor
        if edge & (_ResizeEdge.TOP | _ResizeEdge.BOTTOM):
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def _update_hover_cursor(self, global_pos: QPoint) -> None:
        if self._resize_edge != _ResizeEdge.NONE:
            return
        local_pos = self.mapFromGlobal(global_pos)
        edge = self._hit_test(local_pos)
        if edge != self._active_hover_edge:
            self._active_hover_edge = edge
            if edge == _ResizeEdge.NONE:
                self.unsetCursor()
            else:
                self.setCursor(self._cursor_for_edge(edge))

    def _title_bar_contains(self, global_pos: QPoint) -> bool:
        local = self._title_bar.mapFromGlobal(global_pos)
        if not self._title_bar.rect().contains(local):
            return False
        widget = self._title_bar.childAt(local)
        while widget is not None and widget is not self._title_bar:
            if isinstance(widget, QPushButton):
                return False
            widget = widget.parentWidget()
        return True

    def _apply_resize(self, global_pos: QPoint) -> None:
        if self._resize_edge == _ResizeEdge.NONE:
            return

        delta = global_pos - self._resize_start_global
        geo = QRect(self._resize_start_geom)
        min_w = max(self.minimumWidth(), MIN_WINDOW_WIDTH)
        min_h = max(self.minimumHeight(), MIN_WINDOW_HEIGHT)

        if self._resize_edge & _ResizeEdge.LEFT:
            new_left = geo.left() + delta.x()
            max_left = geo.right() - min_w + 1
            new_left = min(new_left, max_left)
            geo.setLeft(new_left)
        if self._resize_edge & _ResizeEdge.RIGHT:
            geo.setWidth(max(min_w, geo.width() + delta.x()))
        if self._resize_edge & _ResizeEdge.TOP:
            new_top = geo.top() + delta.y()
            max_top = geo.bottom() - min_h + 1
            new_top = min(new_top, max_top)
            geo.setTop(new_top)
        if self._resize_edge & _ResizeEdge.BOTTOM:
            geo.setHeight(max(min_h, geo.height() + delta.y()))

        self.setGeometry(geo)

    def _begin_interaction(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.MouseButton.LeftButton or self.isMaximized():
            return False

        global_pos = event.globalPosition().toPoint()
        local_pos = self.mapFromGlobal(global_pos)
        edge = self._hit_test(local_pos)
        if edge != _ResizeEdge.NONE:
            self._resize_edge = edge
            self._resize_start_geom = self.geometry()
            self._resize_start_global = global_pos
            self._drag_pos = None
            self.setCursor(self._cursor_for_edge(edge))
            return True

        if self._title_bar.isVisible() and self._title_bar_contains(global_pos):
            self._drag_pos = global_pos - self.frameGeometry().topLeft()
            self._resize_edge = _ResizeEdge.NONE
            return True

        return False

    def _continue_interaction(self, event: QMouseEvent) -> None:
        global_pos = event.globalPosition().toPoint()
        if self._resize_edge != _ResizeEdge.NONE and event.buttons() & Qt.MouseButton.LeftButton:
            self._apply_resize(global_pos)
            return

        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if not self.isMaximized():
                self.move(global_pos - self._drag_pos)
            return

        self._update_hover_cursor(global_pos)

    def _end_interaction(self) -> None:
        self._drag_pos = None
        self._resize_edge = _ResizeEdge.NONE
        self.unsetCursor()

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.MouseMove:
            self._continue_interaction(event)
        elif event.type() == QEvent.Type.MouseButtonPress:
            self._begin_interaction(event)
        elif event.type() == QEvent.Type.MouseButtonRelease:
            self._end_interaction()
        elif event.type() == QEvent.Type.Leave:
            if self._resize_edge == _ResizeEdge.NONE:
                self._active_hover_edge = _ResizeEdge.NONE
                self.unsetCursor()
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:
        if not self._begin_interaction(event):
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        self._continue_interaction(event)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._end_interaction()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._title_bar.isVisible()
            and self._title_bar_contains(event.globalPosition().toPoint())
        ):
            self._toggle_max()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
