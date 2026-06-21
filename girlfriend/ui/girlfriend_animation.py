"""
Avatar panel: prefers ``idle.gif`` / ``talking.gif`` via ``QMovie``; falls back to
PNGs in ``ui/assets/girl_sprites``. Optional ``happy.png`` for upbeat idle states.
"""

from __future__ import annotations

import logging
import math
import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QMovie, QPainter, QPixmap, qAlpha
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


def _color_dist(a: QColor, b: QColor) -> float:
    return math.sqrt(
        (a.red() - b.red()) ** 2
        + (a.green() - b.green()) ** 2
        + (a.blue() - b.blue()) ** 2
    )


def _has_transparent_alpha(img: QImage) -> bool:
    """True when the asset already carries a meaningful alpha channel."""
    w, h = img.width(), img.height()
    if w < 4 or h < 4:
        return False
    samples = (
        (w // 2, h // 2),
        (w // 3, h // 3),
        (2 * w // 3, h // 3),
        (w // 4, h // 2),
        (3 * w // 4, h // 2),
    )
    transparent = 0
    for x, y in samples:
        if qAlpha(img.pixel(x, y)) < 240:
            transparent += 1
    return transparent >= 2


def _sample_backdrop_colors(img: QImage) -> list[QColor]:
    w, h = img.width(), img.height()
    points = (
        (1, 1),
        (w - 2, 1),
        (1, h - 2),
        (w - 2, h - 2),
        (w // 2, 1),
        (w // 2, h - 2),
        (1, h // 2),
        (w - 2, h // 2),
    )
    return [QColor(img.pixel(x, y)) for x, y in points]


def _matches_backdrop(c: QColor, refs: list[QColor], tolerance: float) -> bool:
    if c.alpha() < 16:
        return True
    return min(_color_dist(c, ref) for ref in refs) <= tolerance


def _clear_pixel(img: QImage, x: int, y: int) -> None:
    """Write fully transparent pixel (PyQt6 QColor.alpha() ignores ARGB storage)."""
    rgb = img.pixel(x, y) & 0x00FFFFFF
    img.setPixel(x, y, rgb)


def _strip_sprite_backdrop(src: QPixmap, tolerance: float = 24.0) -> QPixmap:
    """
    Remove a flat studio backdrop without touching the character interior.

    Uses edge-connected flood fill from border pixels only — never global color
    heuristics that would erase skin, yellow shirts, etc.
    """
    if src.isNull():
        return src
    img = src.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    if w < 4 or h < 4:
        return src

    if _has_transparent_alpha(img):
        return src

    refs = _sample_backdrop_colors(img)
    from collections import deque

    visited = bytearray(w * h)
    queue: deque[tuple[int, int]] = deque()

    def _idx(x: int, y: int) -> int:
        return y * w + x

    def _try_seed(x: int, y: int) -> None:
        i = _idx(x, y)
        if visited[i]:
            return
        if _matches_backdrop(QColor(img.pixel(x, y)), refs, tolerance):
            visited[i] = 1
            queue.append((x, y))

    for x in range(w):
        _try_seed(x, 0)
        _try_seed(x, h - 1)
    for y in range(h):
        _try_seed(0, y)
        _try_seed(w - 1, y)

    while queue:
        x, y = queue.popleft()
        _clear_pixel(img, x, y)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if nx < 0 or ny < 0 or nx >= w or ny >= h:
                continue
            i = _idx(nx, ny)
            if visited[i]:
                continue
            if _matches_backdrop(QColor(img.pixel(nx, ny)), refs, tolerance):
                visited[i] = 1
                queue.append((nx, ny))

    return QPixmap.fromImage(img)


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

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        transparent_background: bool = False,
    ) -> None:
        super().__init__(parent)
        self._transparent_background = bool(transparent_background)
        self.setMinimumSize(280, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, self._transparent_background)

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
        if not self._transparent_background:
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

        cache_key = f"{state}:{tick}:t{int(self._transparent_background)}"
        if self._scaled.isNull() or w != self._cache_w or h != self._cache_h or cache_key != self._cache_key:
            cleaned = _strip_sprite_backdrop(src) if self._transparent_background else src
            target_h = int(h * 0.92) if self._transparent_background else h
            self._scaled = cleaned.scaled(
                w,
                target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._cache_w, self._cache_h, self._cache_key = w, h, cache_key

        x = max(0, (w - self._scaled.width()) // 2)
        y = max(0, (h - self._scaled.height()) // 2)
        if self._transparent_background:
            y = max(0, int(h * 0.02))
        painter.drawPixmap(x, y, self._scaled)

    def sizeHint(self) -> QSize:
        return QSize(360, 520)
