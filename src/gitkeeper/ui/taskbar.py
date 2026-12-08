"""Windows draws a taskbar button from the window class icons.

Qt sets only the per-window icon (WM_SETICON), so Explorer keeps painting the
interpreter's glyph when GitKeeper runs from a checkout. Copy the app icon onto
the window class as well.
"""

import ctypes
import sys

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QIcon

GCLP_HICON = -14
GCLP_HICONSM = -34
ICON_VERSION = 0x00030000
SLOTS = ((32, GCLP_HICON), (16, GCLP_HICONSM))

_held: list[int] = []


def png(icon: QIcon, size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    icon.pixmap(size, size).save(buffer, "PNG")
    return bytes(buffer.data())


def apply(window, icon: QIcon) -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.CreateIconFromResourceEx.restype = ctypes.c_void_p
    handle = int(window.winId())
    for size, slot in SLOTS:
        data = png(icon, size)
        created = user32.CreateIconFromResourceEx(
            data, len(data), True, ICON_VERSION, size, size, 0
        )
        if created:
            _held.append(created)
            user32.SetClassLongPtrW(ctypes.c_void_p(handle), slot, ctypes.c_void_p(created))
