"""GkButton.qml on its own: three clear styles, and every tone the pages use."""

from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QPoint, Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlProperty
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

QML = QUrl.fromLocalFile(str(Path(gitkeeper.ui.__file__).parent / "qml") + "/")
CLEAR = "clear"
STYLES = {  # fill, text, outline: names in Theme.qml
    "primary": ("ink", "canvas", CLEAR),
    "secondary": (CLEAR, "ink", "controlLine"),
    "ghost": (CLEAR, "ink2", CLEAR),
    "merge": ("pass", "passInk", CLEAR),
    "danger": (CLEAR, "problem", CLEAR),
    "tab": (CLEAR, "ink2", CLEAR),
}


@pytest.fixture
def show():
    application = QApplication.instance() or QApplication([])
    views, kept = [], [application]

    def load(**properties):
        view = QQuickView()
        views.append(view)
        view.setInitialProperties({"text": "Start", **properties})
        view.setSource(QML.resolved(QUrl("GkButton.qml")))
        view.show()
        view.requestActivate()
        assert QTest.qWaitForWindowActive(view)
        source = QQmlComponent(view.engine(), QML.resolved(QUrl("Theme.qml")))
        theme = source.create()
        kept.append((source, theme))
        return view, view.rootObject(), theme

    yield load
    for view in views:
        view.deleteLater()


def colour(theme, name):
    return QColor(0, 0, 0, 0) if name == CLEAR else theme.property(name)


@pytest.mark.parametrize("tone", STYLES)
def test_each_tone_has_the_colours_of_the_theme(show, tone):
    _, button, theme = show(tone=tone)
    found = [button.property(name) for name in ("fill", "foreground", "stroke")]
    assert found == [colour(theme, name) for name in STYLES[tone]]


@pytest.mark.parametrize(("compact", "height"), [(True, 32), (False, 36)])
def test_the_size_and_the_text(show, compact, height):
    _, button, theme = show(compact=compact)
    assert button.property("implicitHeight") == height
    assert button.property("background").property("radius") == theme.property("radiusControl")
    font = button.property("font")
    assert (font.pixelSize(), font.weight()) == (13, 500)


def test_a_primary_button_gets_lighter_under_the_pointer(show):
    view, button, theme = show(tone="primary", hoverEnabled=True)
    for x in (10, 12):
        QTest.mouseMove(view, QPoint(x, 10))
    QTest.qWait(20)
    assert button.property("hovered")
    face = button.property("background").property("color")
    assert face.lightnessF() > theme.property("ink").lightnessF()


@pytest.mark.parametrize("tone", STYLES)
def test_the_focus_ring_shows_for_the_keyboard_only(show, tone):
    _, clicked, _ = show(tone=tone)
    clicked.forceActiveFocus(Qt.MouseFocusReason)
    assert not clicked.findChild(QObject, "focusRing").isVisible()

    _, button, theme = show(tone=tone)
    ring = button.findChild(QObject, "focusRing")
    button.forceActiveFocus(Qt.TabFocusReason)
    assert ring.isVisible()
    border = [QQmlProperty.read(ring, f"border.{name}") for name in ("width", "color")]
    assert border == [2, theme.property("ink")]
    # 2 px of ring and 2 px of space on each side
    assert (ring.width(), ring.height()) == (button.width() + 8, button.height() + 8)
