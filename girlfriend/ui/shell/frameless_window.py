"""Frameless window chrome with custom title bar."""

from __future__ import annotations

import sys
from typing import Optional

from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QWidget


class FramelessMainWindow(QMainWindow):
    """Custom title bar and drag region for premium dashboard chrome."""

    def __init__(self, title: str = "Central Intelligence Dashboard", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        if sys.platform != "darwin":
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
            )
        self._drag_pos: Optional[QPoint] = None
        self._title_bar = QWidget(self)
        self._title_bar.setObjectName("TitleBar")
        self._title_bar.setFixedHeight(40)
        bar_layout = QHBoxLayout(self._title_bar)
        bar_layout.setContentsMargins(12, 0, 8, 0)
        self._title_label = QLabel(title, self._title_bar)
        self._title_label.setObjectName("PanelTitle")
        bar_layout.addWidget(self._title_label)
        bar_layout.addStretch(1)
        self._min_btn = QPushButton("—", self._title_bar)
        self._min_btn.setObjectName("TitleButton")
        self._min_btn.clicked.connect(self.showMinimized)
        self._max_btn = QPushButton("□", self._title_bar)
        self._max_btn.setObjectName("TitleButton")
        self._max_btn.clicked.connect(self._toggle_max)
        self._close_btn = QPushButton("×", self._title_bar)
        self._close_btn.setObjectName("TitleButton")
        self._close_btn.clicked.connect(self.close)
        for btn in (self._min_btn, self._max_btn, self._close_btn):
            bar_layout.addWidget(btn)

        self._content_host = QWidget(self)
        self._content_layout = QHBoxLayout(self._content_host)
        self._content_layout.setContentsMargins(12, 0, 12, 12)
        self._content_layout.setSpacing(0)

        root = QWidget(self)
        root.setObjectName("RootGlass")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        vbox_parent = QWidget(root)
        from PyQt6.QtWidgets import QVBoxLayout

        vbox = QVBoxLayout(vbox_parent)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)
        vbox.addWidget(self._title_bar)
        vbox.addWidget(self._content_host, 1)
        outer.addWidget(vbox_parent)
        self.setCentralWidget(root)

    def set_content_widget(self, widget: QWidget) -> None:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        self._content_layout.addWidget(widget)

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint()
            if self._title_bar.geometry().contains(self.mapFromGlobal(pos)):
                self._drag_pos = pos - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if not self.isMaximized():
                self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)
