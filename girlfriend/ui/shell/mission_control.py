"""Backward-compatible shim — use AuraShell as Mission Control."""

from girlfriend.ui.shell.aura_shell import AuraShell

MissionControlShell = AuraShell

__all__ = ["MissionControlShell", "AuraShell"]
