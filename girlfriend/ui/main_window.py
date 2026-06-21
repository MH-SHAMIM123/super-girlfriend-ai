"""Primary PyQt6 shell — delegates to Central Intelligence Dashboard."""

from __future__ import annotations

from typing import Optional

from girlfriend.ui.shell.dashboard_shell import DashboardShell
from girlfriend.utils.config_manager import ConfigManager

MainWindow = DashboardShell

__all__ = ["MainWindow", "DashboardShell"]
