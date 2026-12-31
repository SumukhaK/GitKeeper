"""Kitsune's Peek and Teapot surprises: chance, floor, cooldown and preemption."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import PySide6.QtCore as core
import pytest
from PySide6.QtCore import Q_ARG, QObject, QPointF, QRectF, QSizeF, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui
from tests.ui.test_home_viewmodel import FakeStore
from tests.ui.test_qml_accessibility import assert_clear, find_control, load_main_window

QML_DIR = Path(gitkeeper.ui.__file__).parent / "qml"
HARNESS = """
import QtQuick
import QtQuick.Controls
import "{qml_dir}" as UI
Flickable {{
    id: scroller; objectName: "homePage"; width: 900; height: 600
    contentWidth: 900; contentHeight: 600; clip: true
    property var values: [0.1]; property int index: 0
    function nextRandom() {{ return values[Math.min(index++, values.length - 1)] }}
    component DipText: Text {{ id: dipText; property real kitsuneDip: 0
        transform: Translate {{ y: dipText.kitsuneDip }} }}
    Item {{
        id: fixture; width: 900; height: 600
        DipText {{ id: headline; objectName: "headline"; x: 108; y: 40; width: 120; height: 28; text: "Idle" }}
        Item {{ id: builder; objectName: "builderCard"; x: 40; y: 110; width: 380; height: 90
            DipText {{ objectName: "builderText"; x: 40; y: 20; width: 180; text: "Builder" }}
            Button {{ x: 280; y: 15; width: 80; height: 32; text: "Start" }} }}
        Item {{ id: reviewer; objectName: "reviewerCard"; x: 440; y: 110; width: 380; height: 90
            DipText {{ objectName: "reviewerText"; x: 40; y: 20; width: 180; text: "Reviewer" }}
            Button {{ x: 280; y: 15; width: 80; height: 32; text: "Review" }} }}
        Item {{ id: activity; objectName: "activityPanel"; x: 40; y: 300; width: 780; height: 180
            DipText {{ objectName: "activityText"; x: 20; y: 20; width: 180; text: "Activity" }}
            Button {{ x: 660; y: 15; width: 80; height: 32; text: "Details" }} }}
        Item {{ id: footer; objectName: "homeFooter"; x: 0; y: 560; width: 900; height: 40
            Rectangle {{ anchors.fill: parent; color: "#141413" }}
            Text {{ objectName: "footerText"; x: 20; y: 10; width: 300; height: 16; text: "Building #58" }} }}
        UI.KitsuneLayer {{
            objectName: "kitsuneLayer"; anchors.fill: parent
            builderCard: builder; reviewerCard: reviewer; activityPanel: activity
            headlineText: headline; obstacleRoot: fixture; footerItem: footer
            randomSource: scroller.nextRandom; clockEnabled: false
        }}
    }}
}}
"""
TEXTS = ("headline", "builderText", "reviewerText", "activityText", "footerText")


@pytest.fixture
def show(tmp_path):
    application = QApplication.instance() or QApplication([])
    views, warnings = [], []
    previous = qInstallMessageHandler(lambda _kind, _context, text: warnings.append(text))

    def load(*values):
        path = tmp_path / "SurpriseFixture.qml"
        path.write_text(HARNESS.format(qml_dir=QML_DIR.as_uri()), encoding="utf-8")
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.resize(900, 600)
        view.setInitialProperties({"values": list(values) or [0.1]})
        view.setSource(QUrl.fromLocalFile(str(path)))
        assert not view.errors()
        view.show()
        application.processEvents()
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
    layer.setProperty("activity", "rest")
    layer.setProperty("card", None)
    layer.setProperty("surpriseKind", "")
    layer.setProperty("surpriseElapsed", 0)
    QApplication.processEvents()


def assert_clear_of_text(view, layer, box):
    for child in view.findChildren(QObject):
        if child.objectName() in TEXTS and child.isVisible():
            point = child.mapToItem(layer, QPointF(0, 0))
            assert not box.intersects(QRectF(point, QSizeF(child.width(), child.height())))


def test_peek_is_one_in_five_and_rejected_at_the_boundary(show):
    _, rejected = show(0.1, 0.2)
    assert rejected.property("activity") == "stroll" and rejected.property("surpriseKind") == ""
    _, selected = show(0.1, 0.1999)
    assert selected.property("activity") == "peek" and selected.property("surpriseKind") == "peek"


def test_peek_uses_two_safe_places_then_one_ordinary_stroll(show):
    view, layer = show(0.1, 0.1999)
    first, second = layer.property("peekX"), layer.property("peekSecondX")
    footer_top = layer.property("footerTop")
    assert footer_top == pytest.approx(560) and first != second and abs(first - second) >= 80
    assert layer.property("card") is None and layer.property("foxFacing") == -1
    assert layer.property("earAngle") == pytest.approx(-12) and layer.property("foxPose") == "sit"
    assert_clear_of_text(view, layer, QRectF(first, footer_top - 36 * 0.8, 96 * 0.8, 36 * 0.8))
    assert_clear_of_text(view, layer, QRectF(second, footer_top - 36 * 0.8, 96 * 0.8, 36 * 0.8))
    advance(layer, 450)
    assert layer.property("foxX") == pytest.approx(first)
    assert layer.property("foxY") == pytest.approx(footer_top - 36 * 0.8)
    assert layer.property("bodyBox").bottom() == pytest.approx(footer_top)
    fox = layer.findChild(QObject, "homeKitsune")
    assert fox.property("scale") == pytest.approx(0.8)
    assert all(fox.findChild(QObject, f"kitsuneTail{i}").property("scale") == 1 for i in range(6))
    advance(layer, 300)
    assert -12 < layer.property("earAngle") < 8
    advance(layer, 300)
    assert layer.property("earAngle") == pytest.approx(8)
    advance(layer, 300)
    assert layer.property("foxY") == pytest.approx(footer_top) and layer.property("foxX") == first
    advance(layer, 50)
    assert layer.property("foxX") == first and layer.property("foxY") == pytest.approx(footer_top)
    advance(layer, 100)
    assert layer.property("foxX") == pytest.approx(second) and layer.property("foxFacing") == 1
    assert layer.property("foxY") == pytest.approx(footer_top)
    advance(layer, 450)
    assert layer.property("foxY") == pytest.approx(footer_top - 36 * 0.8)
    assert layer.property("earAngle") == pytest.approx(12)
    advance(layer, 300)
    assert -8 < layer.property("earAngle") < 12
    advance(layer, 300)
    assert layer.property("earAngle") == pytest.approx(-8)
    advance(layer, 300)
    assert layer.property("surpriseKind") == "" and layer.property("activity") == "stroll"
    advance(layer, 500)
    assert layer.property("surpriseKind") == "" and layer.property("activity") == "stroll"


def test_teapot_only_from_floor_rest_holds_three_seconds_with_full_tail(show):
    view, layer = show(0.1, 0.1)
    layer.setProperty("activity", "stroll")
    layer.setProperty("card", view.findChild(QObject, "builderCard"))
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
    floor_rest(layer)
    layer.setProperty("card", view.findChild(QObject, "builderCard"))
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
    floor_rest(layer)
    now = layer.property("now")
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == "teapot" and layer.property("activity") == "rest"
    panel = view.findChild(QObject, "activityPanel")
    panel_bottom = panel.mapToItem(layer, QPointF(0, panel.height())).y()
    assert layer.property("foxY") == pytest.approx(panel_bottom - 77 * 0.8)
    surprises = layer.findChild(QObject, "kitsuneSurprises")
    leaf, smoke = surprises.findChild(QObject, "kitsuneLeaf"), surprises.findChild(QObject, "kitsuneSmoke")
    assert leaf.isVisible() and not smoke.isVisible()
    advance(layer, 699)
    assert layer.property("lastTeapotAt") < 0
    advance(layer, 1)
    assert layer.property("lastTeapotAt") == now + 700 and smoke.isVisible()
    assert smoke.property("scale") == pytest.approx(0.4)
    advance(layer, 350)
    assert layer.property("foxPose") == "teapot" and layer.property("activity") == "teapot"
    assert smoke.property("scale") == pytest.approx(1.15) and smoke.property("opacity") == pytest.approx(1)
    fox = layer.findChild(QObject, "homeKitsune")
    assert fox.findChild(QObject, "kitsuneTeapotEarL").isVisible()
    assert fox.findChild(QObject, "kitsuneTeapotEarR").isVisible()
    tails = [fox.findChild(QObject, f"kitsuneTail{i}") for i in range(6)]
    assert all(tail.isVisible() and tail.property("scale") == 1 for tail in tails)
    assert layer.property("bodyBox").bottom() == pytest.approx(panel_bottom)
    assert layer.property("tailBox").bottom() == pytest.approx(panel_bottom)
    assert_clear_of_text(view, layer, layer.property("bodyBox"))
    assert_clear_of_text(view, layer, layer.property("tailBox"))
    tail_rotation = tails[0].property("rotation")
    advance(layer, 300)
    assert tails[0].property("rotation") != pytest.approx(tail_rotation)
    advance(layer, 2999 - 300)
    assert layer.property("foxPose") == "teapot" and layer.property("activity") == "teapot"
    advance(layer, 1)
    assert layer.property("activity") == "rest" and layer.property("surpriseKind") == "teapot"
    advance(layer, 400)
    assert layer.property("surpriseKind") == "" and layer.property("foxPose") == "sit"
    assert not leaf.isVisible() and not smoke.isVisible()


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
    assert layer.property("lastTeapotAt") == base - 3600000
    advance(layer, 699)
    assert layer.property("lastTeapotAt") == base - 3600000
    advance(layer, 1)
    assert layer.property("lastTeapotAt") == base + 700
    advance(layer, 3750)
    assert layer.property("surpriseKind") == ""
    floor_rest(layer)
    started = layer.property("now") - 3599999
    layer.setProperty("lastTeapotAt", started)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""
    layer.setProperty("lastTeapotAt", layer.property("now") - 3600000)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == "teapot"


@pytest.mark.parametrize(("kind", "stage"), [("peek", 450), ("peek", 1600), ("teapot", 350), ("teapot", 2000), ("teapot", 4300)])
def test_needs_owner_ends_a_surprise_and_goes_to_reviewer(show, kind, stage):
    view, layer = show(0.1, 0.1999, 0.1, 0.1)
    if kind == "teapot":
        floor_rest(layer)
        invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == kind
    advance(layer, stage)
    layer.setProperty("needsOwner", True)
    QApplication.processEvents()
    surprises = layer.findChild(QObject, "kitsuneSurprises")
    leaf, smoke = surprises.findChild(QObject, "kitsuneLeaf"), surprises.findChild(QObject, "kitsuneSmoke")
    assert layer.property("surpriseKind") == ""
    assert not leaf.isVisible() and not smoke.isVisible()
    assert layer.property("card").objectName() == "reviewerCard"
    assert layer.property("activity") == "guard" and layer.property("foxPose") == "perch"
    advance(layer, 1000)
    assert layer.property("card").objectName() == "reviewerCard"
    assert layer.property("activity") == "guard" and layer.property("surpriseKind") == ""


@pytest.mark.parametrize("inactive", ["hidden", "minimised", "motion"])
def test_inactive_states_run_no_surprise_animation(show, inactive):
    view, layer = show(0.1, 0.1999, 0.1, 0.1)
    assert layer.property("surpriseKind") == "peek"
    advance(layer, 450)
    window = view.window()
    if inactive == "hidden":
        window.hide()
    elif inactive == "minimised":
        window.showMinimized()
    else:
        layer.setProperty("motionEnabled", False)
    QApplication.processEvents()
    assert layer.property("surpriseKind") == ""
    surprises = layer.findChild(QObject, "kitsuneSurprises")
    leaf, smoke = surprises.findChild(QObject, "kitsuneLeaf"), surprises.findChild(QObject, "kitsuneSmoke")
    assert not leaf.isVisible() and not smoke.isVisible()
    state = tuple(layer.property(name) for name in ("activity", "foxX", "foxY"))
    advance(layer, 500)
    assert state == tuple(layer.property(name) for name in ("activity", "foxX", "foxY"))
    floor_rest(layer)
    layer.setProperty("lastTeapotAt", layer.property("now") - 3600000)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == ""


def test_real_home_footer_is_wired_for_peek_and_teapot():
    application, engine, window, _, _ = load_main_window(home_store=FakeStore())
    window.findChild(QObject, "foxPetButton").click()
    window.resize(1200, 760)
    application.processEvents()
    QTest.qWait(20)
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    assert layer.property("footerItem") is not None
    assert layer.property("footerTop") <= layer.property("height")
    layer.setProperty("randomSource", engine.evaluate("(function(){ return 0.1999; })"))
    layer.setProperty("activity", "")
    layer.setProperty("card", None)
    assert core.QMetaObject.invokeMethod(layer, "startStroll", Q_ARG("QVariant", None))
    application.processEvents()
    assert layer.property("surpriseKind") == "peek"
    advance(layer, 450)
    assert layer.property("bodyBox").bottom() <= layer.property("height")
    floor_rest(layer)
    layer.setProperty("lastTeapotAt", layer.property("now") - 3600000)
    invoke(layer, "startTeapot")
    assert layer.property("surpriseKind") == "teapot"
    advance(layer, 1050)
    assert layer.property("foxPose") == "teapot"
    assert_clear(window)
    engine.deleteLater()
    QApplication.processEvents()
