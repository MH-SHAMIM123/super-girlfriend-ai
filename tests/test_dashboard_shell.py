"""Dashboard shell smoke test (requires PyQt6)."""

from __future__ import annotations

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication

from girlfriend.domain.modes import breakpoint_for_width
from girlfriend.ui.shell.responsive_grid import ResponsiveGridLayout


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_responsive_grid_breakpoint(qapp) -> None:
    grid = ResponsiveGridLayout()
    grid.resize(1500, 900)
    assert grid.breakpoint == breakpoint_for_width(1500)
