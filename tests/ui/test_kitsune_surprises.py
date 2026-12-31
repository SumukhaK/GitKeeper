"""Kitsune peeks over the footer instead of walking in, and becomes a teapot for three seconds."""

import pytest
from PySide6.QtCore import QObject, QPointF
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtWidgets import QApplication

from tests.ui.test_home_viewmodel import FakeStore
from tests.ui.test_kitsune_layer import (  # noqa: F401
    advance,
    assert_kitsune_is_clear,
    set_owner,
    show,
    show_bottom_row,
)
from tests.ui.test_kitsune_magic import drawn
from tests.ui.test_qml_accessibility import find_control, load_main_window

HOUR = 3600000


def run(layer, script):
    expression = QQmlExpression(qmlContext(layer), layer, script)
    value, _ = expression.evaluate()
    assert not expression.hasError(), expression.error().toString()
    QApplication.processEvents()
    return value


def randoms(layer, *values):
    run(
        layer,
        f"var values = {list(values)}, i = 0; randomSource = () => values[i++ % values.length]",
    )


def now(layer, *names):
    return tuple(layer.property(name) for name in names)


@pytest.fixture
def home():
    """The real Home page, with the footer that Qt's software drawing keeps from her."""
    _, engine, window, *_ = load_main_window(home_store=FakeStore())
    window.findChild(QObject, "foxPetButton").click()
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    window.resize(900, 620)
    QApplication.processEvents()
    assert layer.property("footerItem") is None
    layer.setProperty("footerItem", find_control(window, "homePage").property("footerItem"))
    yield window, layer
    engine.deleteLater()


def footer_line(window, layer):
    status = find_control(window, "panelAutopilotStatus")
    line = layer.property("footerItem")
    assert 0 < status.mapToItem(line, QPointF(0, 0)).y() < 20
    return line.mapToItem(layer, QPointF(0, 0)).y()


def peek(layer, first=0.3, second=0.7):
    randoms(layer, 0.1, 0.1999, first, second)
    run(layer, "activity = ''; chooseActivity()")
    assert now(layer, "activity", "foxPose", "card") == ("peek", "sit", None)


@pytest.mark.parametrize(("chance", "peeks"), [(0.1999, True), (0.2, False)])
def test_she_peeks_one_time_in_five_instead_of_walking_in(home, chance, peeks):
    _, layer = home
    randoms(layer, 0.1, chance, 0.3, 0.7)
    run(layer, "activity = ''; chooseActivity()")
    assert layer.property("activity") == ("peek" if peeks else "stroll")
    if peeks:
        advance(layer, 2800)
        assert layer.property("activity") == "peek"
        advance(layer, 50)
        assert layer.property("activity") == "stroll"


def test_she_rises_from_behind_the_footer_also_when_the_window_grows(home):
    window, layer = home
    peek(layer)
    small = footer_line(window, layer)
    assert now(layer, "footerTop", "foxY", "foxFacing", "clip") == (small, small, -1, True)
    advance(layer, 1000)
    assert layer.property("foxY") == pytest.approx(small - 36 * 0.8)
    assert layer.height() == small  # nothing of her is drawn below the line
    window.resize(1200, 760)
    for _ in range(3):
        QApplication.processEvents()
    line = footer_line(window, layer)
    assert line > small + 100
    assert now(layer, "activity", "footerTop") == ("peek", line)
    assert layer.property("foxY") == pytest.approx(line - 36 * 0.8)
    assert layer.height() == line
    advance(layer, 1850)
    assert layer.height() < line and not layer.property("clip")


def test_she_moves_only_while_hidden_to_another_free_place(home):
    window, layer = home
    places = set()
    for step in range(12):
        peek(layer, step / 12, (step * 5 % 12) / 12)
        first = layer.property("foxX")
        for _ in range(57):
            before = now(layer, "foxX", "foxY")
            if before[1] < layer.property("footerTop"):
                assert_kitsune_is_clear(window, layer)
            advance(layer, 50)
            if layer.property("foxX") != before[0]:
                break
        assert before[1] == layer.property("footerTop") and layer.property("activity") == "peek"
        assert abs(layer.property("foxX") - first) >= 80 and layer.property("foxFacing") == 1
        advance(layer, 600)
        assert_kitsune_is_clear(window, layer)
        places |= {round(first), round(layer.property("foxX"))}
    assert len(places) > 12


def stretch(layer, since=HOUR):
    """The end of a nap: she sits on the floor, and `since` milliseconds have passed."""
    run(
        layer, f"randomSource = () => 0.1; startNap(); startStretch(); lastTeapotAt = now - {since}"
    )
    advance(layer, 1400)


def test_a_leaf_turns_her_into_a_teapot_for_three_seconds(show):  # noqa: F811
    view, layer = show(0.1)
    stretch(layer)
    place = now(layer, "foxX", "foxY")
    leaf, puff, fox = (
        layer.findChild(QObject, name) for name in ("kitsuneLeaf", "kitsunePuff", "homeKitsune")
    )
    poses = []
    for _ in range(88):
        poses.append(layer.property("foxPose"))
        assert now(layer, "activity", "foxX", "foxY") == ("teapot", *place)
        assert_kitsune_is_clear(view, layer)
        if len(poses) > 1 and poses[-1] != poses[-2]:
            assert puff.property("burst") > 0.9 and puff.property("cloud") == 1
        if poses[-1] == "teapot":
            assert leaf.isVisible()
            tail = [part for part in drawn(fox, "kitsuneTail") if part.isVisible()]
            assert len(tail) == 1 and all(part.property("scale") == 1 for part in tail)
        advance(layer, 50)
    assert poses.count("teapot") * 50 == 3000
    assert (poses[0], poses[-1]) == ("sit", "sit")
    assert layer.property("activity") != "teapot"
    assert not leaf.isVisible()


def test_she_is_a_teapot_at_most_once_an_hour(show):  # noqa: F811
    _, layer = show(0.1)
    stretch(layer, HOUR - 1401)
    assert layer.property("activity") != "teapot"
    stretch(layer, HOUR - 1400)
    assert layer.property("activity") == "teapot"
    started = layer.property("now")
    advance(layer, 650)
    assert layer.property("lastTeapotAt") < started  # the hour begins with the smoke
    advance(layer, 50)
    assert layer.property("lastTeapotAt") == started + 700


def test_the_leaf_never_falls_through_a_text(show):  # noqa: F811
    view, layer = show(0.1)
    show_bottom_row(view, 0, 700, y=80)
    stretch(layer)
    assert layer.property("activity") != "teapot"


def test_both_happen_by_themselves_in_her_ordinary_life(home):
    window, layer = home
    run(layer, "var seed = 7; randomSource = () => (seed = seed * 16807 % 2147483647) / 2147483647")
    peeks, teapots, last = 0, [], ""
    for _ in range(36000):
        layer.setProperty("now", layer.property("now") + 200)
        activity = layer.property("activity")
        if activity != last:
            peeks += activity == "peek"
            teapots += [layer.property("now")] if activity == "teapot" else []
        last = activity
    assert peeks > 5 and len(teapots) == 2 and teapots[1] - teapots[0] >= HOUR


@pytest.mark.parametrize("elapsed", [0, 600, 1450, 1800, 2700])
def test_a_needed_owner_ends_her_peek_at_once(home, elapsed):
    _, layer = home
    peek(layer)
    advance(layer, elapsed)
    set_owner(layer, True)
    assert now(layer, "activity", "clip") == ("guard", False)
    assert layer.property("card").objectName() == "reviewerCard"


@pytest.mark.parametrize("elapsed", [0, 750, 2000, 3800, 4300])
def test_a_needed_owner_ends_the_teapot_at_once(show, elapsed):  # noqa: F811
    _, layer = show(0.1)
    stretch(layer)
    advance(layer, elapsed)
    set_owner(layer, True)
    assert layer.property("foxPose") in ("run", "perch")
    assert not layer.findChild(QObject, "kitsuneLeaf").isVisible()
    advance(layer, 5000)
    assert layer.property("activity") == "guard"


@pytest.mark.parametrize("surprise", ["peek", "teapot"])
def test_without_motion_a_surprise_ends_and_none_begins(home, surprise):
    _, layer = home
    peek(layer) if surprise == "peek" else stretch(layer)
    assert layer.property("activity") == surprise
    layer.setProperty("motionEnabled", False)
    QApplication.processEvents()
    assert now(layer, "activity", "foxPose", "clip") == ("rest", "sit", False)
    advance(layer, 5000)
    assert layer.property("activity") == "rest"
