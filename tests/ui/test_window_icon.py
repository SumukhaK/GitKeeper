import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gitkeeper.ui.icon import INK, pixmap, window_icon  # noqa: E402


def application():
    return QApplication.instance() or QApplication([])


def test_window_icon_ships_the_sizes_the_taskbar_asks_for():
    application()

    icon = window_icon()

    assert not icon.isNull()
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    for size in (16, 32, 48, 256):
        assert (size, size) in sizes, size


def test_shipped_windows_icon_has_the_taskbar_sizes():
    path = Path(__file__).resolve().parents[2] / "packaging" / "gitkeeper.ico"
    icon = QIcon(str(path))

    assert not icon.isNull()
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    for size in (16, 24, 32, 48, 64, 128, 256):
        assert (size, size) in sizes, size


def test_window_icon_is_the_fox_mark_with_the_eyes_cut_out():
    application()

    image = pixmap(64).toImage()

    assert image.pixelColor(32, 45) == QColor(INK), "the silhouette is not accent"
    assert image.pixelColor(0, 0).alpha() == 0, "the ground is not transparent"
    assert image.pixelColor(22, 29).alpha() == 0, "the left eye is not a hole"
    assert image.pixelColor(42, 29).alpha() == 0, "the right eye is not a hole"
