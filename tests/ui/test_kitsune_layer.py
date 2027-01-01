"""KitsuneLayer.qml uses real card geometry and a deterministic activity clock."""

import math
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
from gitkeeper.relay import live_steps
from gitkeeper.relay.state import Phase
from tests.ui.test_home_viewmodel import FakeStore as HomeFakeStore
from tests.ui.test_home_viewmodel import record as home_record
from tests.ui.test_qml_accessibility import find_control, load_main_window

QML_DIR = Path(gitkeeper.ui.__file__).parent / "qml"
HARNESS = """
import QtQuick
import QtQuick.Controls
import "{qml_dir}" as UI
Flickable {{
    id: scroller; objectName: "homePage"; width: 900; height: 500
    contentWidth: 900; contentHeight: 650; clip: true
    property var values: [0.1]; property int index: 0
    property real wallTime: new Date(2026, 11, 31, 12).getTime()
    function nextRandom() {{ return values[Math.min(index++, values.length - 1)] }}
    component DipText: Text {{ id: dipText; property real kitsuneDip: 0
        transform: Translate {{ y: dipText.kitsuneDip }} }}
    Item {{
        id: fixture; width: 900; height: 650
        DipText {{ id: headline; objectName: "headline"; x: 108; y: 80; width: 120; height: 28
            text: "Idle" }}
        Item {{ id: builder; objectName: "builderCard"; x: 40; y: 150; width: 380; height: 90
            Rectangle {{ objectName: "statusMarkDot"; x: 188; y: -42; width: 18; height: 18
                color: "#E8894A" }}
            DipText {{ objectName: "builderText"; x: 40; y: 20; width: 180; text: "Builder" }}
            Button {{ x: 280; y: 15; width: 80; height: 32; text: "Start" }} }}
        Item {{ id: reviewer; objectName: "reviewerCard"; x: 440; y: 150; width: 380; height: 90
            DipText {{ objectName: "reviewerText"; x: 40; y: 20; width: 180; text: "Reviewer" }}
            Button {{ x: 280; y: 15; width: 80; height: 32; text: "Review" }} }}
        Item {{ id: activity; objectName: "activityPanel"; x: 40; y: 300; width: 780; height: 180
            DipText {{ objectName: "activityText"; x: 20; y: 20; width: 180; text: "Activity" }}
            DipText {{ id: bottomRow; objectName: "activityBottomRow"; visible: false
                x: 311; y: 140; width: 250; height: 20; text: "A bottom activity row" }}
            Button {{ x: 660; y: 15; width: 80; height: 32; text: "Details" }} }}
        UI.KitsunePack {{ objectName: "kitsunePack"; anchors.fill: parent; host: layer }}
        UI.KitsuneLayer {{
            id: layer
            objectName:"kitsuneLayer";anchors.fill:parent;builderCard:builder;reviewerCard:reviewer
            activityPanel:activity;headlineText:headline;obstacleRoot:fixture;randomSource:scroller.nextRandom;clockEnabled:false
            wallClock: () => scroller.wallTime
        }}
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
        view.setInitialProperties({"values": list(random_values) or [0.1]})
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


def call(layer, method):
    assert core.QMetaObject.invokeMethod(layer, method)
    QApplication.processEvents()


def assert_kitsune_is_clear(view, layer):
    body, tail = layer.property("bodyBox"), layer.property("tailBox")
    assert body.isValid()
    butterfly = layer.findChild(QObject, "kitsuneButterfly")
    boxes = [("body", body)]
    if layer.property("butterflyVisible"):
        boxes.append(("butterfly", butterfly.mapRectToItem(layer, butterfly.boundingRect())))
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
        for actor, box in boxes:
            assert not box.intersects(obstacle), f"{actor} overlaps {name}"
        if layer.property("activity") in ("perch", "yawn", "nap", "guard"):
            assert tail.isValid()
            assert not tail.intersects(obstacle), f"tail overlaps {name}"


def show_bottom_row(view, x, width, y=140):
    row = view.findChild(QObject, "activityBottomRow")
    row.setProperty("x", x)
    row.setProperty("y", y)
    row.setProperty("width", width)
    row.setProperty("text", "Activity row " * 20)
    row.setProperty("visible", True)
    QApplication.processEvents()
    return row


def test_random_activities_never_repeat(show):
    _, layer = show(0.1, 0.1, 0.9, 0.9)
    activities = [layer.property("activity")]
    for _ in range(1200):
        advance(layer, 50)
        if layer.property("activity") != activities[-1]:
            activities.append(layer.property("activity"))
        if len(activities) == 3:
            break
    assert activities == ["stroll", "perch", "stroll"]  # no line in reach to climb


def test_automatic_choices_pick_the_butterfly_but_never_twice_in_a_row(show):
    _, layer = show(*[value / 1000 for value in range(1000)])
    activities = []
    for _ in range(1000):
        previous = layer.property("lastActivity")
        call(layer, "chooseActivity")
        activity = layer.property("activity")
        if previous == "butterfly":
            assert activity != "butterfly"
        activities.append(activity)
    assert "butterfly" in activities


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
    first_view, first = show(0.9, 0.1, 0.0, 0.0, 0.9)
    second_view, second = show(0.9, 0.1, 0.9, 0.0, 0.9)
    assert first.property("foxX") != second.property("foxX")
    assert_kitsune_is_clear(first_view, first)
    assert_kitsune_is_clear(second_view, second)


def test_status_mark_counts_as_a_perch_obstacle(show):
    view, layer = show(0.9, 0.1, 0.0, 0.0, 0.9)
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
    view, layer = show(0.9, card_choice, 0.0, 0.0, 0.9)
    assert layer.property("activity") == "perch" and layer.property("perchRemaining") == 5000
    if card_choice > 0.5:
        assert layer.property("tailBox").left() > layer.property("foxX") + 38.4
    assert_kitsune_is_clear(view, layer)


def test_perch_uses_the_other_card_or_strolls_when_neither_has_room(show):
    view, layer = show(0.9, 0.1, 0.0, 0.9)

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
    view, layer = show(0.9, 0.1, 0.5, 0.9)
    builder = view.findChild(QObject, "builderCard")
    builder.setProperty("x", 70)
    builder.setProperty("y", 220)
    builder.setProperty("width", 340)
    QApplication.processEvents()
    assert layer.property("foxY") == pytest.approx(220 - 77 * 0.8)
    assert_kitsune_is_clear(view, layer)


def test_yawn_is_perched_and_emits_one_puff_at_the_random_boundary(show):
    _, layer = show(0.9, 0.9, 0.0, 0.0, 0.32)
    assert layer.property("activity") == "yawn"
    assert layer.property("puffCount") == 1
    advance(layer, 420)
    assert layer.property("puffing") is True
    advance(layer, 340)
    assert layer.property("puffing") is False
    advance(layer, 490)
    assert layer.property("activity") == "perch"
    assert layer.property("puffCount") == 1
    _, boundary = show(0.9, 0.9, 0.0, 0.0, 1 / 3)
    assert boundary.property("activity") == "perch"
    assert boundary.property("puffCount") == 0
    boundary.setProperty("activity", "stroll")
    call(boundary, "startYawn")
    assert boundary.property("activity") == "stroll"


@pytest.mark.parametrize(("direction", "row_x"), [(0.1, 311), (0.9, 219)])
def test_butterfly_chase_has_two_missed_pounces_then_ends(show, direction, row_x):
    view, layer = show(direction, direction)
    show_bottom_row(view, row_x, 250)
    call(layer, "startButterfly")
    panel = view.findChild(QObject, "activityPanel")
    bottom = panel.mapToItem(layer, QPointF(0, panel.height())).y()
    floor = bottom - 77 * 0.8
    assert layer.property("foxY") == pytest.approx(floor)
    assert layer.property("foxPose") == "crouch"
    seen = set()
    previous_butterfly_x = layer.property("butterflyX")
    for _ in range(400):
        activity = layer.property("activity")
        if activity not in ("butterfly", "crouch", "pounce"):
            break
        seen.add(activity)
        assert layer.property("butterflyVisible") is True
        butterfly_x = layer.property("butterflyX")
        assert abs(butterfly_x - previous_butterfly_x) <= 42 * 50 / 1000 + 1e-9
        previous_butterfly_x = butterfly_x
        direction = layer.property("foxFacing")
        assert (layer.property("butterflyX") - layer.property("foxX")) * direction > 0
        assert layer.property("foxY") <= floor + 0.001
        assert_kitsune_is_clear(view, layer)
        advance(layer, 50)
    assert {"butterfly", "crouch", "pounce"} <= seen
    assert layer.property("pounceCount") == 2
    assert layer.property("butterflyVisible") is False


def assert_chase_is_clear(view, layer):
    for _ in range(400):
        if layer.property("activity") not in ("butterfly", "crouch", "pounce"):
            break
        assert_kitsune_is_clear(view, layer)
        advance(layer, 50)
    assert layer.property("pounceCount") == 2


def row_bottom_distance(view, layer, row):
    panel = view.findChild(QObject, "activityPanel")
    panel_bottom = panel.mapToItem(layer, QPointF(0, panel.height())).y()
    row_bottom = row.mapToItem(layer, QPointF(0, row.height())).y()
    return panel_bottom - row_bottom


def test_butterfly_rejects_a_row_in_the_raised_pounce_zone(show):
    view, layer = show(0.1, 0.1)
    row = show_bottom_row(view, 20, 250, 90)
    assert row_bottom_distance(view, layer, row) == pytest.approx(70)
    call(layer, "startButterfly")
    assert_chase_is_clear(view, layer)


def test_butterfly_allows_a_row_above_the_raised_pounce_zone(show):
    view, layer = show(0.1, 0.1)
    row = show_bottom_row(view, 20, 250, 74)
    assert row_bottom_distance(view, layer, row) == pytest.approx(86)
    call(layer, "startButterfly")
    assert_chase_is_clear(view, layer)


@pytest.mark.parametrize(("row_x", "chases"), [(305, False), (306, True)])
def test_butterfly_requires_room_for_the_whole_chase(show, row_x, chases):
    view, layer = show(0.1, 0.1)
    show_bottom_row(view, row_x, 300)
    call(layer, "startButterfly")
    assert (layer.property("activity") == "butterfly") is chases
    assert layer.property("butterflyVisible") is chases
    assert_kitsune_is_clear(view, layer)


def test_butterfly_has_four_flapping_wings_and_a_slim_body(show):
    _, layer = show(0.1, 0.1)
    call(layer, "startButterfly")
    butterfly = layer.findChild(QObject, "kitsuneButterfly")
    wings = [butterfly.findChild(QObject, f"butterflyWing{index}") for index in range(4)]
    body = butterfly.findChild(QObject, "butterflyBody")
    assert (butterfly.width(), butterfly.height()) == (22, 18)
    assert all(wing is not None and wing.isVisible() for wing in wings)
    assert body is not None and body.width() < body.height()
    closed = [wing.property("scale") for wing in wings]
    advance(layer, 225)
    opened = [wing.property("scale") for wing in wings]
    assert all(later > earlier for earlier, later in zip(closed, opened, strict=True))


def test_nap_bounds_and_exactly_one_stretch(show):
    shortest_view, shortest = show(0.1, 0.0)
    call(shortest, "startNap")
    assert shortest.property("activity") == "nap"
    assert shortest.property("activityRemaining") == 20000
    advance(shortest, 19999)
    assert shortest.property("activity") == "nap"
    advance(shortest, 1)
    assert shortest.property("activity") == "stretch"
    assert shortest.property("activityRemaining") == 1400
    assert_kitsune_is_clear(shortest_view, shortest)
    shortest.setProperty("activityRemaining", 700)
    shortest_view.findChild(QObject, "activityPanel").setProperty("x", 50)
    QApplication.processEvents()
    assert shortest.property("activity") == "stretch"
    assert shortest.property("activityRemaining") == 700
    advance(shortest, 1400)
    assert shortest.property("activity") not in ("nap", "stretch")
    advance(shortest, 100)
    assert shortest.property("activity") != "stretch"
    _, longest = show(0.1, 0.99999)
    call(longest, "startNap")
    assert longest.property("activityRemaining") == 60000


def test_stretch_without_a_wide_free_span_chooses_another_activity(show):
    view, layer = show(0.1, 0.0)
    show_bottom_row(view, 100, 580)
    call(layer, "startNap")
    assert layer.property("activity") == "nap"
    advance(layer, 20000)
    assert layer.property("activity") != "stretch"
    assert_kitsune_is_clear(view, layer)


def test_crouch_pounce_and_stretch_keep_the_full_tail(show):
    _, layer = show()
    fox = layer.findChild(QObject, "homeKitsune")
    tail = fox.findChild(QObject, "kitsuneTail")
    for activity, pose in (("crouch", "crouch"), ("pounce", "jump"), ("stretch", "stretch")):
        layer.setProperty("activity", activity)
        assert fox.property("effectivePose") == pose
        assert tail.isVisible() and tail.property("scale") == 1
        assert layer.property("bodyBox").isValid()
        assert layer.property("tailBox").isValid()


def test_failed_perch_on_narrow_cards_chooses_a_new_activity(show):
    view, layer = show(0.1, 0.1)
    for name in ("builderCard", "reviewerCard"):
        card = view.findChild(QObject, name)
        card.setProperty("width", 60)
    layer.setProperty("activity", "stroll")
    layer.setProperty("lastActivity", "stroll")
    call(layer, "chooseActivity")
    assert layer.property("activity") not in ("stroll", "perch")


def test_hidden_minimised_and_motion_off_freeze_the_butterfly(show):
    view, layer = show()
    window = view.window()
    call(layer, "startButterfly")
    advance(layer, 100)
    names = ("activityRemaining", "butterflyX", "butterflyY")

    def state():
        return tuple(layer.property(name) for name in names)

    for hide in (window.hide, window.showMinimized):
        hide()
        before = state()
        advance(layer, 500)
        assert before == state()
        if hide == window.hide:
            window.show()
    window.showNormal()
    layer.setProperty("motionEnabled", False)
    state = layer.property("activityRemaining"), layer.property("butterflyX")
    advance(layer, 500)
    assert state == (layer.property("activityRemaining"), layer.property("butterflyX"))


def test_scrolling_keeps_her_on_the_card_and_clear_of_text(show):
    view, layer = show(0.9, 0.1, 0.0, 0.0, 0.9)
    card = layer.property("card")
    before = card.mapToItem(layer, QPointF(0, 0)).y()
    view.setProperty("contentY", 100)
    QApplication.processEvents()
    assert card.mapToItem(layer, QPointF(0, 0)).y() == pytest.approx(before)
    assert layer.property("foxY") == pytest.approx(before - 77 * 0.8)
    assert_kitsune_is_clear(view, layer)


@pytest.mark.parametrize("activity", ["perch", "yawn", "guard", "nap"])
def test_she_makes_room_when_only_the_content_under_her_changes(show, activity):
    view, layer = show(0.1)
    set_owner(layer, activity == "guard")
    advance(layer, 5000 if activity == "guard" else 0)
    if activity == "nap":
        call(layer, "startNap")
    layer.setProperty("activity", activity)
    layer.setProperty("activityRemaining", 1250 if activity == "yawn" else 20000)
    layer.setProperty("perchRemaining", 20000)
    for covered in (False, True):
        place = layer.property("foxX")
        if covered:
            row = show_bottom_row(view, 0, 60)
            row.setPosition(row.parentItem().mapFromItem(layer, layer.property("tailBox").center()))
        advance(layer, 2000)
        assert (layer.property("foxX") != place) == covered
    assert_kitsune_is_clear(view, layer)


def set_owner(layer, needed):
    layer.setProperty("needsOwner", needed)
    QApplication.processEvents()


def reach_sentinel(view, layer):
    for _ in range(100):
        if layer.property("activity") == "guard":
            return
        assert_kitsune_is_clear(view, layer)
        advance(layer, 50)
    assert layer.property("activity") == "guard"


@pytest.mark.parametrize("antic", ["stroll", "perch", "yawn", "butterfly", "nap", "stretch"])
def test_owner_signal_preempts_antics_holds_and_returns_to_roaming(show, antic):
    random_values = (0.9, 0.9, 0.9) if antic in ("perch", "yawn") else (0.1, 0.1, 0.9)
    view, layer = show(*random_values)
    if antic in ("perch", "yawn"):
        assert core.QMetaObject.invokeMethod(
            layer, "startPerch", Q_ARG("QVariant", None), Q_ARG("QVariant", False)
        )
        QApplication.processEvents()
        if antic == "yawn" and layer.property("activity") == "perch":
            call(layer, "startYawn")
    elif antic == "butterfly":
        call(layer, "startButterfly")
    elif antic in ("nap", "stretch"):
        call(layer, "startNap")
        if antic == "stretch":
            layer.setProperty("activityRemaining", 1)
            advance(layer, 1)
    assert layer.property("activity") == antic

    set_owner(layer, True)
    reach_sentinel(view, layer)
    assert layer.property("card").objectName() == "reviewerCard"
    assert layer.property("foxPose") == "perch"
    assert len(layer.findChildren(QObject, "homeKitsune")) == 1
    assert_kitsune_is_clear(view, layer)
    position = layer.property("foxX"), layer.property("foxY")
    advance(layer, 60000)
    assert layer.property("activity") == "guard"
    assert position == (layer.property("foxX"), layer.property("foxY"))

    set_owner(layer, False)
    assert layer.property("activity") not in ("guard", "urgentRun", "returnRun", "gapJump")
    advance(layer, 100)
    assert layer.property("activity") != "guard"


def test_shared_clock_drives_the_gait_phase(show):
    _, layer = show(0.1, 0.1, 0.9)
    fox = layer.findChild(QObject, "homeKitsune")
    assert fox.property("externalClock") is True
    advance(layer, 420)
    assert fox.property("phase") == pytest.approx(0.5)


def test_clock_runs_at_40_ms_and_guards_at_100_ms_without_stride_skips(show):
    view, layer = show(0.1, 0.1, 0.9)
    clock = layer.findChild(QObject, "kitsuneClock")
    set_owner(layer, True)
    assert layer.property("activity") == "urgentRun"
    assert clock.property("interval") == 40
    reach_sentinel(view, layer)
    assert layer.property("activity") == "guard"
    assert clock.property("interval") == 100
    assert 840 % 40 == 0 and 400 % 40 == 0


def test_activity_return_remembers_the_card_entry(show):
    _, layer = show(0.1, 0.1, 0.9)
    entry = layer.property("foxX"), layer.property("foxY")
    call(layer, "startNap")
    activity_return = layer.property("activityReturn")
    assert activity_return.property("x").toNumber() == entry[0]
    assert activity_return.property("y").toNumber() == entry[1]


def test_urgent_gap_jump_keeps_running_speed_and_rises_28_pixels(show):
    view, layer = show(0.1, 0.1, 0.9)
    set_owner(layer, True)
    saw_run = False
    for _ in range(100):
        saw_run |= layer.property("activity") == "urgentRun"
        if layer.property("activity") == "gapJump":
            break
        advance(layer, 50)
    assert saw_run and layer.property("activity") == "gapJump"
    start = layer.property("urgentStart").toVariant()
    end = layer.property("urgentEnd").toVariant()
    duration = layer.property("urgentDuration")
    halfway = duration // 2
    advance(layer, halfway - layer.property("urgentElapsed"), step=10)
    progress = halfway / duration
    assert layer.property("foxX") == pytest.approx(
        start["x"] + (end["x"] - start["x"]) * progress, abs=0.01
    )
    assert layer.property("foxY") == pytest.approx(
        start["y"] + (end["y"] - start["y"]) * progress - 28 * math.sin(math.pi * progress),
        abs=0.01,
    )
    assert_kitsune_is_clear(view, layer)
    reach_sentinel(view, layer)


@pytest.mark.parametrize("phase", [Phase.ready_to_merge, Phase.blocked])
def test_home_ready_and_blocked_states_drive_the_sentinel(phase):
    store = HomeFakeStore([home_record(56, phase)])
    application, engine, window, *_ = load_main_window(home_store=store)
    window.findChild(QObject, "foxPetButton").click()
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    application.processEvents()
    assert layer.property("needsOwner") is True
    # Her tail ends above the card's button, so that no font's width can take her place away.
    if phase is Phase.ready_to_merge:
        card = window.findChild(QObject, "reviewerCard")
        button = card.findChild(QObject, "roleCardPrimary")
        below = (layer.property("hangingRoom").bottom() - 77) * layer.property("foxScale")
        assert below < button.mapToItem(card, QPointF()).y()
    reach_sentinel(window, layer)

    store.active.clear()
    window._home_view_model.refreshStore()
    application.processEvents()
    assert layer.property("needsOwner") is False
    assert layer.property("activity") != "guard"
    engine.deleteLater()


def test_without_motion_her_tail_gives_way_to_a_longer_header():
    store = HomeFakeStore([home_record(56, Phase.ready_to_merge)])
    application, engine, window, settings, _ = load_main_window(home_store=store)
    settings.set_motion_preference("reduced")
    window.findChild(QObject, "foxPetButton").click()
    window.resize(900, 680)
    store.active.append(home_record(57, Phase.awaiting_verdict))
    live_steps.begin_run("reviewer", "review", "opencode-go/step-5", "repo", 57, "A title")
    try:
        window._home_view_model.refreshStore()
        QTest.qWait(50)
    finally:
        live_steps.end("reviewer")
    layer = find_control(window, "kitsuneLayer")
    name = window.findChild(QObject, "reviewerCard").findChild(QObject, "roleCardName")
    assert name.property("text") == "Reviewer · 1 needs you, 1 working"
    words = name.mapRectToItem(layer, QRectF(0, 0, name.property("contentWidth"), name.height()))
    assert layer.property("activity") == "guard"
    assert not layer.property("tailBox").intersects(words)
    engine.deleteLater()


def prepare_climb(show, direction="down"):
    view, layer = show(0.9, 0.1, 0.0, 0.0, 0.9)
    show_bottom_row(view, 80, 400)
    view.findChild(QObject, "activityPanel").setProperty("y", 285)
    rows = (("builderText", 60, 120), ("activityText", 8, 120), ("activityBottomRow", 91, 400))
    for name, y, width in rows:
        text = view.findChild(QObject, name)
        for key, value in {"y": y, "width": width, "height": 16}.items():
            text.setProperty(key, value)
        text.setProperty("horizontalAlignment", core.Qt.AlignmentFlag.AlignRight)  # its whole width
    view.findChild(QObject, "statusMarkDot").setProperty("visible", False)
    view.findChild(QObject, "headline").setProperty("y", 20)
    QApplication.processEvents()
    down = direction == "down"
    layer.setProperty("activity", "perch" if down else "nap")
    layer.setProperty("card", view.findChild(QObject, "builderCard") if down else None)
    layer.setProperty("foxX", 180)
    call(layer, "startClimb")
    assert layer.property("activity") == "climb"
    return view, layer


def step_data(layer):
    value = layer.property("routeStep")
    return value.toVariant() if hasattr(value, "toVariant") else value


@pytest.mark.parametrize(("direction", "arc"), [("down", 9), ("up", 15)])
def test_climb_hops_have_fixed_timing_arc_and_text_contact(show, direction, arc):
    _, layer = prepare_climb(show, direction)
    step = step_data(layer)
    start_y = layer.property("foxY")
    assert layer.findChild(QObject, "homeKitsune").property("effectivePose") == "trot"
    advance(layer, 165, step=15)
    halfway = (start_y + step["y"] - 77 * 0.8) / 2
    assert layer.property("foxY") == pytest.approx(halfway - arc, abs=0.01)
    advance(layer, 165, step=15)
    assert layer.property("foxY") + 77 * 0.8 == pytest.approx(step["y"], abs=4)
    advance(layer, 110, step=1)
    assert layer.property("routeIndex") == 1


@pytest.mark.parametrize("change", ["hide", "scroll"])
def test_disappearing_climb_line_starts_one_escape_jump(show, change):
    view, layer = prepare_climb(show)
    line = view.findChild(QObject, step_data(layer)["lineId"])
    if change == "hide":
        line.setProperty("visible", False)
        advance(layer, 1)
    else:
        view.setProperty("contentY", 100)
    QApplication.processEvents()
    assert layer.property("activity") == "climbEscape"
    assert layer.property("foxPose") == "jump"
    start, end = layer.property("foxY"), layer.property("escapeTarget").toVariant()["y"]
    advance(layer, 180, step=20)
    assert layer.property("foxY") == pytest.approx((start + end) / 2 - 28)  # halfway, in an arc
    advance(layer, 180, step=20)
    assert layer.property("activity") != "climbEscape"
    advance(layer, 1640, step=20)
    assert layer.property("activity") not in ("climb", "climbEscape")
    assert_kitsune_is_clear(view, layer)


def test_landing_dips_only_its_text_drawing_and_rebounds(show):
    view, layer = prepare_climb(show)
    line = view.findChild(QObject, step_data(layer)["lineId"])
    neighbours = [view.findChild(QObject, name) for name in ("reviewerText", "activityText")]
    geometry = [(i.x(), i.y(), i.width(), i.height()) for i in [line, *neighbours]]
    advance(layer, 330, step=10)
    assert line.property("kitsuneDip") == 0
    advance(layer, 80, step=10)
    assert line.property("kitsuneDip") == pytest.approx(3)
    assert all(item.property("kitsuneDip") == 0 for item in neighbours)
    assert [(i.x(), i.y(), i.width(), i.height()) for i in [line, *neighbours]] == geometry
    advance(layer, 620, step=20)
    assert line.property("kitsuneDip") == pytest.approx(0)


@pytest.mark.parametrize("direction", ["down", "up"])
def test_a_whole_climb_covers_no_line_for_longer_than_half_a_second(show, direction):
    view, layer = prepare_climb(show, direction)
    lines = ["builderText", "activityText", "activityBottomRow"]
    names = ["headline", "reviewerText", *lines]
    texts = [view.findChild(QObject, name) for name in names]
    covered, longest, landed = dict.fromkeys(names, 0), 0, []
    while layer.property("activity") == "climb":
        step = step_data(layer)
        if step["contacted"] and step["lineId"] not in landed:
            landed.append(step["lineId"])
            line, foot = view.findChild(QObject, landed[-1]), layer.property("foxX")
            left = line.mapToItem(layer, QPointF(0, 0)).x()
            assert left <= foot + 17 * 0.8 and foot + 79 * 0.8 <= left + line.width()  # all paws
        x, y = layer.property("foxX") - layer.property("bodyInset"), layer.property("foxY")
        body = QRectF(x, y, layer.property("bodyWidth"), layer.property("footOffset"))
        for name, text in zip(names, texts, strict=True):
            box = QRectF(text.mapToItem(layer, QPointF(0, 0)), QSizeF(text.width(), text.height()))
            covered[name] = covered[name] + 10 if body.intersects(box) else 0
            longest = max(longest, covered[name])
        advance(layer, 10, step=10)
    assert landed == (lines if direction == "down" else lines[::-1])
    assert 0 < longest <= 500


def test_climb_cooldown_has_an_exact_sixty_second_boundary(show):
    view, layer = prepare_climb(show)
    first_start = layer.property("lastClimbAt")
    layer.setProperty("activity", "perch")
    layer.setProperty("card", layer.property("builderCard"))
    layer.setProperty("perchRemaining", 1000000)
    layer.setProperty("now", first_start + 59999)
    call(layer, "startClimb")
    assert layer.property("activity") == "perch"
    layer.setProperty("now", first_start + 60000)
    view.findChild(QObject, "builderCard").setProperty("clip", True)
    view.findChild(QObject, "builderText").setProperty("y", 80)  # cut off: the card ends at 90
    call(layer, "startClimb")
    assert layer.property("activity") == "perch"  # no whole line within reach
    view.findChild(QObject, "builderText").setProperty("y", 60)
    call(layer, "startClimb")
    assert layer.property("activity") == "climb"


@pytest.mark.parametrize("inactive", ["hidden", "minimised", "motion"])
def test_inactive_owner_signal_is_a_static_sentinel_without_clocks(show, inactive):
    view, layer = show(0.1, 0.1, 0.9)
    window = view.window()
    if inactive == "hidden":
        window.hide()
    elif inactive == "minimised":
        window.showMinimized()
    else:
        layer.setProperty("motionEnabled", False)
    set_owner(layer, True)
    fox = layer.findChild(QObject, "homeKitsune")
    clock = layer.findChild(QObject, "kitsuneClock")
    assert layer.property("activity") == "guard"
    assert layer.property("foxPose") == "perch"
    assert layer.property("canAnimate") is False
    assert clock is not None and clock.property("running") is False
    assert fox.property("animating") is False
    assert fox.findChild(QObject, "kitsuneBlink").property("running") is False
    assert fox.findChild(QObject, "kitsuneEarFlick").property("running") is False
    state = fox.property("phase"), layer.property("foxX"), layer.property("foxY")
    advance(layer, 500)
    assert state == (fox.property("phase"), layer.property("foxX"), layer.property("foxY"))
