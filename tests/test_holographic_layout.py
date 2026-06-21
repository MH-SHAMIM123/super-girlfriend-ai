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
    LayoutSpec,
    build_layout,
    layout_fits_canvas,
)
from girlfriend.ui.shell.holographic.scene import HolographicScene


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
    assert spec.telemetry_globe.w >= 200
    assert abs(spec.avatar.x + spec.avatar.w / 2 - DESIGN_W / 2) < 4.0
    assert abs(spec.radar.x + spec.radar.w / 2 - DESIGN_W / 2) < 4.0
    assert spec.command_deck_base.y <= spec.command_row1[0].y
    assert spec.command_deck_base.bottom >= spec.command_row2[0].bottom
    assert spec.footer.bottom <= DESIGN_H
    assert spec.radar.bottom <= spec.footer.y
    assert abs(spec.radar.x + spec.radar.w / 2 - DESIGN_W / 2) < 2.0
    assert len(spec.command_row1) == 3
    assert len(spec.command_row2) == 3


def test_layout_scales_to_custom_16_9_canvas() -> None:
    spec = build_layout(1280, 720)
    assert layout_fits_canvas(spec, 1280, 720)
    assert spec.radar.bottom <= 720


def test_holographic_scene_rect(qapp) -> None:
    scene = HolographicScene()
    rect = scene.sceneRect()
    assert rect.width() == DESIGN_W
    assert rect.height() == DESIGN_H


def test_scanline_overlay_item(qapp) -> None:
    item = ScanlineOverlayItem()
    assert item.boundingRect() == QRectF(0, 0, DESIGN_W, DESIGN_H)


def test_radar_hud_item(qapp) -> None:
    item = RadarHudItem(300, 140)
    assert item.boundingRect().width() == 300
    assert item.boundingRect().height() == 140
    assert item.isVisible()
