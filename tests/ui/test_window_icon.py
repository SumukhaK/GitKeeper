import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gitkeeper.ui.icon import window_icon  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ASSET = ROOT / "src" / "gitkeeper" / "ui" / "assets" / "kitsune.png"


def application():
    return QApplication.instance() or QApplication([])


def test_window_icon_ships_the_sizes_the_taskbar_asks_for():
    application()

    icon = window_icon()

    assert not icon.isNull()
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    for size in (16, 32, 48, 256):
        assert (size, size) in sizes, size


def test_window_icon_is_the_shipped_kitsune_artwork():
    application()

    assert ASSET.is_file(), "the kitsune artwork is not shipped with the UI package"
    image = window_icon().pixmap(256, 256).toImage()

    assert image.pixelColor(128, 105) == QColor("#E8894A"), "the head is not orange"
    assert image.pixelColor(128, 175) == QColor("#F6E3C5"), "the muzzle is not cream"
    assert image.pixelColor(107, 127) == QColor("#3A2A22"), "the eye is not dark"
    assert image.pixelColor(20, 128) == QColor("#111113"), "the plate is not the dark ground"


def test_shipped_windows_icon_has_the_taskbar_sizes():
    path = ROOT / "packaging" / "gitkeeper.ico"
    icon = QIcon(str(path))

    assert not icon.isNull()
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    for size in (16, 24, 32, 48, 64, 128, 256):
        assert (size, size) in sizes, size


def test_shipped_windows_icon_is_the_kitsune():
    application()

    image = QIcon(str(ROOT / "packaging" / "gitkeeper.ico")).pixmap(256, 256).toImage()

    assert image.pixelColor(128, 105) == QColor("#E8894A"), "the exe icon is not the kitsune"
    assert image.pixelColor(128, 175) == QColor("#F6E3C5"), "the exe icon muzzle is not cream"
