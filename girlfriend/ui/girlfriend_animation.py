"""
Avatar panel: prefers ``idle.gif`` / ``talking.gif`` via ``QMovie``; falls back to
PNGs in ``ui/assets/girl_sprites``. Optional ``happy.png`` for upbeat idle states.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QColor, QLinearGradient, QMovie, QPainter, QPixmap
from PyQt6.QtWidgets import QSizePolicy, QWidget

from girlfriend.domain import emotions as ge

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


def _sprites_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        alt = Path(sys._MEIPASS) / "girlfriend" / "ui" / "assets" / "girl_sprites"
        if alt.is_dir():
            return alt
    return _SPRITES_DIR


def _load_png(name: str) -> QPixmap:
    path = _sprites_dir() / f"{name}.png"
    if not path.is_file():
        return QPixmap()
    pm = QPixmap(str(path))
    if pm.isNull():
        logger.warning("Could not decode sprite: %s", path)
    return pm


class GirlfriendAnimationWidget(QWidget):
    """
    Displays ``idle.gif`` / ``talking.gif`` with ``QMovie`` when present, else PNGs.

    While TTS is active, shows ``talking.gif`` (or ``talking.png``); otherwise ``idle``.
    When idle, may show ``happy.png`` for upbeat emotions if that file exists.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._emotion = ge.EMOTION_NEUTRAL
        self._speaking = False

        self._dir = _sprites_dir()
        self._movie_idle = QMovie(str(self._dir / "idle.gif"), parent=self)
        self._movie_talking = QMovie(str(self._dir / "talking.gif"), parent=self)
        for m in (self._movie_idle, self._movie_talking):
            m.setCacheMode(QMovie.CacheMode.CacheAll)
            m.frameChanged.connect(self.update)

        self._idle_png = _load_png("idle")
        self._talking_png = _load_png("talking")
        self._happy_png = _load_png("happy")

        if self._movie_idle.isValid():
            self._movie_idle.start()
        elif self._idle_png.isNull():
            logger.warning(
                "Avatar idle asset missing. Add idle.gif or idle.png under %s",
                self._dir,
            )

        if self._movie_talking.isValid():
            self._movie_talking.start()
            self._movie_talking.setPaused(True)

        self._scaled: QPixmap = QPixmap()
        self._cache_w = 0
        self._cache_h = 0
        self._cache_key = ""

    def _sprite_state(self) -> str:
        if self._speaking:
            return "talk"
        if not self._happy_png.isNull() and self._emotion in _HAPPY_EMOTIONS:
            return "happy"
        return "idle"

    def _animation_tick(self) -> str:
        st = self._sprite_state()
        if st == "talk" and self._movie_talking.isValid():
            return f"talk:{self._movie_talking.currentFrameNumber()}"
        if st == "idle" and self._movie_idle.isValid():
            return f"idle:{self._movie_idle.currentFrameNumber()}"
        return f"{st}:static"

    def _source_pixmap(self) -> QPixmap:
        st = self._sprite_state()
        png_map = {"talk": self._talking_png, "happy": self._happy_png, "idle": self._idle_png}
        movie_map = {"talk": self._movie_talking, "idle": self._movie_idle}

        if st in movie_map:
            mv = movie_map[st]
            if mv.isValid():
                pm = mv.currentPixmap()
                if not pm.isNull() and pm.width() > 4 and pm.height() > 4:
                    return pm
        return png_map.get(st, self._idle_png)

    def _sync_movie_playback(self) -> None:
        if self._movie_idle.isValid():
            self._movie_idle.setPaused(self._sprite_state() != "idle")
        if self._movie_talking.isValid():
            want_talk = self._sprite_state() == "talk"
            self._movie_talking.setPaused(not want_talk)

    def _invalidate_scale_cache(self) -> None:
        self._scaled = QPixmap()
        self._cache_w = self._cache_h = 0
        self._cache_key = ""

    def set_emotion(self, emotion: str) -> None:
        self._emotion = emotion or ge.EMOTION_NEUTRAL
        self._invalidate_scale_cache()
        self._sync_movie_playback()
        self.update()

    def begin_speaking(self, _text: str) -> None:
        self._speaking = True
        self._invalidate_scale_cache()
        self._sync_movie_playback()
        self.update()

    def end_speaking(self, _text: str) -> None:
        self._speaking = False
        self._invalidate_scale_cache()
        self._sync_movie_playback()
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
        grad.setColorAt(0.0, QColor(13, 13, 26))
        grad.setColorAt(0.5, QColor(18, 18, 42))
        grad.setColorAt(1.0, QColor(10, 10, 24))
        painter.fillRect(self.rect(), grad)

        self._sync_movie_playback()
        state = self._sprite_state()
        tick = self._animation_tick()
        src = self._source_pixmap()
        if src.isNull():
            src = self._idle_png
        if src.isNull():
            painter.setPen(QColor(90, 40, 70))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                f"Add idle.gif or idle.png to:\n{self._dir}",
            )
            return

        cache_key = f"{state}:{tick}"
        if self._scaled.isNull() or w != self._cache_w or h != self._cache_h or cache_key != self._cache_key:
            self._scaled = src.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._cache_w, self._cache_h, self._cache_key = w, h, cache_key

        x = max(0, (w - self._scaled.width()) // 2)
        y = max(0, (h - self._scaled.height()) // 2)
        painter.drawPixmap(x, y, self._scaled)

    def sizeHint(self) -> QSize:
        return QSize(360, 520)
