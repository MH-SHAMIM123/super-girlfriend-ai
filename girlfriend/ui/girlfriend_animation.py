"""
Sprite-based avatar: loads PNGs from ``ui/assets/girl_sprites`` (idle, talking, happy)
and scales them to fit the left panel while preserving aspect ratio.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PyQt6.QtWidgets import QSizePolicy, QWidget

from girlfriend.commands import girlfriend_emotions as ge

logger = logging.getLogger(__name__)

_SPRITES_DIR = Path(__file__).resolve().parent / "assets" / "girl_sprites"

_HAPPY_EMOTIONS = frozenset(
    {
        ge.EMOTION_HAPPY,
        ge.EMOTION_LOVING,
        ge.EMOTION_PLAYFUL,
        ge.EMOTION_BLUSHING,
    }
)


def _load_png(name: str) -> QPixmap:
    path = _SPRITES_DIR / f"{name}.png"
    if not path.is_file():
        return QPixmap()
    pm = QPixmap(str(path))
    if pm.isNull():
        logger.warning("Could not decode sprite: %s", path)
    return pm


class GirlfriendAnimationWidget(QWidget):
    """
    Displays raster sprites from ``girlfriend/ui/assets/girl_sprites/``.

    While TTS is active, shows ``talking.png`` when present; otherwise ``idle.png``.
    When idle, may show ``happy.png`` for upbeat emotions if that file exists.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._emotion = ge.EMOTION_NEUTRAL
        self._speaking = False

        self._idle = _load_png("idle")
        self._talking = _load_png("talking")
        self._happy = _load_png("happy")

        if self._idle.isNull():
            logger.warning(
                "Avatar idle sprite missing or invalid. Add %s",
                _SPRITES_DIR / "idle.png",
            )

        self._scaled: QPixmap = QPixmap()
        self._cache_w = 0
        self._cache_h = 0
        self._cache_state = ""

    def _sprite_state(self) -> str:
        if self._speaking:
            return "talk" if not self._talking.isNull() else "idle"
        if not self._happy.isNull() and self._emotion in _HAPPY_EMOTIONS:
            return "happy"
        return "idle"

    def _source_pixmap(self) -> QPixmap:
        st = self._sprite_state()
        if st == "talk":
            return self._talking
        if st == "happy":
            return self._happy
        return self._idle

    def _invalidate_scale_cache(self) -> None:
        self._scaled = QPixmap()
        self._cache_w = self._cache_h = 0
        self._cache_state = ""

    def set_emotion(self, emotion: str) -> None:
        self._emotion = emotion or ge.EMOTION_NEUTRAL
        self._invalidate_scale_cache()
        self.update()

    def begin_speaking(self, _text: str) -> None:
        self._speaking = True
        self._invalidate_scale_cache()
        self.update()

    def end_speaking(self, _text: str) -> None:
        self._speaking = False
        self._invalidate_scale_cache()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._invalidate_scale_cache()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        grad = QLinearGradient(0.0, 0.0, 0.0, float(h))
        grad.setColorAt(0.0, QColor(255, 228, 236))
        grad.setColorAt(1.0, QColor(248, 210, 228))
        painter.fillRect(self.rect(), grad)

        state = self._sprite_state()
        src = self._source_pixmap()
        if src.isNull():
            src = self._idle
        if src.isNull():
            painter.setPen(QColor(90, 40, 70))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                f"Add idle.png to:\n{_SPRITES_DIR}",
            )
            return

        if self._scaled.isNull() or w != self._cache_w or h != self._cache_h or state != self._cache_state:
            self._scaled = src.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._cache_w, self._cache_h, self._cache_state = w, h, state

        x = max(0, (w - self._scaled.width()) // 2)
        y = max(0, (h - self._scaled.height()) // 2)
        painter.drawPixmap(x, y, self._scaled)

    def sizeHint(self) -> QSize:
        return QSize(360, 520)
