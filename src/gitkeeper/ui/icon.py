"""The GitKeeper app icon: the kitsune artwork that ships beside the UI.

The taskbar, the window and the tray all ask for this one icon, and the artwork
is a file so the exe carries the same painting.
"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

ASSET = Path(__file__).parent / "assets" / "kitsune.png"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def window_icon() -> QIcon:
    artwork = QPixmap(str(ASSET))
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(
            artwork.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return icon
