"""The art behind the title bar and the header. Without a graphics chip it stays empty here."""

import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtTest import QTest
from test_qml_accessibility import find_control, load_main_window
from test_title_strip import set_strip

LOOPS = {"Katana": 32, "Water": 24, "Breath": 28, "Kintsugi": 36, "Eclipse": 40}


@pytest.fixture
def window(application):
    _, engine, window, settings, _ = load_main_window()
    window.settings = settings
    settings.set_motion_preference("system")
    window.findChild(QObject, "foxPetButton").click()
    set_strip(window, 25)
    yield window
    engine.deleteLater()


def band_of(window):
    return window.findChild(QObject, "titleBand")


def art_of(window, style=None):
    """The picture that is loaded for a style, or for the one that is there."""
    style = style or band_of(window).property("shown")
    slots = (window.findChild(QObject, name) for name in ("titleArt0", "titleArt1"))
    return next((slot.property("item") for slot in slots if slot.property("style") == style), None)


def moves(window):
    """Whether the clock moves. The timer beats every 42 ms."""
    before = band_of(window).property("clock")
    QTest.qWait(150)
    return band_of(window).property("clock") > before


@pytest.mark.parametrize("strip", [25, 31])
def test_the_band_covers_the_strip_and_the_header(window, application, strip):
    set_strip(window, strip)
    window.resize(1000, 700)
    application.processEvents()
    band = band_of(window)
    assert band.mapToScene(QPointF(0, 0)) == QPointF(0, 0)
    assert (band.width(), band.height()) == (1000, strip + 48)
    assert (art_of(window).width(), art_of(window).height()) == (1000, strip + 48)
    assert art_of(window).property("page") == window.property("color")


def test_without_a_strip_there_is_no_art(window):
    set_strip(window, 0)
    assert band_of(window).property("style") == ""
    assert art_of(window) is None
    assert not moves(window)


def test_an_empty_style_shows_nothing(window):
    band_of(window).setProperty("style", "")
    assert art_of(window) is None


@pytest.mark.parametrize("style", LOOPS)
def test_every_style_loads_repeats_and_has_a_still_picture(window, style):
    band = band_of(window)
    set_strip(window, 0)  # Without a picture before it, the style is there at once.
    window.settings.setTitleBar(style)
    set_strip(window, 25)
    art = art_of(window)
    assert art is not None and art.property("loopSeconds") == LOOPS[style]
    band.setProperty("clock", LOOPS[style] + 3)
    assert art.property("clock") == pytest.approx(3, abs=0.5)
    window.settings.set_motion_preference("reduced")
    assert art.property("clock") == art.property("stillAt") > 0


def test_with_motion_off_the_still_picture_shows(window):
    assert moves(window)
    window.settings.set_motion_preference("reduced")
    art = art_of(window)
    assert not moves(window)
    assert art.property("clock") == art.property("stillAt")


def test_the_clock_stops_while_nobody_looks_and_goes_on_from_there(window):
    assert moves(window)
    for away, back in (
        (
            lambda: window.setProperty("panelVisible", False),
            lambda: window.setProperty("panelVisible", True),
        ),
        (window.showMinimized, window.showNormal),
        (window.hide, window.show),
    ):
        away()
        QTest.qWait(20)
        stopped = band_of(window).property("clock")
        assert not moves(window)
        back()
        QTest.qWait(20)
        assert moves(window)
        assert 0 < band_of(window).property("clock") - stopped < 2


def test_the_header_works_as_before(window):
    def click(name):
        item = find_control(window, name)
        middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, middle)

    click("settingsTabButton")
    assert find_control(window, "settingsTabButton").property("current")
    click("handscrollCloseButton")
    assert not window.property("panelVisible")
