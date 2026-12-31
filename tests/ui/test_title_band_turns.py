"""With "take turns" the pictures follow each other as one story. These tests move the clock."""

import pytest
from PySide6.QtCore import QObject
from test_qml_accessibility import load_main_window
from test_title_band import art_of, band_of
from test_title_strip import set_strip

ROUND = ["Breath", "Katana", "Water", "Kintsugi", "Eclipse"]
STORY = [(1, 8), (2, 8), (3, 4), (0, 2), (0, 2)]  # How each one becomes the next: kind and seconds.


@pytest.fixture
def window(application):
    _, engine, window, settings, _ = load_main_window()
    window.settings = settings
    window.setProperty("panelVisible", True)
    set_strip(window, 25)
    band_of(window).setProperty("active", False)  # Its own timer stands still.
    yield window
    engine.deleteLater()


def forward(window, seconds):
    band = band_of(window)
    band.setProperty("clock", band.property("clock") + seconds)


def drawn_change(window):
    return window.findChild(QObject, "titleChange").property("item")


def state(window):
    """The picture that is there and the one that comes. Only these two may be loaded."""
    band = band_of(window)
    shown, coming = band.property("shown"), band.property("next")
    slots = [window.findChild(QObject, name) for name in ("titleArt0", "titleArt1")]
    loaded = {slot.property("style") for slot in slots if slot.property("item")}
    assert loaded == {shown, coming} - {""}
    assert (drawn_change(window) is not None) == bool(coming)
    return shown, coming


def test_the_round_goes_as_the_story_tells(window):
    for turn in range(6):
        now, then = ROUND[turn % 5], ROUND[(turn + 1) % 5]
        kind, seconds = STORY[turn % 5]
        forward(window, 239)
        assert state(window) == (now, "")
        forward(window, 1.1)
        assert state(window) == (now, then)
        change = drawn_change(window)
        assert (change.property("kind"), change.property("seconds")) == (kind, seconds)
        forward(window, seconds / 2)
        assert change.property("progress") == pytest.approx(0.5, abs=0.02)
        forward(window, seconds / 2)
        assert state(window) == (then, "")


def test_both_clocks_go_on_and_nothing_jumps_when_a_change_ends(window):
    forward(window, 240)
    fire, blade = art_of(window, "Breath"), art_of(window, "Katana")
    before = fire.property("clock"), blade.property("clock")
    copies = [drawn_change(window).property(name) for name in ("before", "after")]
    assert [copy.property("sourceItem").property("style") for copy in copies] == ROUND[:2]
    forward(window, 7.9)
    assert fire.property("clock") == pytest.approx((before[0] + 7.9) % 28)
    assert blade.property("clock") == pytest.approx((before[1] + 7.9) % 32)
    forward(window, 0.1)
    # The same picture stays, and its glow runs along the blade right after.
    assert art_of(window) == blade
    assert blade.property("clock") == pytest.approx(7.5)
    # A copy hides its picture. One that isn't let go would leave the title bar empty.
    assert [copy.property("sourceItem") for copy in copies] == [None, None]


@pytest.mark.parametrize("chosen", ROUND)
@pytest.mark.parametrize("into", [(), (240, 0.1), (240, 5)])
def test_a_choice_ends_with_the_chosen_picture_through_a_plain_melt(window, chosen, into):
    """Between two changes, and early and late in the forge."""
    for seconds in into:
        forward(window, seconds)
    window.settings.setTitleBar(chosen)
    if into or chosen != "Breath":
        change = drawn_change(window)
        assert (change.property("kind"), change.property("seconds")) == (0, 2)
        assert band_of(window).property("next") == chosen
    for seconds in (2, 1000, 1000):  # And it never changes by itself.
        forward(window, seconds)
        assert state(window) == (chosen, "")


def test_taking_turns_goes_on_from_the_picture_that_is_there(window):
    window.settings.setTitleBar("Water")
    forward(window, 2)
    window.settings.setTitleBar("turns")
    forward(window, 239)
    assert state(window) == ("Water", "")
    forward(window, 1)
    assert state(window) == ("Water", "Kintsugi")


@pytest.mark.parametrize("switch", ["set_motion_preference", "setTitleBarMotion"])
@pytest.mark.parametrize("into", [(), (100,), (240, 3)])
def test_without_motion_the_still_picture_of_the_first_style_is_there(window, switch, into):
    for seconds in into:
        forward(window, seconds)
    getattr(window.settings, switch)("reduced" if switch == "set_motion_preference" else False)
    assert state(window) == ("Breath", "")
    assert art_of(window).property("clock") == art_of(window).property("stillAt")
    forward(window, 500)
    assert state(window) == ("Breath", "")


def test_with_one_style_or_without_a_strip_nothing_is_left_behind(window):
    forward(window, 240)
    set_strip(window, 0)
    assert state(window) == ("", "")
    set_strip(window, 25)
    band_of(window).setProperty("styles", ["Breath"])
    forward(window, 500)
    assert state(window) == ("Breath", "")
