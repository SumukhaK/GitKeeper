"""KitsuneLayer.qml uses real card geometry and a deterministic activity clock."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
import pytest
from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

QML_DIR = Path(gitkeeper.ui.__file__).parent / "qml"
HARNESS = """
import QtQuick
import QtQuick.Controls
import "{qml_dir}" as UI
Item {{
    id: fixture; width: 900; height: 500
    property var values: [0.1]; property int index: 0
    function nextRandom() {{ return values[Math.min(index++, values.length - 1)] }}
    Text {{ objectName: "headline"; x: 108; y: 80; width: 120; height: 28; text: "Idle" }}
    Item {{ id: builder; objectName: "builderCard"; x: 40; y: 150; width: 380; height: 90
        Rectangle {{ objectName: "statusMarkDot"; x: 188; y: -42; width: 18; height: 18
            color: "#E8894A" }}
        Text {{ objectName: "builderText"; x: 40; y: 20; width: 180; text: "Builder" }}
        Button {{ x: 280; y: 15; width: 80; height: 32; text: "Start" }} }}
    Item {{ id: reviewer; objectName: "reviewerCard"; x: 440; y: 150; width: 380; height: 90
        Text {{ objectName: "reviewerText"; x: 40; y: 20; width: 180; text: "Reviewer" }}
        Button {{ x: 280; y: 15; width: 80; height: 32; text: "Review" }} }}
    UI.KitsuneLayer {{
        objectName:"kitsuneLayer"; anchors.fill:parent; builderCard:builder; reviewerCard:reviewer
        obstacleRoot:fixture; randomSource:fixture.nextRandom; clockEnabled:false
    }}
}}
"""


@pytest.fixture
def show(tmp_path):
    application = QApplication.instance() or QApplication([])
    views, warnings = [], []
    previous = qInstallMessageHandler(lambda _kind, _context, text: warnings.append(text))

    def load(*random_values):
        path = tmp_path / "KitsuneFixture.qml"
        path.write_text(HARNESS.format(qml_dir=QML_DIR.as_uri()), encoding="utf-8")
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.resize(900, 500)
        view.setInitialProperties({"values": list(random_values)})
        view.setSource(QUrl.fromLocalFile(str(path)))
        assert not view.errors()
        view.show()
        application.processEvents()
        layer = view.rootObject().findChild(QObject, "kitsuneLayer")
        assert layer is not None
        return view.rootObject(), layer

    yield load
    for view in views:
        view.close()
        view.deleteLater()
    qInstallMessageHandler(previous)
    assert warnings == []


def advance(layer, milliseconds, step=50):
    for elapsed in range(0, milliseconds, step):
        layer.setProperty("now", layer.property("now") + min(step, milliseconds - elapsed))
    QApplication.processEvents()


def assert_kitsune_is_clear(view, layer):
    body, tail = layer.property("bodyBox"), layer.property("tailBox")
    assert body.isValid()
    for child in view.findChildren(QObject):
        name = child.objectName()
        is_mark = name.endswith(("Dot", "Ring"))
        if not hasattr(child, "isVisible") or not child.isVisible():
            continue
        if not (child.property("text") or is_mark):
            continue
        point = child.mapToItem(layer, QPointF(0, 0))
        width = child.width()
        if child.property("text") and child.property("contentWidth") is not None:
            width = min(width, child.property("contentWidth"))
        obstacle = QRectF(point, QSizeF(width, child.height()))
        assert not body.intersects(obstacle), f"body overlaps {name}"
        if layer.property("activity") == "perch":
            assert tail.isValid()
            assert not tail.intersects(obstacle), f"tail overlaps {name}"


def test_random_activities_never_repeat(show):
    _, layer = show(0.1, 0.1, 0.9, 0.9)
    activities = [layer.property("activity")]
    for _ in range(1200):
        advance(layer, 50)
        if layer.property("activity") != activities[-1]:
            activities.append(layer.property("activity"))
        if len(activities) == 3:
            break
    assert activities == ["stroll", "perch", "stroll"]


def test_stroll_speed_matches_the_gait_and_she_turns_at_the_edge(show):
    _, layer = show(0.1, 0.1)
    start_x = layer.property("foxX")
    advance(layer, 1000)
    assert layer.property("foxX") - start_x == pytest.approx(29.2, abs=0.2)
    for _ in range(400):
        advance(layer, 50)
        assert layer.property("foxPose") != "jump"
        if layer.property("foxFacing") == -1:
            break
    assert layer.property("foxFacing") == -1


def test_strolls_stay_clear_of_the_headline_in_both_directions(show):
    view, layer = show(0.1, 0.1)
    facings = set()
    for _ in range(400):
        advance(layer, 50)
        assert_kitsune_is_clear(view, layer)
        facings.add(layer.property("foxFacing"))
        if facings == {1, -1}:
            break
    assert facings == {1, -1}


def test_perch_chooses_random_free_places(show):
    first_view, first = show(0.9, 0.1, 0.0, 0.0)
    second_view, second = show(0.9, 0.1, 0.9, 0.0)
    assert first.property("foxX") != second.property("foxX")
    assert_kitsune_is_clear(first_view, first)
    assert_kitsune_is_clear(second_view, second)


def test_status_mark_counts_as_a_perch_obstacle(show):
    view, layer = show(0.9, 0.1, 0.0, 0.0)
    assert layer.property("card").objectName() == "builderCard"
    assert_kitsune_is_clear(view, layer)


def test_without_motion_she_sits_still_in_a_free_place(show):
    view, layer = show(0.1, 0.1)
    layer.setProperty("motionEnabled", False)
    QApplication.processEvents()
    state = layer.property("activity"), layer.property("foxPose"), layer.property("canAnimate")
    assert state == ("rest", "sit", False)
    assert layer.property("foxY") == pytest.approx(150 - 77 * 0.8)
    assert_kitsune_is_clear(view, layer)
    position = layer.property("foxX"), layer.property("foxY")
    advance(layer, 500)
    assert position == (layer.property("foxX"), layer.property("foxY"))


@pytest.mark.parametrize("card_choice", [0.1, 0.9])
def test_perch_body_and_hanging_tail_avoid_every_text_and_button(show, card_choice):
    view, layer = show(0.9, card_choice, 0.0)
    assert layer.property("activity") == "perch" and layer.property("perchRemaining") == 5000
    if card_choice > 0.5:
        assert layer.property("tailBox").left() > layer.property("foxX") + 38.4
    assert_kitsune_is_clear(view, layer)


def test_perch_uses_the_other_card_or_strolls_when_neither_has_room(show):
    view, layer = show(0.9, 0.1, 0.0)

    def block(card):
        text = card.findChild(QObject, card.objectName().replace("Card", "Text"))
        text.setProperty("width", 380)
        text.setProperty("text", "blocked " * 60)
        text.setProperty("x", 0)
        card.setProperty("width", 381)
        QApplication.processEvents()

    block(view.findChild(QObject, "builderCard"))
    assert layer.property("card").objectName() == "reviewerCard"
    assert_kitsune_is_clear(view, layer)
    block(view.findChild(QObject, "reviewerCard"))
    assert layer.property("activity") == "stroll"


def test_resize_puts_a_perch_back_on_the_new_edge(show):
    view, layer = show(0.9, 0.1, 0.5)
    builder = view.findChild(QObject, "builderCard")
    builder.setProperty("x", 70)
    builder.setProperty("y", 220)
    builder.setProperty("width", 340)
    QApplication.processEvents()
    assert layer.property("foxY") == pytest.approx(220 - 77 * 0.8)
    assert_kitsune_is_clear(view, layer)
