"""The lights around Kitsune: three small fox-fires float along when she strolls at night."""

from datetime import datetime

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QRectF
from PySide6.QtWidgets import QApplication

from tests.ui.test_kitsune_layer import (  # noqa: F401
    advance,
    assert_kitsune_is_clear,
    set_owner,
    show,
)


def drawn(item, name):
    """Every drawn part whose name starts so, those of a Repeater included."""
    found = [item] if item.objectName().startswith(name) else []
    return found + [part for child in item.childItems() for part in drawn(child, name)]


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
