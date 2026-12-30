"""Home puts the decorative Kitsune layer on the cards, not on the headline."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.ui.test_home_viewmodel import FakeStore as HomeFakeStore
from tests.ui.test_qml_accessibility import find_control, load_main_window, visual_children


@pytest.fixture
def open_home():
    engines = []

    def open_window(width=1200, long_headline=False):
        application, engine, window, settings, _ = load_main_window(home_store=HomeFakeStore())
        engines.append(engine)
        window.findChild(QObject, "foxPetButton").click()
        window.resize(width, 760)
        if long_headline:
            home = window._home_view_model
            home._state = "error"
            home._stage = "A long headline about a pull request that needs your attention" * 20
            home.tick()
        application.processEvents()
        QTest.qWait(20)
        return application, window, settings

    yield open_window
    for engine in engines:
        engine.deleteLater()
    QApplication.processEvents()


def layer_in(window):
    layer = find_control(window, "kitsuneLayer")
    assert layer is not None
    return layer


def obstacles_in(window):
    page = find_control(window, "homePage")
    for item in visual_children(page):
        name = item.objectName()
        if not item.isVisible() or item.property("opacity") == 0:
            continue
        if item.property("text") or name.endswith(("Dot", "Ring")) or item.inherits("QQuickButton"):
            point = item.mapToItem(page, QPointF(0, 0))
            width = item.width()
            if (
                item.property("text")
                and not item.inherits("QQuickButton")
                and item.property("contentWidth") is not None
            ):
                width = min(width, item.property("contentWidth"))
            yield name, QRectF(point, QSizeF(width, item.height()))


def assert_clear(window):
    page = find_control(window, "homePage")
    layer = layer_in(window)
    body = layer.mapRectToItem(page, layer.property("bodyBox"))
    tail = layer.mapRectToItem(page, layer.property("tailBox"))
    assert body.isValid()
    for name, obstacle in obstacles_in(window):
        assert not body.intersects(obstacle), f"body overlaps {name}"
        if tail.isValid():
            assert not tail.intersects(obstacle), f"tail overlaps {name}"


def assert_on_card(window, card_name):
    page = find_control(window, "homePage")
    layer = layer_in(window)
    card = find_control(window, card_name)
    body = layer.mapRectToItem(page, layer.property("bodyBox"))
    edge = card.mapRectToItem(page, card.boundingRect())
    assert body.bottom() == pytest.approx(edge.top(), abs=1)


def force_activity(window, activity, card_name="builderCard"):
    layer = layer_in(window)
    layer.setProperty("clockEnabled", False)
    if activity == "rest":
        layer.setProperty("activity", "")
        layer.setProperty("card", None)
        assert QMetaObject.invokeMethod(layer, "rest")
    else:
        layer.setProperty("card", find_control(window, card_name))
        layer.setProperty("activity", "perch" if activity == "stroll" else "stroll")
        method = "startStroll" if activity == "stroll" else "startPerch"
        arguments = [Q_ARG("QVariant", None)]
        if activity == "perch":
            arguments.append(Q_ARG("QVariant", False))
        assert QMetaObject.invokeMethod(layer, method, *arguments)
    QApplication.processEvents()
    return layer


def advance(layer, milliseconds):
    for elapsed in range(0, milliseconds, 50):
        layer.setProperty("now", layer.property("now") + min(50, milliseconds - elapsed))
    QApplication.processEvents()


def test_home_uses_the_layer_on_both_cards_and_keeps_the_headline_layout(open_home):
    _, window, _ = open_home()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")
    stage = find_control(window, "homeStatusStage")
    plate = find_control(window, "homeStatusPlate")
    content = find_control(window, "homeStatusContent")
    mark = find_control(window, "homeStatusDot").parentItem()
    headline = find_control(window, "homeStatus")

    assert layer.property("builderCard").objectName() == "builderCard"
    assert layer.property("reviewerCard").objectName() == "reviewerCard"
    assert fox.parentItem().objectName() == "kitsuneLayer"
    assert find_control(window, "homeKitsuneRoam") is None
    assert all(stage.property(name) is None for name in ("roaming", "foxMin", "foxMax"))
    assert (plate.x(), content.x(), content.x() - plate.x()) == (100, 108, 8)
    assert plate.width() == min(stage.width() - plate.x(), headline.width() + 36)
    assert abs(content.y() + content.height() / 2 - stage.height() / 2) <= 1
    assert (mark.width(), mark.height()) == (12, 12)
    font = headline.property("font")
    assert (font.pixelSize(), font.weight()) == (20, 600)


@pytest.mark.parametrize("width", [720, 1200, 1600])
@pytest.mark.parametrize("long_headline", [False, True])
def test_strolls_and_perches_clear_of_home_text_at_every_width(open_home, width, long_headline):
    _, window, _ = open_home(width, long_headline)
    builder = find_control(window, "builderCard")
    reviewer = find_control(window, "reviewerCard")
    if width == 720:
        assert builder.y() + builder.height() <= reviewer.y()

    for card_name in ("builderCard", "reviewerCard"):
        layer = force_activity(window, "stroll", card_name)
        assert layer.property("activity") in {"stroll", "rest"}
        if layer.property("activity") == "stroll":
            assert find_control(window, "homeKitsune").property("pose") == "walk"
            assert_on_card(window, layer.property("card").objectName())
        for _ in range(10):
            advance(layer, 50)
            assert_clear(window)

        layer = force_activity(window, "perch", card_name)
        assert layer.property("activity") in {"perch", "stroll", "rest"}
        if layer.property("activity") == "perch":
            assert find_control(window, "homeKitsune").property("pose") == "perch"
            assert_on_card(window, layer.property("card").objectName())
        assert_clear(window)


def test_each_card_has_a_tail_clear_perch_with_a_short_headline(open_home):
    _, window, _ = open_home()
    home = window._home_view_model
    home._state = "paused"
    home.tick()
    QApplication.processEvents()
    QTest.qWait(20)

    for card_name in ("builderCard", "reviewerCard"):
        layer = force_activity(window, "perch", card_name)
        assert layer.property("activity") == "perch"
        assert layer.property("card").objectName() == card_name
        assert_on_card(window, card_name)
        assert_clear(window)


@pytest.mark.parametrize("width", [720, 1200])
def test_motion_off_sits_still_in_a_free_place(open_home, width):
    application, window, settings = open_home(width, long_headline=True)
    home = window._home_view_model
    for attribute in ("_builder_card", "_reviewer_card"):
        card = getattr(home, attribute)
        setattr(
            home,
            attribute,
            card
            | {
                "headline": "A long card headline that leaves no free edge" * 20,
                "line": "A long card line that leaves no free edge for the hanging tail" * 20,
            },
        )
    home.changed.emit()
    application.processEvents()
    QTest.qWait(20)
    settings.set_motion_preference("reduced")
    QApplication.processEvents()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")

    assert layer.property("activity") == "rest"
    assert layer.property("card") is None
    assert layer.property("canAnimate") is False
    assert fox.property("pose") == "sit"
    assert fox.property("animating") is False
    assert fox.findChild(QObject, "kitsuneBlink").property("running") is False
    assert fox.findChild(QObject, "kitsuneEarFlick").property("running") is False
    assert_clear(window)
    page = find_control(window, "homePage")
    rest_box = layer.mapRectToItem(page, layer.property("bodyBox"))
    assert rest_box.left() >= 0, rest_box
    assert rest_box.right() <= page.width(), rest_box
    position = layer.property("foxX"), layer.property("foxY")
    advance(layer, 500)
    assert position == (layer.property("foxX"), layer.property("foxY"))


def test_kitsune_is_decoration_and_clicks_reach_the_home_action(open_home):
    _, window, _ = open_home()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")
    button = find_control(window, "homeAction")
    assert QAccessible.queryAccessibleInterface(layer).childCount() == 0
    assert not any(
        item.metaObject().className() == "QQuickMouseArea" for item in layer.findChildren(QObject)
    )
    assert layer.property("activeFocusOnTab") is False
    assert fox.property("activeFocusOnTab") is False

    point = button.mapToItem(layer, QPointF(0, 0))
    layer.setProperty("foxX", point.x())
    layer.setProperty("foxY", point.y())
    QApplication.processEvents()
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, pos=center)
    assert clicked == [True]
