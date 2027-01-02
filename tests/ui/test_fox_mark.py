"""FoxMark.qml: Kitsune's face from the front, with her gold mark, plain or detailed."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication

import gitkeeper.ui
from tests.ui.test_qml_accessibility import find_control, load_main_window

MARK = Path(gitkeeper.ui.__file__).parent / "qml" / "FoxMark.qml"


@pytest.fixture
def draw():
    application = QApplication.instance() or QApplication([])
    views = []

    def load(size, detailed):
        view = QQuickView()
        views.append(view)
        view.setInitialProperties({"width": size, "height": size, "detailed": detailed})
        view.setColor(QColor("#0E0E0D"))
        view.setSource(QUrl.fromLocalFile(str(MARK)))
        assert not view.errors()
        view.show()
        application.processEvents()
        return view.grabWindow()

    yield load
    for view in views:
        view.close()


@pytest.mark.parametrize("size, detailed, mark_at", [(24, False, 0.39), (160, True, 0.43)])
def test_her_mark_is_gold_on_orange_fur(draw, size, detailed, mark_at):
    face = draw(size, detailed)
    mark = face.pixelColor(size // 2, round(size * mark_at))
    fur = face.pixelColor(round(size * 0.66), round(size * mark_at))
    assert 38 <= mark.hue() <= 52
    assert 15 <= fur.hue() <= 30


def test_a_piece_that_fades_in_from_nothing_is_still_drawn():
    """A graphics card leaves out a shape whose own colour is clear; offscreen drawing doesn't."""
    _application = QApplication.instance() or QApplication([])
    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(MARK.with_name("FoxPatch.qml"))))
    piece = component.createWithInitialProperties({"from": QColor("#00F8AE63")})
    assert component.errors() == []
    assert piece.property("fillColor") == QColor("#F8AE63")


def test_no_line_runs_down_her_face_where_the_halves_meet(draw):
    face = draw(160, True)
    for y in (48, 88, 104, 120):
        middle, beside = face.pixelColor(80, y), face.pixelColor(74, y)
        assert abs(middle.lightness() - beside.lightness()) < 25


def test_the_launch_screen_has_the_detailed_face_and_the_title_bar_the_plain_one():
    application, engine, window, *_ = load_main_window()
    launch = window.findChild(QObject, "launchFox")
    assert launch.property("detailed") is True
    window.findChild(QObject, "foxPetButton").click()
    title = find_control(window, "foxLogoMark")
    assert (title.property("detailed"), title.width()) == (False, 24)
