"""Kitsune's real QML drawing, gait geometry, and animation gates."""

import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QObject, QPointF, QUrl, qInstallMessageHandler
from PySide6.QtGui import QAccessible, QColor
from PySide6.QtQml import QQmlProperty
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

KITSUNE = Path(gitkeeper.ui.__file__).parent / "qml" / "Kitsune.qml"
POSES = ("walk", "run", "jump", "stretch", "sit", "perch", "yawn", "sleep")


@pytest.fixture
def show():
    application = QApplication.instance() or QApplication([])
    views = []
    warnings = []
    previous = qInstallMessageHandler(lambda _kind, _context, text: warnings.append(text))

    def load(pose="walk", **properties):
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setColor(QColor("#0E0E0D"))
        view.resize(96, 86)
        view.setInitialProperties({"pose": pose} | properties)
        view.setSource(QUrl.fromLocalFile(str(KITSUNE)))
        assert not view.errors()
        view.show()
        application.processEvents()
        assert view.rootObject() is not None
        return view, view.rootObject()

    yield load
    for view in views:
        view.close()
        view.deleteLater()
    qInstallMessageHandler(previous)
    assert warnings == []


def part(root, name):
    item = root.findChild(QObject, name)
    assert item is not None, name
    return item


def running_animations(root):
    return [
        item.metaObject().className()
        for item in root.findChildren(QObject)
        if "Animation" in item.metaObject().className() and item.property("running") is True
    ]


def pixels(image):
    return tuple(image.pixelColor(x, y).rgba() for x in range(96) for y in range(86))


def test_every_pose_draws_a_distinct_picture_without_qml_warnings(show):
    pictures = {}
    for pose in POSES:
        view, root = show(pose, motionEnabled=False)
        assert (root.width(), root.height()) == (96, 86)
        assert (root.implicitWidth(), root.implicitHeight()) == (96, 86)
        image = view.grabWindow()
        assert not image.isNull()
        pictures[pose] = pixels(image)
        assert len(set(pictures[pose])) > 4
    assert len(set(pictures.values())) == len(POSES)


@pytest.mark.parametrize("pose", ["jump", "stretch"])
def test_every_hip_starts_inside_the_drawn_body(show, pose):
    view, root = show(pose, motionEnabled=False)
    legs = [part(root, f"kitsuneLeg{index}") for index in range(4)]
    hips = [leg.mapToItem(root, QPointF(0, 0)).toPoint() for leg in legs]
    for leg in legs:
        leg.setProperty("visible", False)
    part(root, "kitsuneTail0").setProperty("visible", False)
    image = view.grabWindow()
    for index, hip in enumerate(hips):
        assert image.pixelColor(hip).name() in {"#e8894a", "#f6e3c5"}, (
            f"{pose} leg {index} hip at {hip.x()}, {hip.y()} is outside the body"
        )


@pytest.mark.parametrize("pose", ["stretch", "crouch"])
def test_fixed_pose_paws_stand_on_the_ground(show, pose):
    _, root = show(pose, motionEnabled=False)
    for index in range(4):
        leg = part(root, f"kitsuneLeg{index}")
        shin = next(item for item in leg.childItems() if item.property("y") == 12)
        paw = next(item for item in shin.childItems() if item.property("y") == 12.5)
        lowest = paw.mapToItem(root, QPointF(1.4, 2.4)).y()
        assert 76 <= lowest <= 80, f"{pose} leg {index} paw ends at y={lowest:.3f}"


def test_an_unknown_pose_draws_sit(show):
    unknown, _ = show("dance", motionEnabled=False)
    sitting, _ = show("sit", motionEnabled=False)
    assert pixels(unknown.grabWindow()) == pixels(sitting.grabWindow())


def test_facing_mirrors_the_whole_drawing_around_its_centre(show):
    _, root = show()
    mirror = part(root, "kitsuneMirror")
    assert mirror.property("xScale") == 1
    root.setProperty("facing", -1)
    assert mirror.property("xScale") == -1
    assert QQmlProperty(mirror, "origin.x").read() == 48


def test_motion_off_freezes_every_animation(show):
    _, root = show()
    assert running_animations(root)
    root.setProperty("motionEnabled", False)
    assert running_animations(root) == []
    before = [root.property(name) for name in ("phase", "eyelid", "earAngle")]
    QTest.qWait(80)
    assert [root.property(name) for name in ("phase", "eyelid", "earAngle")] == before


def test_hidden_and_minimised_windows_stop_every_animation(show):
    view, root = show()
    view.hide()
    assert running_animations(root) == []
    view.show()
    assert running_animations(root)
    view.showMinimized()
    assert running_animations(root) == []
    view.showNormal()
    root.setProperty("active", False)
    assert running_animations(root) == []


def test_moving_controls_the_gait_without_stopping_idle_animation(show):
    _, root = show(moving=False)
    assert part(root, "kitsuneBlink").property("running") is True
    QTest.qWait(60)
    assert root.property("phase") == 0
    root.setProperty("moving", True)
    QTest.qWait(60)
    assert root.property("phase") > 0


def test_six_tail_parts_follow_each_other_and_face_has_idle_animations(show):
    _, root = show()
    tails = [part(root, f"kitsuneTail{index}") for index in range(6)]
    assert all(tails[index].parentItem() is tails[index - 1] for index in range(1, 6))
    root.setProperty("phase", 0.31)
    assert len({round(tail.property("rotation"), 3) for tail in tails}) == 6
    assert part(root, "kitsuneBlink").property("running") is True
    assert part(root, "kitsuneEarFlick").property("running") is True


@pytest.mark.parametrize("pose", ["walk", "run"])
def test_full_tail_may_leave_the_box_without_body_crossing_right_edge(show, pose):
    view, root = show(pose, motionEnabled=False)
    tail_tip = part(root, "kitsuneTail5")
    leftmost = []
    for phase in (0, 0.18, 0.31, 0.5, 0.75, 0.9):
        root.setProperty("phase", phase)
        leftmost.append(tail_tip.mapToItem(root, QPointF(-17, 1)).x())
        image = view.grabWindow()
        assert [y for y in range(86) if image.pixelColor(95, y) != QColor("#0E0E0D")] == []
    assert min(leftmost) < -8


def test_perched_tail_swings_as_a_chain(show):
    _, root = show("perch")
    tail = part(root, "kitsuneHangingTail")
    tails = [tail, tail.childItems()[-1], tail.childItems()[-1].childItems()[-1]]
    QTest.qWait(100)
    assert root.property("phase") > 0 and len({tail.property("rotation") for tail in tails}) == 3


def test_kitsune_is_decoration_not_an_input_control(show):
    view, root = show()
    assert QAccessible.queryAccessibleInterface(view).childCount() == 0
    assert not any(
        item.metaObject().className() == "QQuickMouseArea" for item in root.findChildren(QObject)
    )


@pytest.mark.parametrize("pose", ["walk", "run"])
def test_every_paw_passed_to_the_leg_solver_is_within_reach(show, pose):
    _, root = show(pose, motionEnabled=False)
    legs = [part(root, f"kitsuneLeg{index}") for index in range(4)]
    for frame in range(65):
        root.setProperty("phase", frame / 64)
        for leg in legs:
            distance = leg.property("pawDistance")
            assert math.isfinite(distance)
            assert 0.5 <= distance <= 24.5
