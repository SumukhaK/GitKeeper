"""Kitsune's Peek and Teapot surprises: chance, floor, cooldown and preemption."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import PySide6.QtCore as core
import pytest
from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

QML_DIR = Path(gitkeeper.ui.__file__).parent / "qml"
HARNESS = """
import QtQuick
import "{qml_dir}" as UI
Flickable {{
    id: s; objectName: "homePage"; width: 900; height: 600
    property var values: [0.1]; property int index: 0
    function nextRandom() {{ return values[index++ % values.length] }}
    Item {{ id: q; width: 900; height: 540
        Text {{ id: h; objectName: "headline"; x: 108; y: 40; width: 120; height: 28; text: "I" }}
        Text {{ id: b; objectName: "builderCard"; x: 40; y: 110; width: 380; height: 90; text:"B" }}
        Text {{id: r; objectName: "reviewerCard"; x: 40; y: 110; width: 380; height: 90; text:"R" }}
        Item {{ id: a; objectName: "activityPanel"; x: 40; y: 300; width: 780; height: 180 }}
        Item {{ id: f; objectName: "homeFooter"; x: 0; y: 560; width: 900; height: 40 }}
        UI.KitsuneLayer {{ objectName: "kitsuneLayer"; anchors.fill: parent
            builderCard: b; reviewerCard: r; activityPanel: a; headlineText: h
            obstacleRoot: q; footerItem: f; randomSource: s.nextRandom; clockEnabled: false }}
    }}
}}
"""
TEXTS = ("headline", "builderCard", "reviewerCard")


@pytest.fixture
def show(tmp_path):
    app = QApplication.instance() or QApplication([])
    views, warnings = [], []
    previous = qInstallMessageHandler(lambda _k, _c, text: warnings.append(text))

    def load(*values):
        path = tmp_path / "SurpriseFixture.qml"
        path.write_text(HARNESS.format(qml_dir=QML_DIR.as_uri()), encoding="utf-8")
        view = QQuickView()
        views.append(view)
        view.setInitialProperties({"values": list(values) or [0.1]})
        view.setSource(QUrl.fromLocalFile(str(path)))
        assert not view.errors()
        view.show()
        app.processEvents()
        return view.rootObject(), view.rootObject().findChild(QObject, "kitsuneLayer")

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


def invoke(layer, method):
    assert core.QMetaObject.invokeMethod(layer, method)
    QApplication.processEvents()


def floor_rest(layer):
    for key, value in dict(activity="rest", card=None, surpriseKind="", surpriseElapsed=0).items():
        layer.setProperty(key, value)
    QApplication.processEvents()


def props(layer, *names):
    return tuple(layer.property(name) for name in names)


def clear_of_text(view, layer, box):
    for child in view.findChildren(QObject):
        if child.objectName() in TEXTS and child.isVisible():
            point = child.mapToItem(layer, QPointF(0, 0))
            assert not box.intersects(QRectF(point, QSizeF(child.width(), child.height())))


def test_peek_chance_and_two_safe_places_then_one_ordinary_stroll(show):
    assert props(show(0.1, 0.2)[1], "activity", "surpriseKind") == ("stroll", "")
    view, layer = show(0.1, 0.1999)
    first, second, top = props(layer, "peekX", "peekSecondX", "footerTop")
    assert top == pytest.approx(560) and abs(first - second) >= 80
    assert props(layer, "card", "foxFacing", "earAngle", "foxPose") == (None, -1, -12, "sit")
    box = QRectF(first, top - 28.8, 76.8, 28.8)
    clear_of_text(view, layer, box)
    clear_of_text(view, layer, box.translated(second - first, 0))
    advance(layer, 1050)
    assert layer.property("earAngle") == pytest.approx(8)
    fox = layer.findChild(QObject, "homeKitsune")
    assert fox.property("scale") == pytest.approx(0.8)
    assert all(fox.findChild(QObject, f"kitsuneTail{i}").property("scale") == 1 for i in range(6))
    advance(layer, 450)
    assert props(layer, "foxX", "foxFacing", "foxY") == (
        pytest.approx(second),
        1,
        pytest.approx(top),
    )
    advance(layer, 1350)
    assert props(layer, "surpriseKind", "activity") == ("", "stroll")
    advance(layer, 500)
    assert props(layer, "surpriseKind", "activity") == ("", "stroll")


def test_teapot_comes_in_ordinary_life_and_not_twice_an_hour(show):
    _, layer = show(*[((i * 37 + 11) % 100) / 100 for i in range(97)])
    starts = []
    for _ in range(7200):
        was = layer.property("surpriseKind") == "teapot"
        layer.setProperty("now", layer.property("now") + 1000)
        if not was and layer.property("surpriseKind") == "teapot":
            starts.append(layer.property("now"))
    QApplication.processEvents()
    assert starts and starts[0] <= 7200000
    assert all(b - a >= 3600000 for a, b in zip(starts, starts[1:]))


def test_peek_places_are_two_random_safe_spots(show):
    values = [v for i in range(60) for v in (0.1, ((i * 37 + 11) % 100) / 100, ((i * 53 + 7) % 100) / 100)]
    view, layer = show(*values)
    view.setProperty("index", 0)
    seen = []
    for _ in range(60):
        layer.setProperty("surpriseKind", ""); layer.setProperty("surpriseElapsed", 0)
        invoke(layer, "maybePeek")
        assert layer.property("surpriseKind") == "peek"
        first, second = props(layer, "peekX", "peekSecondX")
        assert abs(first - second) >= 80
        box = QRectF(first, layer.property("footerTop") - 28.8, 76.8, 28.8)
        clear_of_text(view, layer, box)
        clear_of_text(view, layer, box.translated(second - first, 0))
        seen += [first, second]
    assert len({round(x, 2) for x in seen}) > 30


def test_teapot_only_from_floor_rest_holds_three_seconds_with_full_tail(show):
    view, layer = show(0.1, 0.9)
    card = view.findChild(QObject, "builderCard")
    layer.setProperty("card", card)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
    floor_rest(layer)
    invoke(layer, "startTeapot")
    assert props(layer, "surpriseKind", "activity") == ("teapot", "rest")
    panel = view.findChild(QObject, "activityPanel")
    bottom = panel.mapToItem(layer, QPointF(0, panel.height())).y()
    surprises = layer.findChild(QObject, "kitsuneSurprises")
    leaf, smoke = (surprises.findChild(QObject, name) for name in ("kitsuneLeaf", "kitsuneSmoke"))
    assert leaf.isVisible() and not smoke.isVisible()
    advance(layer, 700)
    assert smoke.isVisible()
    advance(layer, 350)
    assert layer.property("foxPose") == "teapot"
    fox = layer.findChild(QObject, "homeKitsune")
    tails = [fox.findChild(QObject, f"kitsuneTail{i}") for i in range(6)]
    assert all(tail.isVisible() and tail.property("scale") == 1 for tail in tails)
    assert layer.property("bodyBox").bottom() == pytest.approx(bottom)
    advance(layer, 3000)
    assert props(layer, "activity", "surpriseKind") == ("rest", "teapot")
    spot = props(layer, "foxX", "foxY")
    advance(layer, 400)
    assert props(layer, "surpriseKind", "foxPose", "foxX", "foxY") == ("", "sit", *spot)
    advance(layer, 1500)
    assert layer.property("activity") not in ("rest", "teapot")


def test_teapot_cooldown_is_an_hour_and_starts_at_the_puff(show):
    _, layer = show(0.1, 0.1)
    floor_rest(layer)
    base = layer.property("now")
    layer.setProperty("lastTeapotAt", base - 3599999)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
    layer.setProperty("lastTeapotAt", base - 3600000)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == "teapot"
    advance(layer, 699)
    assert layer.property("lastTeapotAt") == base - 3600000
    advance(layer, 1)
    assert layer.property("lastTeapotAt") == base + 700


@pytest.mark.parametrize(
    ("kind", "stage"),
    [("peek", 450), ("peek", 1600), ("teapot", 350), ("teapot", 2000), ("teapot", 4300)],
)
def test_needs_owner_ends_a_surprise_and_goes_to_reviewer(show, kind, stage):
    _, layer = show(0.1, 0.1999, 0.1, 0.1)
    if kind == "teapot":
        floor_rest(layer)
        invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == kind
    advance(layer, stage)
    layer.setProperty("needsOwner", True)
    QApplication.processEvents()
    assert layer.property("surpriseKind") == ""
    assert layer.property("card").objectName() == "reviewerCard"
    assert props(layer, "activity", "foxPose") == ("guard", "perch")


@pytest.mark.parametrize("inactive", ["hidden", "minimised", "motion"])
def test_inactive_states_run_no_surprise_animation(show, inactive):
    view, layer = show(0.1, 0.1999, 0.1, 0.1)
    advance(layer, 450)
    if inactive == "motion":
        layer.setProperty("motionEnabled", False)
    elif inactive == "hidden":
        view.window().hide()
    else:
        view.window().showMinimized()
    QApplication.processEvents()
    assert layer.property("surpriseKind") == ""
    assert not layer.findChild(QObject, "kitsuneSurprises").isVisible()
    state = props(layer, "activity", "foxX", "foxY")
    advance(layer, 500)
    assert props(layer, "activity", "foxX", "foxY") == state
    floor_rest(layer)
    layer.setProperty("lastTeapotAt", layer.property("now") - 3600000)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
