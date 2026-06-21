"""Reusable holographic HUD widgets (panels, telemetry, globe)."""

from __future__ import annotations

import math
import random
import shutil
import time
from typing import TYPE_CHECKING

import psutil
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QPointF, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from girlfriend.services.events import EventLogEntry
from girlfriend.services.module_registry import ModuleRegistry

if TYPE_CHECKING:
    from girlfriend.ui.bridge.event_ui_bridge import EventUiBridge


class BeveledNeonPanel(QWidget):
    """Frosted glass panel with beveled corners, thin border, and glowing neon shadow."""

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        border_color: QColor | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.border_color = border_color or QColor("#00F3FF")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 45, 16, 16)
        self.main_layout.setSpacing(0)

        self.title_label = QLabel(title, self)
        self.title_label.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
        self.title_label.setStyleSheet(
            "color: #e8eaef; background: transparent; letter-spacing: 1px;"
        )
        self.title_label.setGeometry(20, 15, 300, 20)

        self.body = QWidget(self)
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.body)

        self.glow = QGraphicsDropShadowEffect(self)
        self.glow.setBlurRadius(20)
        self.glow.setColor(self.border_color)
        self.glow.setOffset(0, 0)
        self.setGraphicsEffect(self.glow)

        self._flicker = 1.0
        self._proxy_mode = False
        self._flicker_timer = QTimer(self)
        self._flicker_timer.timeout.connect(self._tick_flicker)
        self._flicker_timer.start(90)

    def set_proxy_mode(self, enabled: bool) -> None:
        """Disable QGraphicsDropShadowEffect when embedded via QGraphicsProxyWidget."""
        self._proxy_mode = enabled
        if enabled:
            self.setGraphicsEffect(None)
        else:
            self.setGraphicsEffect(self.glow)

    def _tick_flicker(self) -> None:
        self._flicker = random.uniform(0.65, 1.0)
        if not self._proxy_mode:
            blur = int(14 + self._flicker * 10)
            self.glow.setBlurRadius(blur)
            c = self.border_color
            self.glow.setColor(QColor(c.red(), c.green(), c.blue(), int(180 * self._flicker)))
        self.update()

    def set_body_widget(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 15.0

        path = QPainterPath()
        path.moveTo(0.0, bevel)
        path.lineTo(bevel, 0.0)
        path.lineTo(w - bevel, 0.0)
        path.lineTo(w, bevel)
        path.lineTo(w, h - bevel)
        path.lineTo(w - bevel, h)
        path.lineTo(bevel, h)
        path.lineTo(0.0, h - bevel)
        path.closeSubpath()

        painter.fillPath(path, QColor(12, 15, 28, 190))
        painter.setPen(QPen(QColor(255, 255, 255, 25), 1.0))
        painter.drawPath(path)

        bc = self.border_color
        border_alpha = int(255 * self._flicker)
        flicker_color = QColor(bc.red(), bc.green(), bc.blue(), border_alpha)
        pen_glow = QPen(flicker_color, 2.5)
        painter.setPen(pen_glow)
        painter.drawLine(QPointF(0.0, bevel), QPointF(bevel, 0.0))
        painter.drawLine(QPointF(w - bevel, 0.0), QPointF(w, bevel))
        painter.drawLine(QPointF(0.0, h - bevel), QPointF(bevel, h))
        painter.drawLine(QPointF(w - bevel, h), QPointF(w, h - bevel))

        painter.setPen(QPen(flicker_color, 1.5))
        painter.drawLine(QPointF(20, 38), QPointF(w - 20, 38))


class BeveledButton(QPushButton):
    """Premium push button with custom beveled visual feedback."""

    def __init__(
        self,
        text: str,
        parent: QWidget | None = None,
        accent_color: QColor | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.accent_color = accent_color or QColor("#00F3FF")
        self.setMinimumSize(120, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 8.0

        path = QPainterPath()
        path.moveTo(0.0, bevel)
        path.lineTo(bevel, 0.0)
        path.lineTo(w - bevel, 0.0)
        path.lineTo(w, bevel)
        path.lineTo(w, h - bevel)
        path.lineTo(w - bevel, h)
        path.lineTo(bevel, h)
        path.lineTo(0.0, h - bevel)
        path.closeSubpath()

        hovered = self.underMouse()
        pressed = self.isDown()

        if pressed:
            bg = QColor(
                self.accent_color.red(),
                self.accent_color.green(),
                self.accent_color.blue(),
                100,
            )
        elif hovered:
            bg = QColor(20, 30, 50, 220)
        else:
            bg = QColor(10, 14, 24, 180)

        painter.fillPath(path, bg)

        pen_color = (
            QColor("#FF00FF")
            if hovered and self.accent_color.name().upper() == "#00F3FF"
            else self.accent_color
        )
        painter.setPen(QPen(pen_color, 1.5))
        painter.drawPath(path)

        painter.setPen(QPen(pen_color, 2.5))
        painter.drawLine(QPointF(0.0, bevel), QPointF(bevel, 0.0))
        painter.drawLine(QPointF(w - bevel, 0.0), QPointF(w, bevel))
        painter.drawLine(QPointF(0.0, h - bevel), QPointF(bevel, h))
        painter.drawLine(QPointF(w - bevel, h), QPointF(w, h - bevel))

        painter.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
        painter.setPen(QColor("#e8eaef"))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class WireframeGlobe(QWidget):
    """Real-time 3D projected rotating wireframe hologram globe."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(100, 100)
        self.angle_y = 0.0
        self.angle_x = 18.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.rotate)
        self.timer.start(40)

    def rotate(self) -> None:
        self.angle_y += 1.0
        if self.angle_y >= 360.0:
            self.angle_y -= 360.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r = min(self.width(), self.height()) / 2.0 - 8.0

        painter.setPen(QPen(QColor(0, 243, 255, 30), 1.0))
        painter.drawEllipse(QPointF(cx, cy), r, r)

        for lat in range(-75, 90, 15):
            lat_rad = math.radians(lat)
            lat_r = r * math.cos(lat_rad)
            lat_y = r * math.sin(lat_rad)
            points_front: list[QPointF] = []
            points_back: list[QPointF] = []

            for lon in range(0, 361, 6):
                lon_rad = math.radians(lon + self.angle_y)
                x3 = lat_r * math.cos(lon_rad)
                y3 = lat_y
                z3 = lat_r * math.sin(lon_rad)

                tilt_rad = math.radians(self.angle_x)
                x_rot = x3
                y_rot = y3 * math.cos(tilt_rad) - z3 * math.sin(tilt_rad)
                z_rot = y3 * math.sin(tilt_rad) + z3 * math.cos(tilt_rad)

                pt = QPointF(cx + x_rot, cy - y_rot)
                if z_rot >= 0:
                    points_front.append(pt)
                else:
                    points_back.append(pt)

            painter.setPen(QPen(QColor(0, 243, 255, 180), 1.0))
            self._draw_polyline(painter, points_front)
            painter.setPen(QPen(QColor(0, 243, 255, 30), 0.8))
            self._draw_polyline(painter, points_back)

        for lon in range(0, 180, 30):
            points_front = []
            points_back = []
            for lat in range(-90, 91, 5):
                lat_rad = math.radians(lat)
                lon_rad = math.radians(lon + self.angle_y)

                x3 = r * math.cos(lat_rad) * math.cos(lon_rad)
                y3 = r * math.sin(lat_rad)
                z3 = r * math.cos(lat_rad) * math.sin(lon_rad)

                tilt_rad = math.radians(self.angle_x)
                x_rot = x3
                y_rot = y3 * math.cos(tilt_rad) - z3 * math.sin(tilt_rad)
                z_rot = y3 * math.sin(tilt_rad) + z3 * math.cos(tilt_rad)

                pt = QPointF(cx + x_rot, cy - y_rot)
                if z_rot >= 0:
                    points_front.append(pt)
                else:
                    points_back.append(pt)

            painter.setPen(QPen(QColor(0, 243, 255, 180), 1.0))
            self._draw_polyline(painter, points_front)
            painter.setPen(QPen(QColor(0, 243, 255, 30), 0.8))
            self._draw_polyline(painter, points_back)

    def _draw_polyline(self, painter: QPainter, points: list[QPointF]) -> None:
        if len(points) < 2:
            return
        for i in range(len(points) - 1):
            p1 = points[i]
            p2 = points[i + 1]
            if math.hypot(p1.x() - p2.x(), p1.y() - p2.y()) < 40.0:
                painter.drawLine(p1, p2)


class TelemetryGlobeWidget(QWidget):
    """Standalone telemetry globe panel for center-right HUD placement."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(220, 220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        self.globe = WireframeGlobe(self)
        self.globe.setMinimumSize(200, 200)
        layout.addWidget(self.globe, 1)


class DataStreamWidget(QWidget):
    """Matrix-style vertical scrolling event log."""

    _MAX_LINES = 40
    _LINE_HEIGHT = 16

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lines: list[str] = []
        self._scroll_offset = 0.0
        self.setMinimumHeight(80)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.timeout.connect(self._tick_scroll)
        self._scroll_timer.start(40)

        self.push_line("System: HolographicShell initialized")
        self.push_line("EventBus: awaiting telemetry stream")

    def push_line(self, text: str) -> None:
        self._lines.append(text[:120])
        if len(self._lines) > self._MAX_LINES:
            self._lines.pop(0)
        self.update()

    def seed_lines(self, lines: list[str]) -> None:
        for line in lines:
            self.push_line(line)

    def subscribe(self, bridge: "EventUiBridge") -> None:
        bridge.event_logged.connect(self._on_event_logged)

    def _on_event_logged(self, ev: object) -> None:
        if not isinstance(ev, EventLogEntry):
            return
        self.push_line(f"EventBus: {ev.event_type}")

    def _tick_scroll(self) -> None:
        self._scroll_offset += 0.6
        if self._scroll_offset >= self._LINE_HEIGHT:
            self._scroll_offset -= self._LINE_HEIGHT
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 60))

        font = QFont("Consolas", 8)
        painter.setFont(font)
        y = float(self.height()) - self._scroll_offset
        for line in reversed(self._lines):
            y -= self._LINE_HEIGHT
            if y + self._LINE_HEIGHT < 0:
                break
            if y > self.height():
                continue
            color = QColor(0, 255, 120, 200) if "Telemetry" in line else QColor(0, 243, 255, 180)
            painter.setPen(color)
            painter.drawText(8, int(y + self._LINE_HEIGHT - 4), line)


class CommandDeckGlassPanel(QWidget):
    """Semi-transparent glass base plate for the command deck."""

    def __init__(
        self,
        parent: QWidget | None = None,
        border_color: QColor | None = None,
    ) -> None:
        super().__init__(parent)
        self.border_color = border_color or QColor("#00F3FF")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bevel = 18.0

        path = QPainterPath()
        path.moveTo(0.0, bevel)
        path.lineTo(bevel, 0.0)
        path.lineTo(w - bevel, 0.0)
        path.lineTo(w, bevel)
        path.lineTo(w, h - bevel)
        path.lineTo(w - bevel, h)
        path.lineTo(bevel, h)
        path.lineTo(0.0, h - bevel)
        path.closeSubpath()

        painter.fillPath(path, QColor(12, 15, 28, 120))
        bc = self.border_color
        painter.setPen(QPen(QColor(bc.red(), bc.green(), bc.blue(), 80), 1.5))
        painter.drawPath(path)


class CpuRamTelemetryWidget(QWidget):
    """PyQtGraph System Status component."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        info_layout = QHBoxLayout()
        self.cpu_lbl = QLabel("CPU: 0%", self)
        self.ram_lbl = QLabel("RAM: 0%", self)
        for lbl in (self.cpu_lbl, self.ram_lbl):
            lbl.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #e8eaef;")
        info_layout.addWidget(self.cpu_lbl)
        info_layout.addStretch()
        info_layout.addWidget(self.ram_lbl)
        layout.addLayout(info_layout)

        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(None)
        self.plot_widget.getPlotItem().showGrid(x=True, y=True, alpha=0.15)
        self.plot_widget.getPlotItem().getAxis("bottom").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("left").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("bottom").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.getPlotItem().getAxis("left").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)

        self.cpu_data = [0.0] * 50
        self.ram_data = [0.0] * 50
        self.cpu_curve = self.plot_widget.plot(
            self.cpu_data,
            pen=pg.mkPen(color="#00F3FF", width=1.5),
            fillLevel=0,
            fillBrush=(0, 243, 255, 25),
        )
        self.ram_curve = self.plot_widget.plot(
            self.ram_data,
            pen=pg.mkPen(color="#FF00FF", width=1.5),
            fillLevel=0,
            fillBrush=(255, 0, 255, 15),
        )
        layout.addWidget(self.plot_widget, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_stats)
        self.timer.start(1000)

    def poll_stats(self) -> None:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        self.cpu_lbl.setText(f"CPU: {int(cpu)}%")
        self.ram_lbl.setText(f"RAM: {int(ram)}%")
        self.cpu_data.pop(0)
        self.cpu_data.append(cpu)
        self.ram_data.pop(0)
        self.ram_data.append(ram)
        self.cpu_curve.setData(self.cpu_data)
        self.ram_curve.setData(self.ram_data)


class NetworkTelemetryWidget(QWidget):
    """PyQtGraph Network telemetry component."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        info_layout = QHBoxLayout()
        self.down_lbl = QLabel("DOWN: 0.0 Mbps", self)
        self.up_lbl = QLabel("UP: 0.0 Mbps", self)
        for lbl in (self.down_lbl, self.up_lbl):
            lbl.setFont(QFont("Orbitron", 9, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #e8eaef;")
        info_layout.addWidget(self.down_lbl)
        info_layout.addStretch()
        info_layout.addWidget(self.up_lbl)
        layout.addLayout(info_layout)

        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(None)
        self.plot_widget.getPlotItem().showGrid(x=True, y=True, alpha=0.15)
        self.plot_widget.getPlotItem().getAxis("bottom").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("left").setStyle(showValues=False)
        self.plot_widget.getPlotItem().getAxis("bottom").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.getPlotItem().getAxis("left").setPen(pg.mkPen((0, 243, 255, 40)))
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)

        self.down_data = [0.0] * 50
        self.up_data = [0.0] * 50
        self.down_curve = self.plot_widget.plot(
            self.down_data,
            pen=pg.mkPen(color="#00F3FF", width=1.5),
            fillLevel=0,
            fillBrush=(0, 243, 255, 25),
        )
        self.up_curve = self.plot_widget.plot(
            self.up_data,
            pen=pg.mkPen(color="#FF00FF", width=1.5),
            fillLevel=0,
            fillBrush=(255, 0, 255, 15),
        )
        layout.addWidget(self.plot_widget, 1)

        net_io = psutil.net_io_counters()
        self.last_recv = net_io.bytes_recv
        self.last_sent = net_io.bytes_sent
        self.last_time = time.time()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_network)
        self.timer.start(1000)

    def poll_network(self) -> None:
        net_io = psutil.net_io_counters()
        curr_time = time.time()
        dt = max(curr_time - self.last_time, 1.0)

        down_bps = (net_io.bytes_recv - self.last_recv) / dt
        up_bps = (net_io.bytes_sent - self.last_sent) / dt

        self.last_recv = net_io.bytes_recv
        self.last_sent = net_io.bytes_sent
        self.last_time = curr_time

        down_mbps = (down_bps * 8.0) / (1024.0 * 1024.0)
        up_mbps = (up_bps * 8.0) / (1024.0 * 1024.0)

        self.down_lbl.setText(f"DOWN: {down_mbps:.1f} Mbps")
        self.up_lbl.setText(f"UP: {up_mbps:.1f} Mbps")

        self.down_data.pop(0)
        self.down_data.append(down_mbps)
        self.up_data.pop(0)
        self.up_data.append(up_mbps)
        self.down_curve.setData(self.down_data)
        self.up_curve.setData(self.up_data)


class DiagnosticsWidget(QWidget):
    """Diagnostics module with system metrics (globe lives in TelemetryGlobeWidget)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(140, 80)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.proc_lbl = QLabel("PROCESSES: 0", self)
        self.temp_lbl = QLabel("SYS TEMP: 39°C", self)
        self.disk_lbl = QLabel("DISK C: 0 GB", self)

        for lbl in (self.proc_lbl, self.temp_lbl, self.disk_lbl):
            lbl.setFont(QFont("Orbitron", 8, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #7a8499; letter-spacing: 1px;")
            layout.addWidget(lbl)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_diagnostics)
        self.timer.start(2000)
        self.poll_diagnostics()

    def poll_diagnostics(self) -> None:
        try:
            self.proc_lbl.setText(f"PROCESSES: {len(psutil.pids())}")
        except Exception:
            pass
        try:
            _, _, free = shutil.disk_usage("c:\\")
            free_gb = free / (1024.0 * 1024.0 * 1024.0)
            self.disk_lbl.setText(f"DISK C: {free_gb:.1f} GB")
        except Exception:
            self.disk_lbl.setText("DISK C: N/A")


class ModuleRegistryDialog(QDialog):
    """Dialog listing and toggling active system plugins."""

    def __init__(self, registry: ModuleRegistry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.setWindowTitle("Module Registry Control")
        self.resize(500, 420)
        self.setStyleSheet("""
            QDialog {
                background-color: #05050c;
                color: #e8eaef;
                border: 2px solid #00F3FF;
            }
            QLabel {
                color: #00F3FF;
                font-weight: bold;
                font-family: Orbitron;
            }
            QListWidget {
                background-color: #0a0a18;
                border: 1px solid rgba(0, 243, 255, 0.4);
                color: #e8eaef;
            }
            QPushButton {
                background-color: #0a1024;
                border: 1.5px solid #00F3FF;
                color: #00F3FF;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #00F3FF;
                color: #05050c;
            }
        """)

        layout = QVBoxLayout(self)
        title = QLabel("SYSTEM CONFIGURATION MATRIX", self)
        title.setFont(QFont("Orbitron", 12))
        layout.addWidget(title)

        self.list_widget = QListWidget(self)
        layout.addWidget(self.list_widget)
        self.update_list()

        btn_row = QHBoxLayout()
        toggle_btn = QPushButton("Toggle Module", self)
        toggle_btn.clicked.connect(self.toggle_module)
        btn_row.addWidget(toggle_btn)
        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def update_list(self) -> None:
        self.list_widget.clear()
        for mod in self.registry.list_module_status():
            state = "ACTIVE" if mod["enabled"] else "INACTIVE"
            text = f"[{mod['kind'].upper()}] {mod['module_id']} — {state}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, mod["module_id"])
            item.setForeground(
                QColor("#00F3FF") if mod["enabled"] else QColor("#7a8499")
            )
            self.list_widget.addItem(item)

    def toggle_module(self) -> None:
        current = self.list_widget.currentItem()
        if current is None:
            return
        mod_id = current.data(Qt.ItemDataRole.UserRole)
        self.registry.set_enabled(mod_id, not self.registry.is_enabled(mod_id))
        self.update_list()
