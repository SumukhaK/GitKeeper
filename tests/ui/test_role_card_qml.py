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
STOPPED = EMPTY | dict(
    seal="SD",
    repository="setu-desktop",
    number=58,
    headline="The build of #58 stopped",
    line="Every build model ran out of time",
    edge="problem",
    primary="Start builder",
    secondary="Details",
    queue="Queue · 7",
)
IDLE = EMPTY | dict(model="step-5", headline="No open PRs", line="Reviews start when CI passes")
HEIGHT = 150  # the header, two rows, the line between them and the space around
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

    def load(role="Builder", card=BUILDING, width=600, second=None, **properties):
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        values = {"roleName": role, "rows": [card, second or {}], "repositories": REPOSITORIES}
        if role == "Builder":  # What Home does: a build starts from the card's header.
            values["start"] = card["primary"]
        view.setInitialProperties(values | properties)
        view.setSource(QUrl.fromLocalFile(str(CARD)))
        assert not view.errors()
        view.resize(width, HEIGHT)
        view.show()
        application.processEvents()
        return view, view.rootObject()

    yield load
    for view in views:
        view.close()
        view.deleteLater()


def part(root, name, row=None):
    within = root.findChild(QObject, f"roleCardRow{row}") if row else root
    return within.findChild(QObject, f"roleCard{name}")


def right_edge(root, name):
    item = part(root, name)
    return item.mapToItem(root, QPoint(0, 0)).x() + item.property("width")


def shown(root, *names):
    return [name for name in names if part(root, name).property("visible")]


@pytest.mark.parametrize("sample", SAMPLES)
def test_each_part_shows_only_when_its_text_is_set(show, sample):
    role, card = SAMPLES[sample]
    _, root = show(role, card)
    button = "Start" if role == "Builder" else "Primary"
    for name, key in (
        (button, "primary"),
        ("Secondary", "secondary"),
        ("Queue", "queue"),
        ("Timer", "timer"),
    ):
        assert part(root, name).property("text") == card[key]
        assert part(root, name).property("visible") is bool(card[key])
    assert part(root, "Name").property("text") == role
    assert part(root, "Chip").property("visible") is bool(card["model"])
    assert part(root, "Seal").property("visible") is (card["number"] > 0)
    assert part(root, "Headline").property("text") == card["headline"]
    note = [card["modelNote"]] if card["modelNote"] else []
    assert part(root, "Line").property("text") == " · ".join([*note, card["line"]])
    assert root.property("implicitHeight") == HEIGHT
    assert part(root, "Model").property("truncated") is False
    for names in (("Start", "Queue"), ("Timer", "Secondary", "Primary")):
        if seen := shown(root, *names):
            assert right_edge(root, seen[-1]) == pytest.approx(600 - 16, abs=1)


def rgba(color):
    return QColor(color).getRgb()


@pytest.mark.parametrize(
    ("edge", "state", "border", "dot"),
    [
        ("working", "building", "#4C5C40", None),
        ("needsYou", "ready", "#E4633F", "#E4633F"),
        ("ready", "ready", "#2ED573", "#2ED573"),
        ("problem", "blocked", "#2A2927", "#EC7B70"),
        ("none", "waiting", "#2A2927", "#D2AE5B"),
        ("none", "waitingCi", "#2A2927", "#D2AE5B"),
        ("none", "resting", "#2A2927", "#D2AE5B"),
        ("none", "idle", "#2A2927", "#6A665E"),
    ],
)
def test_the_edge_and_the_mark_follow_the_state(show, edge, state, border, dot):
    _, root = show(card=BUILDING | {"edge": edge, "state": state})
    assert part(root, "Edge").property("edgeWidth") == (0 if edge in ("none", "problem") else 1)
    assert rgba(part(root, "Edge").property("edge")) == rgba(border)
    assert part(root, "Ring").property("visible") is (dot is None)
    assert part(root, "Dot").property("visible") is (dot is not None)
    if dot:
        mark = part(root, "Dot")
        assert rgba(QQmlProperty(mark, "border.color").read()) == rgba(dot)
        # Filled only when the owner should act.
        assert (mark.property("color").alpha() > 0) is (edge != "none")
    assert rgba(part(root, "Edge").property("color")) == rgba("#1A1B1E")
    assert rgba(part(root, "Chip").property("color")) == rgba("#0FFFFFFF")
    face = "#E4633F" if edge in ("needsYou", "ready") else "#ECE7DC"
    assert rgba(part(root, "Primary").property("fill")) == rgba(face)


def test_a_ready_card_is_green_with_an_orange_button(show):
    _, root = show("Reviewer", MERGE)
    assert rgba(part(root, "Edge").property("edge")) == rgba("#2ED573")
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
    job = f"Builder, hy4, {BUILDING['headline']}, {BUILDING['line']}"
    for item, name in ((root, "Builder"), (part(root, "Row1"), job)):
        group = QAccessible.queryAccessibleInterface(item)
        assert (group.role(), group.text(QAccessible.Text.Name)) == (QAccessible.Grouping, name)
    _, stopped = show(card=EMPTY | {"headline": "Models back at 22:40", "line": ""})
    assert part(stopped, "Row1").property("accessibleLabel") == "Builder, Models back at 22:40"
    _, ready = show(card=NEXT_UP)
    for button, text in (("Start", "Start builder"), ("Queue", "Queue · 7")):
        face = QAccessible.queryAccessibleInterface(part(ready, button))
        assert face.text(QAccessible.Text.Name) == text


def test_tab_goes_from_the_buttons_to_each_row_with_a_job(show):
    view, root = show(card=NEXT_UP, second=MERGE)
    clicks = []
    root.startClicked.connect(lambda: clicks.append("start"))
    root.queueClicked.connect(lambda: clicks.append("queue"))
    root.primaryClicked.connect(lambda job: clicks.append(job["number"]))
    for name, row in (("Start", None), ("Queue", None), ("Row1", None), ("Row2", None)):
        QTest.keyClick(view, Qt.Key.Key_Tab)
        assert part(root, name, row).property("activeFocus") is True
        QTest.keyClick(view, Qt.Key.Key_Space)
    QTest.keyClick(view, Qt.Key.Key_Tab)
    assert part(root, "Primary", 2).property("activeFocus") is True
    QTest.keyClick(view, Qt.Key.Key_Space)
    assert clicks == ["start", "queue", 606]


def test_an_empty_row_is_no_stop_and_no_group(show):
    _, root = show("Reviewer", IDLE)
    for row, used in (("Row1", True), ("Row2", False)):
        item = part(root, row)
        assert item.property("activeFocusOnTab") is used
        assert bool(item.property("accessibleLabel")) is used


def test_the_then_line_opens_with_a_click_or_enter_and_other_lines_do_not(show):
    for then, count in (("Then gitkeeper #521", 2), ("", 0)):
        view, root = show(card=NEXT_UP | {"thenLine": then})
        clicks = []
        root.queueClicked.connect(lambda seen=clicks: seen.append(1))
        line = part(root, "Line")
        QTest.mouseClick(view, Qt.LeftButton, pos=line.mapToScene(QPointF(5, 5)).toPoint())
        part(root, "Row1").forceActiveFocus()
        QTest.keyClick(view, Qt.Key.Key_Tab)
        assert line.property("activeFocus") is bool(then)
        if then:
            QTest.keyClick(view, Qt.Key.Key_Return)
            root.setProperty(
                "rows", [BUILDING, {}]
            )  # the build starts; the line is no link any more
            QTest.keyClick(view, Qt.Key.Key_Return)
        assert len(clicks) == count


def test_a_stopped_build_can_be_read_with_all_three_buttons(show):
    """423 px is a card in the normal window."""
    _, root = show(card=STOPPED, width=423)
    assert shown(root, "Start", "Queue", "Secondary", "Primary") == ["Start", "Queue", "Secondary"]
    assert part(root, "Headline").property("truncated") is False


@pytest.mark.parametrize("width", [423, 340])
@pytest.mark.parametrize("sample", [STOPPED, NEXT_UP, MERGE])
def test_long_texts_give_way_to_the_buttons(show, sample, width):
    long = {"headline": "Next up #306 · " + "long title " * 20, "model": "deepseek-v4.1-flash" * 2}
    role = "Reviewer" if sample is MERGE else "Builder"
    _, root = show(role, sample | long, width=width)
    assert part(root, "Headline").property("truncated") is True
    assert part(root, "Chip").property("width") <= 150
    for name in shown(root, "Start", "Queue", "Secondary", "Primary"):
        button = part(root, name)
        assert button.property("width") >= button.property("implicitWidth")
        assert right_edge(root, name) <= width - 16 + 1
        assert button.property("height") == 32


STUCK = BUILDING | dict(edge="problem", state="stuck", number=606, line="No sign of life for 5 min")
READY = MERGE | dict(state="ready")


@pytest.mark.parametrize(
    ("rows", "border", "marked"),
    [
        ((BUILDING, STUCK), "#4C5C40", [False, True]),
        ((STUCK, BUILDING), "#4C5C40", [True, False]),
        ((STUCK, STUCK), "#2A2927", [True, True]),
        ((READY, STUCK), "#2ED573", [False, True]),
        ((BUILDING, READY), "#2ED573", [False, False]),
        ((BUILDING | {"edge": "needsYou"}, READY), "#E4633F", [False, False]),
    ],
)
def test_a_problem_marks_its_own_row_and_never_the_card(show, rows, border, marked):
    _, root = show("Reviewer", rows[0], second=rows[1])
    bars = [part(root, f"Row{n}").findChild(QObject, "roleRowBar") for n in (1, 2)]
    assert [bar.property("visible") for bar in bars] == marked
    assert [part(root, "Alert", n).property("visible") for n in (1, 2)] == marked
    assert rgba(part(root, "Edge").property("edge")) == rgba(border)


@pytest.mark.parametrize("width", [600, 340])
def test_the_height_never_changes(show, width):
    for card in (EMPTY, BUILDING, STOPPED, READY):
        for second in ({}, STUCK, READY):
            _, root = show(card=card, second=second, width=width)
            assert root.property("implicitHeight") == HEIGHT
            assert [part(root, f"Row{n}").y() for n in (1, 2)] == [34, 34 + 48 + 1]


def test_the_header_shows_the_summary_and_gives_way_to_the_buttons(show):
    """French has the longest header with both buttons. In Windows' narrower font it fits in 423."""
    french = {"primary": "Démarrer le builder", "queue": "File · 7"}
    summary = "1 arrêté, 1 en cours"
    _, root = show("Constructeurs", STOPPED | french, 380, start=french["primary"], summary=summary)
    name = part(root, "Name")
    assert name.property("text") == f"Constructeurs · {summary}"
    assert name.property("truncated") is True
    assert right_edge(root, "Name") <= right_edge(root, "Start") - part(root, "Start").width()
    assert right_edge(root, "Queue") == pytest.approx(380 - 16, abs=1)
    for button in ("Start", "Queue"):
        assert part(root, button).property("width") >= part(root, button).property("implicitWidth")
    spoken = QAccessible.queryAccessibleInterface(root).text(QAccessible.Text.Name)
    assert spoken == f"Constructeurs, {summary}"
