"""AURA design token and layout tests."""

from girlfriend.ui.shell.aura.layout_spec import (
    EDGE_MARGIN_PX,
    EXPECTED_REGION_NAMES,
    GAP_PX,
    AuraLayoutSpec,
    build_layout,
    layout_fits_canvas,
    validate_layout,
)
from girlfriend.ui.shell.aura.visual_fx import eased_step
from girlfriend.ui.themes.aura_tokens import AURA, AuraTokens


def test_aura_singleton() -> None:
    assert isinstance(AURA, AuraTokens)


def test_reference_palette() -> None:
    assert AURA.bg_deep == "#0a0f1f"
    assert AURA.primary == "#00ffff"
    assert AURA.secondary == "#a020f0"
    assert AURA.success == "#ccff00"
    assert AURA.glass_border == "rgba(0, 255, 255, 0.45)"
    assert AURA.text_primary == "#e0e0e0"


def test_token_constants() -> None:
    assert AURA.space_xl == 20
    assert AURA.glow_intensity == 1.44
    assert AURA.avatar_glow_opacity == 0.6
    assert AURA.glass_blur_radius == 12
    assert EDGE_MARGIN_PX == 24
    assert GAP_PX == 20


def test_eased_step_inout_quad() -> None:
    early = eased_step(0.0, 100.0, 0.25)
    assert early < 25.0
    assert eased_step(0.0, 100.0, 1.0) == 100.0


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
    assert spec.bottom_memory.h < 178
    assert len(validate_layout(spec)) == 0


def test_geometry_constants() -> None:
    spec = build_layout()
    assert spec.top_bar.h == 76
    assert spec.sidebar.w == 228
    assert spec.command_deck.h >= 56
