"""Photorealistic AURA portrait integrated with rotating HUD rings."""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QSizePolicy, QWidget

from girlfriend.ui.themes.aura_tokens import AURA


def _aura_portrait_path() -> Path:
    base = Path(__file__).resolve().parents[3] / "assets" / "aura" / "avatar_portrait.png"
    if base.is_file():
        return base
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        alt = Path(sys._MEIPASS) / "girlfriend" / "ui" / "assets" / "aura" / "avatar_portrait.png"
        if alt.is_file():
            return alt
    return base


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha != 255:
        c.setAlpha(alpha)
    return c


class AuraAvatarHudWidget(QWidget):
    """Reference-style avatar: cosmic HUD, circular portrait, pedestal base."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(300, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._speaking = False
        self._angle_outer = 0.0
        self._angle_mid = 0.0
        self._angle_inner = 0.0
        self._pulse = 0.0
        self._scan_y = 0.0
        self._portrait = QPixmap(str(_aura_portrait_path()))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_speaking(self, active: bool) -> None:
        self._speaking = active

    def sizeHint(self):
        from PyQt6.QtCore import QSize

        return QSize(420, 520)

    def _tick(self) -> None:
        speed = 0.75 if self._speaking else 0.4
        self._angle_outer = (self._angle_outer + speed) % 360.0
        self._angle_mid = (self._angle_mid - speed * 1.35) % 360.0
        self._angle_inner = (self._angle_inner + speed * 1.9) % 360.0
        self._pulse = (self._pulse + 0.06) % (2 * math.pi)
        self._scan_y = (self._scan_y + 1.8) % 220.0
        self.update()

    def _draw_ring_set(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        radius: float,
        angle: float,
        color: str,
        alpha: int,
        *,
        dashed: bool = True,
        ticks: bool = True,
    ) -> None:
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(angle)
        painter.translate(-cx, -cy)
        painter.setPen(QPen(_color(color, alpha), 2.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))
        if dashed:
            dash_pen = QPen(_color(color, alpha // 2), 1.2, Qt.PenStyle.DashLine)
            painter.setPen(dash_pen)
            painter.drawEllipse(
                int(cx - radius * 0.93), int(cy - radius * 0.93), int(radius * 1.86), int(radius * 1.86)
            )
        if ticks:
            for tick in range(0, 360, 18):
                rad = math.radians(tick)
                inner = radius - 10
                painter.setPen(QPen(_color(color, alpha - 25), 1.4))
                painter.drawLine(
                    int(cx + inner * math.cos(rad)),
                    int(cy + inner * math.sin(rad)),
                    int(cx + radius * math.cos(rad)),
                    int(cy + radius * math.sin(rad)),
                )
        painter.restore()

    def _draw_hex_collar(self, painter: QPainter, cx: float, cy: float, radius: float) -> None:
        pulse_a = int(150 + 80 * math.sin(self._pulse)) if self._speaking else 90
        path = QPainterPath()
        neck_y = cy + radius * 0.62
        size = radius * 0.22
        for i in range(6):
            angle = math.radians(60 * i - 30)
            x = cx + size * math.cos(angle)
            y = neck_y + size * 0.55 * math.sin(angle)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        path.closeSubpath()
        painter.setPen(QPen(_color(AURA.primary, pulse_a), 2.0))
        painter.setBrush(_color(AURA.primary, pulse_a // 4))
        painter.drawPath(path)

    def _draw_portrait(self, painter: QPainter, cx: float, cy: float, radius: float) -> None:
        if self._portrait.isNull():
            return
        breath = 1.0 + (0.018 if self._speaking else 0.01) * math.sin(self._pulse)
        draw_r = radius * breath
        painter.save()
        clip = QPainterPath()
        clip.addEllipse(cx - draw_r, cy - draw_r, draw_r * 2, draw_r * 2)
        painter.setClipPath(clip)

        side = int(draw_r * 2.35)
        scaled = self._portrait.scaled(
            side,
            side,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        px = int(cx - scaled.width() / 2)
        py = int(cy - scaled.height() / 2 - draw_r * 0.06)
        painter.drawPixmap(px, py, scaled)

        shade = QRadialGradient(cx, cy, draw_r)
        shade.setColorAt(0.0, _color("#000000", 0))
        shade.setColorAt(0.72, _color("#000000", 0))
        shade.setColorAt(1.0, _color("#05070A", 200))
        painter.setBrush(QBrush(shade))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(cx - draw_r), int(cy - draw_r), int(draw_r * 2), int(draw_r * 2))

        scan_alpha = 55 if self._speaking else 30
        scan_y = cy - draw_r + (self._scan_y % (draw_r * 2))
        scan_grad = QLinearGradient(cx - draw_r, scan_y, cx + draw_r, scan_y + 8)
        scan_grad.setColorAt(0.0, _color(AURA.primary, 0))
        scan_grad.setColorAt(0.5, _color(AURA.primary, scan_alpha))
        scan_grad.setColorAt(1.0, _color(AURA.primary, 0))
        painter.setBrush(QBrush(scan_grad))
        painter.drawRect(int(cx - draw_r), int(scan_y), int(draw_r * 2), 6)
        painter.restore()

        rim_alpha = int(170 + 50 * math.sin(self._pulse)) if self._speaking else 120
        painter.setPen(QPen(_color(AURA.primary, rim_alpha), 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(int(cx - draw_r), int(cy - draw_r), int(draw_r * 2), int(draw_r * 2))
        painter.setPen(QPen(_color(AURA.secondary, rim_alpha // 2), 1.0))
        painter.drawEllipse(
            int(cx - draw_r - 4), int(cy - draw_r - 4), int((draw_r + 4) * 2), int((draw_r + 4) * 2)
        )

    def _draw_platform(self, painter: QPainter, cx: float, cy: float, radius: float) -> None:
        platform_y = cy + radius * 0.78
        plat_w = radius * 1.55
        glow = QRadialGradient(cx, platform_y, plat_w)
        glow.setColorAt(0.0, _color(AURA.primary, 70 if self._speaking else 40))
        glow.setColorAt(1.0, _color(AURA.primary, 0))
        painter.setBrush(QBrush(glow))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(cx - plat_w), int(platform_y - plat_w * 0.15), int(plat_w * 2), int(plat_w * 0.45))

        painter.setPen(QPen(_color(AURA.primary, 130), 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(
            int(cx - plat_w * 0.85),
            int(platform_y - 6),
            int(plat_w * 1.7),
            int(radius * 0.28),
            0,
            180 * 16,
        )
        inner = QPen(_color(AURA.secondary, 80), 1.2, Qt.PenStyle.DotLine)
        painter.setPen(inner)
        painter.drawArc(
            int(cx - plat_w * 0.65),
            int(platform_y),
            int(plat_w * 1.3),
            int(radius * 0.18),
            0,
            180 * 16,
        )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h * 0.44
        radius = min(w, h) * 0.36

        bg = QRadialGradient(cx, cy, min(w, h) * 0.62)
        bg.setColorAt(0.0, _color("#0D1F35", 220))
        bg.setColorAt(0.45, _color("#081220", 160))
        bg.setColorAt(1.0, _color(AURA.bg_deep, 0))
        painter.fillRect(self.rect(), bg)

        for rf, angle, color, alpha in [
            (1.12, self._angle_outer, AURA.primary, int(108 * AURA.glow_intensity)),
            (1.0, self._angle_outer, AURA.primary, int(156 * AURA.glow_intensity)),
            (0.86, self._angle_mid, AURA.secondary, int(132 * AURA.glow_intensity)),
            (0.72, self._angle_inner, AURA.primary, int(120 * AURA.glow_intensity)),
        ]:
            self._draw_ring_set(painter, cx, cy, radius * rf, angle, color, min(255, alpha))

        bloom_radius = radius * 1.25
        bloom = QRadialGradient(cx, cy, bloom_radius)
        bloom.setColorAt(0.0, _color("#00ffff", int(255 * AURA.avatar_glow_opacity)))
        bloom.setColorAt(0.45, _color(AURA.secondary, int(45 * AURA.glow_intensity)))
        bloom.setColorAt(1.0, _color("#00ffff", 0))
        painter.setBrush(QBrush(bloom))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            int(cx - bloom_radius), int(cy - bloom_radius), int(bloom_radius * 2), int(bloom_radius * 2)
        )

        self._draw_portrait(painter, cx, cy, radius * 0.88)
        self._draw_hex_collar(painter, cx, cy, radius * 0.88)
        self._draw_platform(painter, cx, cy, radius * 0.88)

        if self._speaking:
            aura = QRadialGradient(cx, cy, radius * 1.35)
            aura.setColorAt(0.0, _color("#00ffff", int(70 * AURA.glow_intensity)))
            aura.setColorAt(1.0, _color("#00ffff", 0))
            painter.setBrush(QBrush(aura))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(
                int(cx - radius * 1.35), int(cy - radius * 1.35), int(radius * 2.7), int(radius * 2.7)
            )
