"""Backward-compatible shim — use HolographicShell instead."""

from girlfriend.ui.shell.holographic_shell import HolographicShell

MissionControlShell = HolographicShell

__all__ = ["MissionControlShell", "HolographicShell"]
