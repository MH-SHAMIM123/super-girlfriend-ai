"""Primary PyQt6 shell — delegates to AURA or legacy dashboards."""

from __future__ import annotations

import logging
from typing import Optional, Union

from PyQt6.QtWidgets import QWidget

from girlfriend.ui.shell.dashboard_shell import DashboardShell
from girlfriend.ui.themes.theme_provider import (
    ThemeProvider,
    is_aura_theme,
    is_holographic_theme,
    normalize_theme,
)
from girlfriend.utils.config_manager import ConfigManager

logger = logging.getLogger(__name__)


def create_main_window(
    config: Optional[ConfigManager] = None,
    parent: Optional[QWidget] = None,
) -> Union["DashboardShell", "AuraShell", "HolographicShell"]:
    """Resolve and construct the correct shell for the persisted theme."""
    cfg = config or ConfigManager()
    theme = cfg.ensure_canonical_theme()
    logger.info("MainWindow routing: theme=%s", theme)

    if is_aura_theme(theme):
        from girlfriend.ui.shell.aura_shell import AuraShell

        shell = AuraShell(config=cfg, parent=parent)
        logger.info("Loaded shell: AuraShell")
        return shell

    if is_holographic_theme(theme):
        from girlfriend.ui.shell.holographic_shell import HolographicShell

        shell = HolographicShell(config=cfg, parent=parent)
        logger.info("Loaded shell: HolographicShell")
        return shell

    shell = DashboardShell(config=cfg, parent=parent)
    logger.info("Loaded shell: DashboardShell")
    return shell


def MainWindow(config: Optional[ConfigManager] = None, parent: Optional[QWidget] = None):
    return create_main_window(config=config, parent=parent)


def force_ui_refresh(window: QWidget) -> None:
    """Apply theme and repaint the active shell before first paint."""
    cfg = getattr(window, "_config", None)
    theme = "aura"
    if cfg is not None:
        theme = cfg.ensure_canonical_theme()
    ThemeProvider(theme).apply()
    if hasattr(window, "_fit_scene_to_view"):
        window._fit_scene_to_view()
    if hasattr(window, "_refresh_scene"):
        window._refresh_scene()
    window.update()
    window.repaint()


__all__ = ["MainWindow", "DashboardShell", "create_main_window", "force_ui_refresh"]
