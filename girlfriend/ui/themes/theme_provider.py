"""Runtime theme loading and hot-swap."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import QApplication, QWidget

from girlfriend.ui.themes.tokens import ThemeTokens

logger = logging.getLogger(__name__)

_BUILTIN_THEMES = {
    "cyberpunk_glass": ThemeTokens(theme_id="cyberpunk_glass"),
    "dark": ThemeTokens(
        theme_id="dark",
        accent_cyan="#c050ff",
        accent_magenta="#ff4fa3",
    ),
}


def _themes_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "girlfriend" / "ui" / "themes"
        if bundled.is_dir():
            return bundled
    return Path(__file__).resolve().parent


class ThemeProvider:
    """Loads QSS by theme id and applies to the application."""

    def __init__(self, theme_id: str = "cyberpunk_glass") -> None:
        self._theme_id = theme_id
        self._tokens = _BUILTIN_THEMES.get(theme_id, _BUILTIN_THEMES["cyberpunk_glass"])
        self._stylesheet = ""

    @property
    def theme_id(self) -> str:
        return self._theme_id

    @property
    def tokens(self) -> ThemeTokens:
        return self._tokens

    def load(self, theme_id: Optional[str] = None) -> str:
        tid = theme_id or self._theme_id
        self._theme_id = tid
        self._tokens = _BUILTIN_THEMES.get(tid, _BUILTIN_THEMES["cyberpunk_glass"])
        path = _themes_dir() / tid / "stylesheet.qss"
        if not path.is_file() and tid != "cyberpunk_glass":
            path = _themes_dir() / "cyberpunk_glass" / "stylesheet.qss"
        legacy = Path(__file__).resolve().parent.parent / "styles.qss"
        if path.is_file():
            self._stylesheet = path.read_text(encoding="utf-8")
        elif legacy.is_file() and tid == "dark":
            self._stylesheet = legacy.read_text(encoding="utf-8")
        else:
            logger.error("Theme stylesheet missing: %s", path)
            self._stylesheet = ""
        return self._stylesheet

    def apply(self, app: Optional[QApplication] = None) -> None:
        qapp = app or QApplication.instance()
        if qapp is None:
            return
        if not self._stylesheet:
            self.load(self._theme_id)
        qapp.setStyleSheet(self._stylesheet)

    def reload(self, theme_id: Optional[str] = None) -> None:
        self.load(theme_id)
        self.apply()

    def apply_to_widget(self, widget: QWidget) -> None:
        if self._stylesheet:
            widget.setStyleSheet(self._stylesheet)
