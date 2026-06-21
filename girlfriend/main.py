"""
Application entry: environment bootstrap, logging, and Qt event loop.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import List, Optional

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from girlfriend.ui.main_window import create_main_window, force_ui_refresh
from girlfriend.ui.themes.theme_provider import ThemeProvider
from girlfriend.utils.config_manager import ConfigManager
from girlfriend.utils.helpers import env_flag, project_root
from girlfriend.utils.logger import setup_logging

logger = logging.getLogger(__name__)


def _bootstrap_dotenv() -> None:
    try:
        from dotenv import load_dotenv  # type: ignore import-not-found
    except ImportError:
        logger.debug("python-dotenv not installed; skipping .env load.")
        return
    root = project_root()
    env_path = root / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        logger.info("Loaded environment from %s", env_path)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Super Girlfriend desktop assistant")
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Deprecated: voice is always enabled by default.",
    )
    parser.add_argument(
        "--wake",
        action="store_true",
        help="Force wake-word gating on (default from settings.json).",
    )
    parser.add_argument(
        "--no-wake",
        action="store_true",
        help="Disable wake-word gating (useful for desktop-only typing).",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    _bootstrap_dotenv()
    args = parse_args(argv)
    setup_logging(level=logging.DEBUG if args.verbose else logging.INFO)

    app = QApplication(sys.argv)
    app.setApplicationName("Central Intelligence Dashboard")
    app.setOrganizationName("Code Synapse Technology LTD")

    from PyQt6.QtGui import QFont

    app.setFont(QFont("Segoe UI", 10))

    config = ConfigManager()
    config.merge_defaults({"theme": "holographic"})
    theme = config.ensure_canonical_theme()
    config.set("voice_enabled", True)
    if args.no_wake:
        config.set("require_wake_word", False)
    elif args.wake:
        config.set("require_wake_word", True)

    if env_flag("SGF_DEBUG"):
        logging.getLogger().setLevel(logging.DEBUG)

    ThemeProvider(theme).apply(app)
    logger.info("Startup theme applied: %s", theme)

    window = create_main_window(config=config)
    window.show()
    force_ui_refresh(window)
    QTimer.singleShot(0, lambda: force_ui_refresh(window))
    QTimer.singleShot(150, lambda: force_ui_refresh(window))
    logger.info("Window shown: %s", type(window).__name__)
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
