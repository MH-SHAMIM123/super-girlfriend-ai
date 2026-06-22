"""Paint stability: no QBackingStore warnings on hover / mouse move."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PyQt6")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt, qInstallMessageHandler
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from girlfriend.ui.shell.aura.components import _NavItemButton
from girlfriend.ui.shell.aura.layout_spec import DESIGN_H, DESIGN_W
from girlfriend.ui.shell.aura.premium_widgets import _QuickActionTile
from girlfriend.ui.shell.aura_shell import AuraShell
from girlfriend.utils.config_manager import ConfigManager


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(scope="module")
def aura_shell(qapp):
    cfg = ConfigManager()
    cfg.set("voice_enabled", False)
    shell = AuraShell(config=cfg)
    shell.resize(DESIGN_W, DESIGN_H)
    shell._sync_layout_and_view()
    qapp.processEvents()
    yield shell
    shell._bootstrap.stop_voice()
    shell.close()


@pytest.fixture
def qt_messages():
    captured: list[str] = []

    def _handler(_mode, _context, message: str) -> None:
        captured.append(message)

    old = qInstallMessageHandler(_handler)
    yield captured
    qInstallMessageHandler(old)


def _backing_store_errors(messages: list[str]) -> list[str]:
    return [m for m in messages if "QBackingStore::endPaint" in m or "active painter" in m]


def test_nav_hover_repaint_no_qpainter_errors(aura_shell: AuraShell, qapp, qt_messages) -> None:
    sidebar = aura_shell._slot_proxies["sidebar"].widget()
    assert sidebar is not None
    buttons = sidebar.findChildren(_NavItemButton)
    assert buttons, "expected sidebar nav buttons"
    btn = buttons[0]

    for _ in range(8):
        btn.set_active(not btn._active)
        btn.update()
        qapp.processEvents()

    global_pos = btn.mapToGlobal(QPoint(btn.width() // 2, btn.height() // 2))
    local = aura_shell.view.mapFromGlobal(global_pos)

    for dx in range(0, 120, 20):
        for dy in range(0, 80, 20):
            pos = QPointF(float(local.x() + dx), float(local.y() + dy))
            ev = QMouseEvent(
                QMouseEvent.Type.MouseMove,
                pos,
                pos,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            QApplication.sendEvent(aura_shell.view.viewport(), ev)
            qapp.processEvents()

    errors = _backing_store_errors(qt_messages)
    assert not errors, "QPainter/backing-store errors on mouse move:\n" + "\n".join(errors[:5])


def test_quick_action_hover_no_qpainter_errors(aura_shell: AuraShell, qapp, qt_messages) -> None:
    hero = aura_shell._hero
    assert hero is not None
    tiles = hero.findChildren(_QuickActionTile)
    assert tiles, "expected quick action tiles"

    for tile in tiles:
        QApplication.sendEvent(tile, QEvent(QEvent.Type.Enter))
        tile.update()
        QApplication.sendEvent(tile, QEvent(QEvent.Type.Leave))
        tile.update()
        qapp.processEvents()

    errors = _backing_store_errors(qt_messages)
    assert not errors, "QPainter/backing-store errors on quick-action hover:\n" + "\n".join(errors[:5])
