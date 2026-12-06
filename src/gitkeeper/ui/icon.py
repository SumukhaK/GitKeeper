"""The GitKeeper window icon: the fox mark painted with QPainter.

The mark is defined once in ``qml/FoxMark.qml`` in a 100x100 box; the numbers
below are the same geometry, because an icon has to exist before any QML window
does.
"""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap

INK = "#FF6B2C"
SIZES = (16, 24, 32, 48, 64, 128, 256)

MASK = ((14, 34), (18, 5), (42, 25), (50, 31), (58, 25), (82, 5), (86, 34), (50, 94))
EYES = ((34, 46), (66, 46))
EYE_RADIUS = 4.5


def mark_path(size: int) -> QPainterPath:
    scale = size / 100
    path = QPainterPath()
    path.moveTo(QPointF(MASK[0][0] * scale, MASK[0][1] * scale))
    for x, y in MASK[1:]:
        path.lineTo(QPointF(x * scale, y * scale))
    path.closeSubpath()
    for x, y in EYES:
        path.addEllipse(
            QPointF(x * scale, y * scale), EYE_RADIUS * scale, EYE_RADIUS * scale
        )
    path.setFillRule(Qt.FillRule.OddEvenFill)
    return path


def pixmap(size: int) -> QPixmap:
    image = QPixmap(size, size)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(INK))
    painter.drawPath(mark_path(size))
    painter.end()
    return image


def window_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(pixmap(size))
    return icon
