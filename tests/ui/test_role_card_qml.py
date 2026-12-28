"""RoleCard.qml on its own, drawn from sample maps."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QAccessible, QColor
from PySide6.QtQml import QQmlProperty
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

CARD = Path(gitkeeper.ui.__file__).parent / "qml" / "RoleCard.qml"
REPOSITORIES = ["setu-desktop", "GitKeeper", "setu-mobile"]
EMPTY = dict(
    dict.fromkeys(("model", "modelNote", "seal", "repository", "timer"), ""),
    number=0,
    edge="none",
    primary="",
    secondary="",
    queue="",
)
BUILDING = EMPTY | dict(
    model="hy4",
    modelNote="took over from step-5",
    seal="SD",
    repository="setu-desktop",
    number=58,
    headline="Building #58 · Show a pairing QR code",
    line="Editing DevicesPage.tsx · 8 s ago",
    timer="6:12",
    edge="working",
)
NEXT_UP = EMPTY | dict(
    model="hy4",
    seal="SM",
    repository="setu-mobile",
    number=306,
    headline="Next up #306 · Connected desktops",
    line="On branch feature/306-connected-desktops",
    primary="Start builder",
    queue="Queue · 7",
)
MERGE = EMPTY | dict(
    model="step-5",
    seal="GK",
    repository="GitKeeper",
    number=606,
    headline="#606 is ready to merge",
    line="Clearer headline on Home · approved in round 1",
    edge="ready",
    primary="Review and merge",
)
IDLE = EMPTY | dict(model="step-5", headline="No open PRs", line="Reviews start when CI passes")
SAMPLES = {
    "building": ("Builder", BUILDING),
    "next up": ("Builder", NEXT_UP),
    "ready to merge": ("Reviewer", MERGE),
    "idle": ("Reviewer", IDLE),
}


@pytest.fixture
def show():
    application = QApplication.instance() or QApplication([])
    views = []

    def load(role="Builder", card=BUILDING, width=600, **properties):
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        values = {"roleName": role, "card": card, "repositories": REPOSITORIES}
        view.setInitialProperties(values | properties)
        view.setSource(QUrl.fromLocalFile(str(CARD)))
        assert not view.errors()
        view.resize(width, 90)
        view.show()
        application.processEvents()
        return view, view.rootObject()

    yield load
    for view in views:
        view.close()
        view.deleteLater()


def part(root, name):
    return root.findChild(QObject, f"roleCard{name}")


@pytest.mark.parametrize("sample", SAMPLES)
def test_each_part_shows_only_when_its_text_is_set(show, sample):
    role, card = SAMPLES[sample]
    _, root = show(role, card)
    for name, key in (
        ("Primary", "primary"),
        ("Secondary", "secondary"),
        ("Queue", "queue"),
        ("Timer", "timer"),
    ):
        assert part(root, name).property("text") == card[key]
        assert part(root, name).property("visible") is bool(card[key])
    assert part(root, "Chip").property("visible") is bool(card["model"])
    assert part(root, "Seal").property("visible") is (card["number"] > 0)
    assert part(root, "Headline").property("text") == card["headline"]
    assert part(root, "Line").property("text") == card["line"]
    assert root.property("implicitHeight") == 90
    assert part(root, "Model").property("truncated") is False
    last = [
        n for n in ("Timer", "Primary", "Secondary", "Queue") if part(root, n).property("visible")
    ]
    if last:
        end = part(root, last[-1])
        right = end.mapToItem(root, QPoint(0, 0)).x() + end.property("width")
        assert right == pytest.approx(600 - 16, abs=1)


def rgba(color):
    return QColor(color).getRgb()


@pytest.mark.parametrize(
    ("edge", "state", "border", "dot"),
    [
        ("working", "building", "#4C5C40", None),
        ("needsYou", "ready", "#E4633F", "#E4633F"),
        ("ready", "ready", "#2ED573", "#2ED573"),
        ("problem", "blocked", "#EC7B70", "#EC7B70"),
        ("none", "waiting", "#2A2927", "#D2AE5B"),
        ("none", "waitingCi", "#2A2927", "#D2AE5B"),
        ("none", "resting", "#2A2927", "#D2AE5B"),
        ("none", "idle", "#2A2927", "#6A665E"),
    ],
)
def test_the_edge_and_the_mark_follow_the_state(show, edge, state, border, dot):
    _, root = show(card=BUILDING | {"edge": edge, "state": state})
    drawn = [
        QQmlProperty(part(root, "Edge"), f"border.{name}").read() for name in ("color", "width")
    ]
    assert (rgba(drawn[0]), drawn[1]) == (rgba(border), 1)
    assert part(root, "Ring").property("visible") is (dot is None)
    assert part(root, "Dot").property("visible") is (dot is not None)
    if dot:
        mark = part(root, "Dot")
        assert rgba(QQmlProperty(mark, "border.color").read()) == rgba(dot)
        # Filled only when the owner should act.
        assert (mark.property("color").alpha() > 0) is (edge != "none")
    assert rgba(part(root, "Edge").property("color")) == rgba("#161615")
    assert rgba(part(root, "Chip").property("color")) == rgba("#262624")
    face = "#E4633F" if edge in ("needsYou", "ready") else "#ECE7DC"
    assert rgba(part(root, "Primary").property("fill")) == rgba(face)


def test_a_ready_card_is_green_with_an_orange_button(show):
    _, root = show("Reviewer", MERGE)
    assert rgba(QQmlProperty(part(root, "Edge"), "border.color").read()) == rgba("#2ED573")
    assert rgba(part(root, "Dot").property("color")) == rgba("#2ED573")
    assert part(root, "Dot").property("color").alpha() > 0
    assert rgba(part(root, "Primary").property("fill")) == rgba("#E4633F")


def test_the_ring_stands_still_with_reduced_motion(show):
    _, root = show()
    assert part(root, "Spin").property("running") is True
    _, still = show(motionEnabled=False)
    assert part(still, "Ring").property("visible") is True
    assert part(still, "Spin").property("running") is False


@pytest.mark.parametrize(
    ("place", "color"),
    [(0, "#8DA6DB"), (1, "#B3A5DC"), (2, "#78BFC0"), (3, "#E0A7B0"), (4, "#8DA6DB")],
)
def test_the_seal_colour_is_the_repositorys_place_in_settings(show, place, color):
    names = [f"repo-{n}" for n in range(5)]
    _, root = show(card=BUILDING | {"repository": names[place]}, repositories=names)
    assert rgba(part(root, "Seal").property("color")) == rgba(color)


def test_accessible_names_say_the_state_in_words(show):
    _, root = show()
    name = QAccessible.queryAccessibleInterface(root).text(QAccessible.Text.Name)
    assert name == (
        "Builder, hy4, Building #58 · Show a pairing QR code, Editing DevicesPage.tsx · 8 s ago"
    )
    _, stopped = show(card=EMPTY | {"headline": "Models back at 22:40", "line": ""})
    assert stopped.property("accessibleLabel") == "Builder, Models back at 22:40"
    _, ready = show(card=NEXT_UP)
    for button in ("Primary", "Queue"):
        face = QAccessible.queryAccessibleInterface(part(ready, button))
        assert face.text(QAccessible.Text.Name) == NEXT_UP[button.lower()]


def test_tab_goes_from_the_card_to_its_buttons_and_a_click_is_a_signal(show):
    view, root = show(card=NEXT_UP)
    clicks = []
    root.primaryClicked.connect(lambda: clicks.append("primary"))
    root.queueClicked.connect(lambda: clicks.append("queue"))
    root.forceActiveFocus()
    for button in ("Primary", "Queue"):
        QTest.keyClick(view, Qt.Key.Key_Tab)
        assert part(root, button).property("activeFocus") is True
        QTest.keyClick(view, Qt.Key.Key_Space)
    assert clicks == ["primary", "queue"]


def test_the_then_line_opens_with_a_click_or_enter_and_other_lines_do_not(show):
    for then, count in (("Then gitkeeper #521", 2), ("", 0)):
        view, root = show(card=NEXT_UP | {"thenLine": then})
        clicks = []
        root.queueClicked.connect(lambda seen=clicks: seen.append(1))
        line = part(root, "Line")
        QTest.mouseClick(view, Qt.LeftButton, pos=line.mapToScene(QPointF(5, 5)).toPoint())
        root.forceActiveFocus()
        QTest.keyClick(view, Qt.Key.Key_Tab)
        assert line.property("activeFocus") is bool(then)
        if then:
            QTest.keyClick(view, Qt.Key.Key_Return)
            root.setProperty("card", BUILDING)  # the build starts; the line is no link any more
            QTest.keyClick(view, Qt.Key.Key_Return)
        assert len(clicks) == count


@pytest.mark.parametrize("secondary", ["", "Details"])
def test_the_narrowest_card_keeps_its_buttons_inside(show, secondary):
    """Half of a 760 px window: long texts give way, and the buttons stack in two rows."""
    long = {"headline": "Next up #306 · " + "long title " * 20, "model": "deepseek-v4.1-flash" * 2}
    _, root = show(card=NEXT_UP | long | {"secondary": secondary}, width=350)
    assert part(root, "Headline").property("truncated") is True
    edges = []
    for name in ("Primary", "Queue", "Secondary") if secondary else ("Primary", "Queue"):
        button = part(root, name)
        corner = button.mapToItem(root, QPoint(0, 0))
        assert button.property("width") >= button.property("implicitWidth")
        assert corner.x() + button.property("width") <= root.property("width") - 16
        edges.append((corner.y(), corner.y() + button.property("height")))
    assert edges[1:] == edges[1:2] * (len(edges) - 1)
    assert edges[0][1] < edges[1][0] and edges[1][1] <= root.property("implicitHeight") - 11
