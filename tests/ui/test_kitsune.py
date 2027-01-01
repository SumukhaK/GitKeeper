"""Kitsune's real QML drawing, gait geometry, and animation gates."""

import math
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QObject, QPointF, QRectF, QUrl, qInstallMessageHandler
from PySide6.QtGui import QAccessible, QColor, QPolygonF
from PySide6.QtQml import QQmlProperty
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui
from tests.ui.test_theme_tokens import contrast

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
    part(root, "kitsuneTail").setProperty("visible", False)
    image = view.grabWindow()
    for index, hip in enumerate(hips):
        assert contrast(image.pixelColor(hip), QColor("#0E0E0D")) > 3, (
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


def corners(outline):
    """Where the curves of an outline meet at an angle; a straight line ends each run of curves."""
    found = []
    for run in outline.split("L"):
        numbers = [float(number) for number in re.findall(r"-?[0-9.]+", run)]
        points = [QPointF(*pair) for pair in zip(numbers[::2], numbers[1::2], strict=True)]
        for index in range(3, len(points) - 1, 3):
            joint = points[index]
            come, go = joint - points[index - 1], points[index + 1] - joint
            size = math.hypot(come.x(), come.y()) * math.hypot(go.x(), go.y())
            if QPointF.dotProduct(come, go) < 0.98 * size:
                found.append(joint)
    return found


def test_her_tail_is_one_smooth_outline_with_a_pointed_cream_end(show):
    _, root = show()
    shape = root.property("tailShape").toVariant()
    assert shape["fur"].count("C") >= 10 and corners(shape["fur"]) == []
    ends = corners(shape["cream"])
    assert ends and all((point - shape["tip"]).manhattanLength() < 0.1 for point in ends)
    assert part(root, "kitsuneBlink").property("running") is True
    assert part(root, "kitsuneEarFlick").property("running") is True


def test_her_tail_waves_from_the_root_to_the_tip(show):
    _, root = show(motionEnabled=False)
    seen = []
    for step in range(20):
        root.setProperty("phase", step / 20)
        tip = root.property("tailShape").toVariant()["tip"]
        assert 45 < math.hypot(tip.x(), tip.y()) < 60, "it keeps its length"
        seen.append(tip.y())
    assert max(seen) - min(seen) > 8


@pytest.mark.parametrize("pose", ["walk", "run"])
def test_full_tail_may_leave_the_box_without_body_crossing_right_edge(show, pose):
    view, root = show(pose, motionEnabled=False)
    tail = part(root, "kitsuneTail")
    leftmost = []
    for phase in (0, 0.18, 0.31, 0.5, 0.75, 0.9):
        root.setProperty("phase", phase)
        leftmost.append(tail.mapToItem(root, tail.property("tip")).x())
        image = view.grabWindow()
        assert [y for y in range(86) if image.pixelColor(95, y) != QColor("#0E0E0D")] == []
    assert min(leftmost) < -8


def test_perched_tail_swings_below_the_edge(show):
    _, root = show("perch", motionEnabled=False)
    tail = part(root, "kitsuneHangingTail")
    tips = []
    for step in range(20):
        root.setProperty("phase", step / 20)
        tips.append(tail.property("tip"))
    assert all(40 < tip.y() < 44 and abs(tip.x()) < 24 for tip in tips)
    assert max(tip.x() for tip in tips) - min(tip.x() for tip in tips) > 10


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


@pytest.mark.parametrize("colour", range(6))
def test_every_coat_is_lit_from_above(show, colour):
    view, root = show("sit", colour=colour, motionEnabled=False)
    image = view.grabWindow()
    top, bottom = (image.pixelColor(40, y) for y in (45, 71))
    assert contrast(top, bottom) > 1.25, "she has volume"
    assert abs(top.hslHueF() - bottom.hslHueF()) < 0.06, "in the colour of her own coat"


def test_a_dark_haze_goes_with_her_paws_only_while_she_climbs(show):
    for pose in POSES + ("trot",):
        _, root = show(pose, motionEnabled=False)
        assert part(root, "kitsuneHaze").property("visible") is (pose == "trot")


def outline_box(root, tail):
    """All of a tail's outline, its light and shade included, in her 96 px space."""
    shape = tail.property("shape").toVariant()
    numbers = [
        float(number)
        for name in ("fur", "cream", "shade", "rim")
        for number in re.findall(r"-?[0-9.]+", shape[name])
    ]
    points = zip(numbers[::2], numbers[1::2], strict=True)
    return QPolygonF([tail.mapToItem(root, QPointF(*pair)) for pair in points]).boundingRect()


def tails_of(item):
    own = [item] if item.objectName() in ("kitsuneTail", "kitsuneHangingTail") else []
    return own + [tail for child in item.childItems() for tail in tails_of(child)]


def test_her_hanging_tail_swings_inside_the_room_kept_for_it(show):
    layer = (KITSUNE.parent / "KitsuneLayer.qml").read_text(encoding="utf-8")
    room = re.search(r"hangingRoom: Qt\.rect\(([^)]*)\)", layer)
    kept = QRectF(*(float(number) for number in room[1].split(",")))
    _, root = show("perch", motionEnabled=False)
    for step in range(36):
        root.setProperty("phase", step / 36)
        swung = outline_box(root, part(root, "kitsuneHangingTail"))
        below = swung.intersected(QRectF(-100, kept.top(), 300, 200))  # above that is her body
        assert kept.contains(below), (step, below)


@pytest.mark.parametrize("pose", ["walk", "run", "perch"])
@pytest.mark.parametrize("facing", [1, -1])
def test_her_kept_pictures_hold_every_tail_with_its_light(show, pose, facing):
    frames = (KITSUNE.parent / "KitsuneFrames.qml").read_text(encoding="utf-8")
    camera = re.search(r"id: camera\s+x: (\S+); y: (\S+); width: (\d+); height: (\d+)", frames)
    picture = QRectF(*map(float, camera.groups()))
    _, root = show(pose, tails=9, facing=facing, motionEnabled=False)
    for step in range(21):
        root.setProperty("phase", step / 21)
        tails = [tail for tail in tails_of(root) if tail.isVisible()]
        assert len(tails) == 9
        for tail in tails:
            assert picture.adjusted(2, 2, -2, -2).contains(outline_box(root, tail))


@pytest.mark.parametrize("colour", range(6))
def test_every_tone_of_a_coat_comes_from_its_fur(show, colour):
    _, root = show(colour=colour, motionEnabled=False)
    rim, fur, shade, far, far_shade = (
        root.property(name) for name in ("furRim", "fur", "furShade", "farFur", "farShade")
    )
    brightness = [tone.valueF() for tone in (rim, fur, shade, far, far_shade)]
    assert brightness == sorted(brightness, reverse=True) and len(set(brightness)) == 5
    assert all(abs(tone.hsvHueF() - fur.hsvHueF()) < 0.01 for tone in (shade, far, far_shade))
    assert rim.redF() - rim.blueF() > fur.redF() - fur.blueF() - 0.15, "the light is warm"


def test_a_resting_tail_keeps_its_own_shape_after_another_pose(show):
    _, root = show("crouch", motionEnabled=False)
    streaming = root.property("tailShape").toVariant()["fur"]
    root.setProperty("pose", "sit")
    assert root.property("tailShape").toVariant()["fur"] != streaming
