"""AURA design token and layout tests."""

from girlfriend.ui.shell.aura.layout_spec import (
    EXPECTED_REGION_NAMES,
    AuraLayoutSpec,
    build_layout,
    layout_fits_canvas,
    validate_layout,
)
from girlfriend.ui.themes.aura_tokens import AURA, AuraTokens


def test_aura_singleton() -> None:
    assert isinstance(AURA, AuraTokens)


def test_reference_palette() -> None:
    assert AURA.bg_deep == "#05070A"
    assert AURA.primary == "#00D2FF"
    assert AURA.secondary == "#BD00FF"
    assert AURA.success == "#00FF85"
    assert AURA.glass_border == "rgba(0,242,255,0.20)"


def test_layout_fits_canvas() -> None:
    spec = build_layout()
    assert layout_fits_canvas(spec)
    assert len(validate_layout(spec)) == 0


def test_expected_regions() -> None:
    spec = AuraLayoutSpec.default()
    names = tuple(name for name, _ in __import__(
        "girlfriend.ui.shell.aura.layout_spec", fromlist=["iter_layout_regions"]
    ).iter_layout_regions(spec))
    assert names == EXPECTED_REGION_NAMES
    assert len(names) == 9


def test_compression_layout() -> None:
    from girlfriend.ui.shell.aura.layout_spec import build_layout, compute_compression

    assert compute_compression(1920, 1080) == 1.0
    spec = build_layout(compression=0.8)
    assert spec.bottom_memory.h < 200
    assert len(validate_layout(spec)) == 0


def test_geometry_constants() -> None:
    spec = build_layout()
    assert spec.top_bar.h == 72
    assert spec.sidebar.w == 240
    assert spec.command_deck.h == 80
