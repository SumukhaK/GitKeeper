"""Kitsune's fox-fire at night, and the tails she opens when a pull request is merged."""

from datetime import datetime

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPointF, QRectF
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.ui.test_home_viewmodel import FakeStore as HomeFakeStore
from tests.ui.test_kitsune import show as show_fox  # noqa: F401
from tests.ui.test_kitsune_layer import (  # noqa: F401
    advance,
    assert_kitsune_is_clear,
    prepare_climb,
    set_owner,
    show,
)
from tests.ui.test_qml_accessibility import find_control, load_main_window


def drawn(item, name):
    """Every drawn part whose name starts so, those of a Repeater included."""
    found = [item] if item.objectName().startswith(name) else []
    return found + [part for child in item.childItems() for part in drawn(child, name)]


def fan(root):
    """The tails she has open: complete chains of six parts, each at full size."""
    tails = drawn(root, "kitsuneFanTail")
    for tail in tails:
        parts = drawn(tail, "kitsuneTail")
        assert len(parts) == 6 and all(part.property("scale") == 1 for part in parts)
    return tails


def set_clock(view, hour, minute=0):
    view.setProperty("wallTime", datetime(2026, 12, 31, hour, minute).timestamp() * 1000)


def go(layer, method, *arguments):
    values = [Q_ARG("QVariant", value) for value in arguments]
    assert QMetaObject.invokeMethod(layer, method, *values)


def stroll(layer):
    go(layer, "startStroll", layer.property("builderCard"))
    advance(layer, 400)
    return layer.property("foxFire")


@pytest.mark.parametrize(
    ("hour", "minute", "night"),
    [(19, 59, False), (20, 0, True), (23, 0, True), (5, 59, True), (6, 0, False)],
)
def test_fox_fire_floats_around_her_only_at_night(show, hour, minute, night):  # noqa: F811
    view, layer = show(0.1)
    set_clock(view, hour, minute)
    assert stroll(layer) is night
    magic = layer.findChild(QObject, "kitsuneMagic")
    flames = drawn(magic, "kitsuneFlame")
    assert len(flames) == (3 if night else 0)
    assert layer.property("foxPose") == "walk"
    assert_kitsune_is_clear(view, layer)


@pytest.mark.parametrize("card", ["builderCard", "reviewerCard"])
def test_the_flames_stay_in_her_clear_space_in_both_directions(show, card):  # noqa: F811
    view, layer = show(0.1)
    set_clock(view, 22)
    go(layer, "startStroll", layer.property(card))
    assert layer.property("foxFacing") == (1 if card == "builderCard" else -1)
    for _ in range(12):
        advance(layer, 200)
        for flame in drawn(layer.findChild(QObject, "kitsuneMagic"), "kitsuneFlame"):
            box = flame.mapRectToItem(layer, QRectF(-7, -12, 14, 20))
            assert layer.property("bodyBox").contains(box)
    assert_kitsune_is_clear(view, layer)


def test_resting_saves_the_fox_fire_and_a_resized_window_keeps_it(show):  # noqa: F811
    view, layer = show(0.1)
    set_clock(view, 21)
    go(layer, "rest")
    assert layer.property("foxFire") is False
    assert stroll(layer) is True
    view.findChild(QObject, "builderCard").setProperty("width", 360)
    QApplication.processEvents()
    advance(layer, 100)
    assert layer.property("activity") == "stroll" and layer.property("foxFire") is True


def test_fox_fire_comes_at_most_once_an_hour_and_not_on_every_stroll(show):  # noqa: F811
    view, layer = show(0.1)
    set_clock(view, 21)
    assert stroll(layer) is True
    go(layer, "startPerch", layer.property("builderCard"), False)
    advance(layer, 400)
    assert layer.property("foxFire") is False and layer.property("fireLevel") == 0
    set_clock(view, 21, 59)
    assert stroll(layer) is False
    set_clock(view, 22)
    view.setProperty("values", [0.9])
    assert stroll(layer) is False
    view.setProperty("values", [0.1])
    assert stroll(layer) is True


@pytest.mark.parametrize("end", ["morning", "owner", "motion"])
def test_fox_fire_ends_with_the_night_or_when_she_is_needed(show, end):  # noqa: F811
    view, layer = show(0.1)
    set_clock(view, 5, 59)
    assert stroll(layer) is True
    if end == "morning":
        set_clock(view, 6)
        advance(layer, 400)
    elif end == "owner":
        set_owner(layer, True)
        advance(layer, 50)
    else:
        layer.setProperty("motionEnabled", False)
    assert layer.property("foxFire") is False and layer.property("fireLevel") == 0


def merge(layer, count=1):
    layer.setProperty("merges", layer.property("merges") + count)
    QApplication.processEvents()


def shows(layer, milliseconds):
    """How many celebrations have started so far, and how long she spends in them now."""
    spent = 0
    for _ in range(milliseconds // 50):
        advance(layer, 50)
        spent += 50 * (layer.property("activity") == "celebrate")
    return layer.property("celebrated"), spent


def test_one_merge_gives_one_show_on_a_card_edge_for_eight_seconds(show):  # noqa: F811
    view, layer = show(0.1)
    merge(layer)
    advance(layer, 400)
    assert layer.property("foxPose") == "celebrate"
    card = layer.property("card")
    assert layer.property("foxY") + 77 * 0.8 == pytest.approx(
        card.mapToItem(layer, QPointF(0, 0)).y()
    )
    assert_kitsune_is_clear(view, layer)
    started, spent = shows(layer, 20000)
    assert started == 1 and spent == pytest.approx(7650, abs=150)
    merge(layer, 2)
    assert shows(layer, 30000) == (3, pytest.approx(16000, abs=200))


def test_a_merge_waits_for_her_to_climb_out_of_the_activity_panel(show):  # noqa: F811
    _, layer = prepare_climb(show, "up")
    layer.setProperty("activity", "nap")
    layer.setProperty("activityRemaining", 60000)
    layer.setProperty("card", None)
    layer.setProperty("foxX", 180)
    layer.setProperty("lastClimbAt", -60000)
    merge(layer)
    assert layer.property("activity") == "climb"
    assert shows(layer, 6000)[0] == 1


def test_the_owner_comes_first_and_a_waiting_merge_is_kept(show):  # noqa: F811
    _, layer = show(0.1)
    set_owner(layer, True)
    merge(layer)
    assert shows(layer, 8000) == (0, 0)
    set_owner(layer, False)
    assert shows(layer, 2000)[0] == 1
    set_owner(layer, True)
    advance(layer, 50)
    assert layer.property("activity") in ("urgentRun", "gapJump", "guard")
    set_owner(layer, False)
    assert shows(layer, 8000) == (1, 0)


def test_a_hidden_merge_waits_and_one_without_motion_passes(show):  # noqa: F811
    view, layer = show(0.1)
    view.window().hide()
    merge(layer)
    advance(layer, 9000)
    assert layer.property("activity") == "rest"
    view.window().show()
    assert shows(layer, 2000)[0] == 1
    layer.setProperty("motionEnabled", False)
    merge(layer)
    layer.setProperty("motionEnabled", True)
    assert shows(layer, 8000)[1] == 0


@pytest.mark.parametrize("edge", ["builderCard", "reviewerCard"])
@pytest.mark.parametrize("tails", [1, 5, 9])
def test_the_fan_shows_her_tails_and_stays_in_her_clear_space(show, tails, edge):  # noqa: F811
    view, layer = show(0.1)
    layer.setProperty("tails", tails)
    go(layer, "startStroll", layer.property(edge))
    merge(layer)
    advance(layer, 700)
    fox = layer.findChild(QObject, "homeKitsune")
    resting = {round(tail.property("rotation")) for tail in fan(fox)}
    assert len(resting) == 1  # still folded into one
    advance(layer, 4500)
    assert len({round(tail.property("rotation"), 1) for tail in fan(fox)}) == tails
    magic = layer.findChild(QObject, "kitsuneMagic")
    sparks = drawn(magic, "kitsuneSpark")
    assert len(sparks) == {1: 3, 5: 6, 9: 12}[tails]
    tips = [
        part.mapRectToItem(layer, QRectF(-17, -5.6, 19, 11))
        for tail in fan(fox)
        for part in drawn(tail, "kitsuneTail5")
    ]
    glow = drawn(magic, "kitsuneGlow")[0]
    tips.append(glow.mapRectToItem(layer, glow.boundingRect()))
    for box in [*tips, *(spark.mapRectToItem(layer, QRectF(-3, -5, 6, 10)) for spark in sparks)]:
        assert layer.property("bodyBox").contains(box)
    assert_kitsune_is_clear(view, layer)


@pytest.mark.parametrize(("asked", "shown"), [(0, 1), (1, 1), (9, 9), (12, 9)])
def test_she_has_one_to_nine_tails(show_fox, asked, shown):  # noqa: F811
    _, root = show_fox("celebrate", tails=asked, motionEnabled=False)
    assert len(fan(root)) == shown


def wait_until(met):
    for _ in range(200):
        if met():
            return True
        QTest.qWait(5)
    return False


@pytest.mark.parametrize(("part", "rest"), [("eyelid", 1), ("earAngle", 0)])
def test_a_show_that_starts_in_a_blink_lets_it_end(show_fox, part, rest):  # noqa: F811
    _, root = show_fox("sit")
    movement = "blink" if part == "eyelid" else "earFlick"
    # One movement, without the long pause before it, and slow enough for a busy machine to see.
    script = f"{movement}.animations[0].duration = 1; {movement}.loops = 1; "
    script += f"{movement}.animations[1].duration = 500; {movement}.restart()"
    expression = QQmlExpression(qmlContext(root), root, script)
    expression.evaluate()
    assert not expression.hasError(), expression.error()
    assert wait_until(lambda: root.property(part) != rest)
    root.setProperty("pose", "celebrate")
    assert wait_until(lambda: root.property(part) == rest)
    QTest.qWait(50)
    root.setProperty("pose", "sit")
    assert root.property(part) == rest


@pytest.mark.parametrize("size", [(900, 620), (1200, 760)])
def test_a_merge_brings_out_her_tails_on_the_real_home_page(size):
    store = HomeFakeStore()
    application, engine, window, *_ = load_main_window(home_store=store)
    window.findChild(QObject, "foxPetButton").click()
    window.resize(*size)
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    application.processEvents()
    store.merges = 1
    window._home_view_model.refreshStore()
    seen = False
    for _ in range(60):
        advance(layer, 200)
        seen = seen or layer.property("activity") == "celebrate"
        if layer.property("activity") == "celebrate":
            assert_kitsune_is_clear(window, layer)
    assert seen
    engine.deleteLater()
