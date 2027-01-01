import os
import struct
from importlib.resources import files
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtGui import QIcon, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gitkeeper.ui.icon import window_icon  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SIZES = [16, 24, 32, 48, 64, 128, 256]


def application():
    return QApplication.instance() or QApplication([])


def shipped_icon():
    return QIcon(str(ROOT / "packaging" / "gitkeeper.ico"))


def test_the_artwork_is_part_of_the_package():
    asset = files("gitkeeper.ui") / "assets" / "kitsune.png"

    assert asset.read_bytes() == (ROOT / "docs" / "kitsune-icon.png").read_bytes()


def test_window_icon_ships_the_sizes_the_taskbar_asks_for():
    application()

    assert sorted(size.width() for size in window_icon().availableSizes()) == SIZES


def test_shipped_windows_icon_has_the_taskbar_sizes():
    data = (ROOT / "packaging" / "gitkeeper.ico").read_bytes()
    count = struct.unpack_from("<HHH", data)[2]
    entries = [struct.unpack_from("<BB", data, 6 + 16 * index) for index in range(count)]

    # One byte per side, so the header writes 256 as 0.
    assert [(width or 256, height or 256) for width, height in entries] == [(s, s) for s in SIZES]


@pytest.mark.parametrize("icon", [window_icon, shipped_icon])
@pytest.mark.parametrize("size", SIZES)
def test_each_size_shows_the_kitsune_artwork(icon, size):
    application()
    artwork = QImage(str(ROOT / "docs" / "kitsune-icon.png"))
    image = icon().pixmap(size, size).toImage()

    assert image.width() == size
    # The ground, the flank and the chest, each in the middle of a plain area.
    for x, y in ((0.12, 0.2), (0.58, 0.58), (0.34, 0.53)):
        shown = image.pixelColor(int(x * size), int(y * size)).getRgb()
        drawn = artwork.pixelColor(int(x * 512), int(y * 512)).getRgb()
        assert max(abs(a - b) for a, b in zip(shown, drawn, strict=True)) <= 20, (x, y)


@pytest.mark.parametrize("icon", [window_icon, shipped_icon])
@pytest.mark.parametrize("size", SIZES)
def test_the_corners_outside_the_tile_are_see_through(icon, size):
    application()
    image = icon().pixmap(size, size).toImage()
    last = size - 1

    # At 16 pixels the rounded edge itself reaches a little into the corner pixel.
    for x, y in ((0, 0), (last, 0), (0, last), (last, last)):
        assert image.pixelColor(x, y).alpha() <= 16, (x, y)
