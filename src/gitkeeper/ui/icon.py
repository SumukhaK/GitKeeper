"""The GitKeeper window icon: the kitsune artwork in each size Windows asks for."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

ARTWORK = Path(__file__).parent / "assets" / "kitsune.png"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def pixmap(size: int) -> QPixmap:
    return QPixmap(str(ARTWORK)).scaledToWidth(size, Qt.TransformationMode.SmoothTransformation)


def window_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(pixmap(size))
    return icon
