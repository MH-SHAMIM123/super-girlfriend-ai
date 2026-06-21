"""Holographic design token reference values."""

from girlfriend.ui.themes.holographic_tokens import HOLO, HolographicTokens


def test_holo_singleton() -> None:
    assert isinstance(HOLO, HolographicTokens)


def test_reference_palette() -> None:
    assert HOLO.bg_deep == "#05070D"
    assert HOLO.primary == "#00F2FF"
    assert HOLO.secondary == "#B026FF"
    assert HOLO.accent == "#FF4FD8"
    assert HOLO.glass_border == "rgba(0,242,255,0.22)"


def test_spacing_grid() -> None:
    assert HOLO.space_xs == 8
    assert HOLO.space_sm == 16
    assert HOLO.space_md == 24
    assert HOLO.space_lg == 32
    assert HOLO.radius_md == 12
