"""Integration tests: AURA shell proxy geometry and region separation."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PyQt6")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication

from girlfriend.ui.shell.aura.layout_spec import DESIGN_H, DESIGN_W, build_layout, iter_layout_regions
from girlfriend.ui.shell.aura_shell import AuraShell


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(scope="module")
def aura_shell(qapp):
    from girlfriend.utils.config_manager import ConfigManager

    cfg = ConfigManager()
    cfg.set("voice_enabled", False)
    shell = AuraShell(config=cfg)
    shell.resize(DESIGN_W, DESIGN_H)
    shell._sync_layout_and_view()
    qapp.processEvents()
    yield shell
    shell._bootstrap.stop_voice()
    shell.close()


def _scene_rect(shell: AuraShell, slot: str) -> QRectF:
    proxy = shell._slot_proxies[slot]
    return proxy.sceneBoundingRect()


def test_proxy_regions_do_not_overlap(aura_shell: AuraShell) -> None:
    spec = build_layout()
    gap = 4.0
    pairs = (
        ("sidebar", "hero"),
        ("hero", "metrics_column"),
        ("bottom_memory", "bottom_health"),
        ("command_deck", "bottom_memory"),
    )
    for a, b in pairs:
        ra = _scene_rect(aura_shell, a)
        rb = _scene_rect(aura_shell, b)
        separated = (
            ra.right() + gap <= rb.left()
            or rb.right() + gap <= ra.left()
            or ra.bottom() + gap <= rb.top()
            or rb.bottom() + gap <= ra.top()
        )
        assert separated, f"{a} overlaps {b}: {ra} vs {rb}"


def test_widget_sizes_locked_to_layout_spec(aura_shell: AuraShell) -> None:
    spec = build_layout()
    for name, rect in iter_layout_regions(spec):
        proxy = aura_shell._slot_proxies.get(name)
        assert proxy is not None, f"missing slot {name}"
        widget = proxy.widget()
        assert widget is not None
        assert widget.width() == int(rect.w), f"{name} width {widget.width()} != {int(rect.w)}"
        assert widget.height() == int(rect.h), f"{name} height {widget.height()} != {int(rect.h)}"


def test_sidebar_does_not_paint_into_hero_gap(aura_shell: AuraShell, qapp, tmp_path) -> None:
    """Render scene and ensure the sidebar/hero gutter is not filled with nav text color."""
    spec = build_layout()
    image = QImage(DESIGN_W, DESIGN_H, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.black)
    painter = QPainter(image)
    aura_shell.scene.render(painter, QRectF(0, 0, DESIGN_W, DESIGN_H), QRectF(0, 0, DESIGN_W, DESIGN_H))
    painter.end()
    qapp.processEvents()

    gutter_x = int(spec.sidebar.right + 2)
    sample_y = int(spec.hero.y + 180)
    pixel = image.pixelColor(gutter_x, sample_y)
    assert pixel.lightness() < 80, f"gutter pixel too bright at ({gutter_x},{sample_y}): {pixel.name()}"

    fixture = tmp_path / "aura_render.png"
    image.save(str(fixture))
    assert fixture.stat().st_size > 10_000
