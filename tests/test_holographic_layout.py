"""Holographic shell layout smoke tests (requires PyQt6)."""

from __future__ import annotations

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QRectF
from PyQt6.QtWidgets import QApplication

from girlfriend.ui.shell.holographic.items import RadarHudItem, ScanlineOverlayItem
from girlfriend.ui.shell.holographic.layout_spec import (
    DESIGN_H,
    DESIGN_W,
    EDGE_MARGIN_PX,
    UNIFIED_COMMAND_COUNT,
    LayoutSpec,
    build_layout,
    compute_compression,
    layout_fits_canvas,
    validate_layout,
)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_design_canvas_dimensions() -> None:
    assert DESIGN_W == 1920
    assert DESIGN_H == 1080
    assert abs((DESIGN_W / DESIGN_H) - (16 / 9)) < 0.01


def test_layout_spec_relative_and_fits_canvas() -> None:
    spec = LayoutSpec.default()
    assert layout_fits_canvas(spec)
    assert spec.chat.x >= 0
    assert spec.data_stream.y >= spec.chat.bottom
    assert spec.data_stream.x == spec.chat.x
    assert spec.header_logo.x >= EDGE_MARGIN_PX
    assert spec.header_live.right <= DESIGN_W - EDGE_MARGIN_PX
    assert spec.command_deck_base.y <= spec.command_row_unified[0].y
    assert spec.command_deck_base.bottom >= spec.command_row_unified[-1].bottom
    assert spec.radar.y >= spec.telemetry_globe.bottom - 1.0
    assert spec.radar.x == spec.telemetry_globe.x
    assert abs(spec.radar.w - spec.telemetry_globe.w) < 1.0
    assert spec.radar.bottom <= spec.command_deck_base.y + 2.0
    assert len(spec.command_row_unified) == UNIFIED_COMMAND_COUNT
    assert spec.avatar_status.bottom <= spec.command_deck_base.y + 2.0


def test_avatar_left_of_globe_left_of_right_stack() -> None:
    spec = LayoutSpec.default()
    gap = 2.0
    assert spec.chat.right + gap <= spec.avatar.x
    assert spec.avatar.right + gap <= spec.telemetry_globe.x
    assert spec.telemetry_globe.right + gap <= spec.system_status.x


@pytest.mark.parametrize("compression", [1.0, 0.85, 0.65])
def test_no_overlap_center_row_at_compression(compression: float) -> None:
    spec = build_layout(DESIGN_W, DESIGN_H, compression=compression)
    assert layout_fits_canvas(spec)
    assert validate_layout(spec) == []


def test_edge_margins_respected() -> None:
    spec = LayoutSpec.default()
    assert spec.chat.x >= EDGE_MARGIN_PX
    assert spec.system_status.right <= DESIGN_W - EDGE_MARGIN_PX


def test_compression_shrinks_command_deck_elements() -> None:
    """Compression tightens unified command bar button height; side columns unchanged."""
    full = build_layout(compression=1.0)
    compressed = build_layout(compression=0.65)
    assert compressed.chat.w == full.chat.w
    assert compressed.system_status.w == full.system_status.w
    assert compressed.command_row_unified[0].h < full.command_row_unified[0].h
    assert compressed.compression == 0.65


def test_compute_compression() -> None:
    assert compute_compression(1920, 1080) == 1.0
    assert compute_compression(960, 540) == 0.5
    assert compute_compression(0, 0) == 1.0


def test_layout_scales_to_custom_16_9_canvas() -> None:
    spec = build_layout(1280, 720)
    assert layout_fits_canvas(spec, 1280, 720)
    assert spec.radar.bottom <= 720


def test_scanline_overlay_item(qapp) -> None:
    item = ScanlineOverlayItem()
    assert item.boundingRect() == QRectF(0, 0, DESIGN_W, DESIGN_H)


def test_radar_hud_item(qapp) -> None:
    item = RadarHudItem(300, 140)
    assert item.boundingRect().width() == 300
    assert item.boundingRect().height() == 140
    assert item.isVisible()
    assert len(item.blips) >= 4
    item._tick()
    assert len(item._trail) >= 1
    item.resize_item(200, 100)
    assert item.boundingRect().width() == 200


def test_shell_fit_scales_scene_on_resize(qapp) -> None:
    from girlfriend.ui.shell.holographic_shell import HolographicShell

    shell = HolographicShell()
    shell.resize(1280, 720)
    qapp.processEvents()
    shell.view.fit_design_canvas()
    qapp.processEvents()
    scale = shell.view.transform().m11()
    assert scale < 1.0
    shell.close()


def test_clamp_window_size_to_screen(qapp) -> None:
    from girlfriend.ui.shell.holographic_shell import clamp_window_size_to_screen
    from PyQt6.QtGui import QGuiApplication

    w, h = clamp_window_size_to_screen(1920, 1080)
    screen = QGuiApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        assert w <= avail.width()
        assert h <= avail.height()
    assert w >= 960
    assert h >= 540
