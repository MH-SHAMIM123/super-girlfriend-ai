"""Startup shell routing tests."""

from __future__ import annotations

import pytest

pytest.importorskip("PyQt6")

from girlfriend.ui.themes.theme_provider import is_aura_theme, is_holographic_theme, normalize_theme
from girlfriend.utils.config_manager import ConfigManager


def test_normalize_theme_aliases() -> None:
    assert normalize_theme("mission_control") == "holographic"
    assert normalize_theme("holographic") == "holographic"
    assert normalize_theme("Mission Control") == "holographic"
    assert normalize_theme("aura") == "aura"
    assert normalize_theme("dark") == "dark"


def test_is_aura_theme() -> None:
    assert is_aura_theme("aura") is True
    assert is_aura_theme("holographic") is False


def test_is_holographic_theme() -> None:
    assert is_holographic_theme("mission_control") is True
    assert is_holographic_theme("cyberpunk_glass") is False


def test_config_defaults_to_aura(tmp_path) -> None:
    cfg = ConfigManager(path=tmp_path / "settings.json")
    assert cfg.ensure_canonical_theme() == "aura"
    assert cfg.get("theme") == "aura"
