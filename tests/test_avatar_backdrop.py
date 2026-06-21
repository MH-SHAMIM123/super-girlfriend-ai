"""Avatar backdrop removal must not punch holes in the subject."""

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtGui import QColor, QImage, QPixmap, qAlpha
from PyQt6.QtWidgets import QApplication

from girlfriend.ui.girlfriend_animation import _strip_sprite_backdrop


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _make_test_sprite() -> QPixmap:
    img = QImage(100, 120, QImage.Format.Format_RGB32)
    peach = QColor(255, 218, 195)
    yellow = QColor(255, 220, 60)
    skin = QColor(245, 195, 170)
    for y in range(img.height()):
        for x in range(img.width()):
            if x < 8 or x >= 92 or y < 8 or y >= 112:
                img.setPixelColor(x, y, peach)
            elif 35 <= x <= 65 and 30 <= y <= 90:
                img.setPixelColor(x, y, yellow)
            elif 40 <= x <= 60 and 10 <= y <= 35:
                img.setPixelColor(x, y, skin)
            else:
                img.setPixelColor(x, y, peach)
    return QPixmap.fromImage(img)


def test_flood_fill_keeps_character_interior_opaque(qapp) -> None:
    src = _make_test_sprite()
    out = _strip_sprite_backdrop(src)
    img = out.toImage()
    assert qAlpha(img.pixel(50, 55)) > 200, "shirt center must stay visible"
    assert qAlpha(img.pixel(50, 22)) > 200, "face center must stay visible"
    assert qAlpha(img.pixel(5, 0)) < 32, "border backdrop should be removed"
