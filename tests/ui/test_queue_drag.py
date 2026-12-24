"""Dragging a task or a repository on the Queue page with a real pointer."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from tests.ui.test_qml_accessibility import find_control
from tests.ui.test_queue_page import focused, open_window, visible  # noqa: F401 - the fixture
from tests.ui.test_queue_reorder import KEY, opened, press, toast  # noqa: F401
from tests.ui.test_queue_viewmodel import A, B, numbers, queue, saved, task  # noqa: F401

ROWS = {1: f"queueRow{A}#1", 2: f"queueRow{B}#2", 3: f"queueRow{A}#3", 4: f"queueRow{B}#4"}


def center(window, name):
    item = find_control(window, name)
    return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()


def pull(window, grip, to):
    """Press on a grip and move to a point, without letting go."""
    start = center(window, grip)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 6):
        QTest.mouseMove(window, start + (to - start) * step / 5)
        QTest.qWait(5)


def let_go(window, at):
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at)
    QTest.qWait(20)


@pytest.mark.parametrize(
    "number, onto, order, line_below",
    [(4, 1, [4, 1, 2, 3], False), (1, 3, [2, 3, 1, 4], True)],
)
def test_a_dragged_task_takes_the_place_it_is_dropped_on(opened, number, onto, order, line_below):  # noqa: F811
    model, window = opened
    target, at = find_control(window, ROWS[onto]), center(window, ROWS[onto])
    pull(window, ROWS[number].replace("Row", "Grip"), at)
    line = find_control(window, "queueDropLine")
    top = target.mapToScene(QPointF(0, 0)).y()
    assert line.isVisible() and line.height() == 2
    assert line.mapToScene(QPointF(0, 0)).y() == (top + target.height() - 2 if line_below else top)
    assert find_control(window, ROWS[number]).parentItem().opacity() == pytest.approx(0.35)
    assert numbers(model) == [1, 2, 3, 4]

    let_go(window, at)
    assert (numbers(model), focused(window)) == (order, ROWS[number])
    assert toast(window).startswith("Moved ")
    assert not visible(window, "queueDropLine")


def test_a_drop_below_the_last_row_is_the_end(opened):  # noqa: F811
    model, window = opened
    at = center(window, ROWS[4]) + QPoint(0, 60)
    pull(window, f"queueGrip{A}#1", at)
    let_go(window, at)
    assert numbers(model) == [2, 3, 4, 1]


@pytest.mark.parametrize("where", ["outside", "another repository"])
def test_a_drop_in_the_wrong_place_changes_and_saves_nothing(opened, queue, where):  # noqa: F811
    model, window = opened
    if where == "outside":
        at = center(window, "queueArrange")
    else:
        find_control(window, "queueMode_grouped").click()
        QTest.qWait(20)
        at = center(window, ROWS[2])
    before, order = saved(queue), numbers(model)
    pull(window, f"queueGrip{A}#1", at)
    assert not visible(window, "queueDropLine")
    let_go(window, at)
    assert (numbers(model), saved(queue), toast(window)) == (order, before, "")
    assert find_control(window, ROWS[1]).parentItem().opacity() == 1


def test_by_repository_a_row_moves_in_its_group_and_a_header_moves_the_group(opened):  # noqa: F811
    model, window = opened
    find_control(window, "queueMode_grouped").click()
    QTest.qWait(20)
    at = center(window, ROWS[1])
    pull(window, f"queueGrip{A}#3", at)
    let_go(window, at)
    assert numbers(model) == [3, 1, 2, 4]

    at = center(window, ROWS[4])
    pull(window, f"queueGrip{A}", at)
    assert visible(window, "queueDropLine")
    let_go(window, at)
    assert numbers(model) == [2, 4, 3, 1]


def test_a_drag_goes_on_when_only_the_notice_changes_and_puts_down_a_held_task(opened):  # noqa: F811
    model, window = opened
    press(window, KEY.Key_Space)
    at = center(window, ROWS[1])
    pull(window, f"queueGrip{B}#4", at)
    model.changed.emit()  # what a finished save does
    let_go(window, at)
    assert numbers(model) == [4, 1, 2, 3]
    assert not find_control(window, ROWS[1]).property("held")


def test_new_rows_and_leaving_the_page_end_a_drag(opened, queue):  # noqa: F811
    model, window = opened
    at = center(window, ROWS[1])
    pull(window, f"queueGrip{B}#4", at)
    queue.github.tasks[A].append(task(A, 7, 23))
    model.refresh()
    let_go(window, at)
    assert numbers(model) == [1, 2, 3, 4, 7]

    pull(window, f"queueGrip{B}#4", at)
    press(window, KEY.Key_Escape)
    let_go(window, at)
    assert numbers(model) == [1, 2, 3, 4, 7]


@pytest.fixture
def long_queue(queue, open_window):  # noqa: F811
    """Forty tasks, half of them in each repository, in the grouped order."""
    queue.github.tasks = {
        name: [task(name, number, 1) for number in range(first, first + 20)]
        for name, first in ((A, 1), (B, 21))
    }
    model = queue.make()
    window = open_window(model)
    find_control(window, "queueMode_grouped").click()
    QTest.qWait(20)
    return model, window, find_control(window, "queueList")


def edge(rows, side, inside=6):
    """A point of the list that many pixels from its top or bottom edge."""
    y = inside if side == "top" else rows.height() - inside
    return rows.mapToScene(QPointF(rows.width() / 2, y)).toPoint()


def scroll_to(rows, end):
    rows.setProperty("currentIndex", 39 if end == "bottom" else 0)
    QTest.qWait(20)


def wait_until(ready):
    for _ in range(300):
        if ready():
            return
        QTest.qWait(10)
    raise AssertionError("it never happened")


def to_the_end(rows, side):
    """How far the list still is from its first or its last row."""
    end = rows.property("originY")
    if side == "bottom":
        end += rows.property("contentHeight") - rows.property("footerItem").height()
        end -= rows.height()
    return abs(rows.property("contentY") - end)


def line_is_under(window, rows, at):
    """Whether the drop line belongs to the row that is under the pointer now."""
    line = find_control(window, "queueDropLine")
    y = rows.property("contentY") + rows.mapFromScene(QPointF(at)).y()
    return line.isVisible() and abs(line.y() - y) <= 110  # a row, and a header above it


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize(("start", "side", "first"), [("bottom", "top", 40), ("top", "bottom", 1)])
def test_a_task_held_at_an_edge_scrolls_the_list(long_queue, mixed, start, side, first):
    model, window, rows = long_queue
    if mixed:
        find_control(window, "queueMode_mixed").click()
    scroll_to(rows, start)
    order, at, y = numbers(model), edge(rows, side), rows.property("contentY")
    name = A if first == 1 else B

    pull(window, f"queueGrip{name}#{first}", at)
    wait_until(lambda: abs(rows.property("contentY") - y) > 300)  # the pointer is still
    assert line_is_under(window, rows, at)
    wait_until(lambda: to_the_end(rows, side) < 1)
    QTest.qWait(50)
    assert to_the_end(rows, side) < 1

    if mixed:
        let_go(window, at)
        moved = [n for n in order if n != first]
        assert numbers(model) == ([first, *moved] if side == "top" else [*moved, first])
        press(window, KEY.Key_Z, modifiers=Qt.ControlModifier)
        assert numbers(model) == order
    else:  # the end of the list is in the other repository, where the task can't go
        assert not visible(window, "queueDropLine")
        let_go(window, at)
        assert numbers(model) == order


@pytest.mark.parametrize(
    ("repository", "start", "side"), [(B, "header", "top"), (A, "top", "bottom")]
)
def test_a_repository_held_at_an_edge_scrolls_the_list(long_queue, repository, start, side):
    model, window, rows = long_queue
    if start == "header":  # bring the second repository's header into view
        rows.setProperty("currentIndex", 20)
        rows.setProperty("contentY", 20 * 60 - 60)
        QTest.qWait(20)
    y, at = rows.property("contentY"), edge(rows, side)
    pull(window, f"queueGrip{repository}", at)
    wait_until(lambda: abs(rows.property("contentY") - y) > 900)
    let_go(window, at)
    assert numbers(model) == [*range(21, 41), *range(1, 21)]
    press(window, KEY.Key_Z, modifiers=Qt.ControlModifier)
    assert numbers(model) == list(range(1, 41))


def test_the_list_scrolls_faster_closer_to_the_edge(long_queue):
    _, window, rows = long_queue
    travelled = []
    for inside in (35, 2):
        scroll_to(rows, "top")
        rows.setProperty("contentY", 0)
        at = edge(rows, "bottom", inside)
        pull(window, f"queueGrip{A}#1", at)
        before = rows.property("contentY")
        QTest.qWait(200)
        travelled.append(rows.property("contentY") - before)
        let_go(window, edge(rows, "bottom", -30))
    assert 0 < travelled[0] * 2 < travelled[1]


@pytest.mark.parametrize("how", ["middle", "outside", "let go", "cancel"])
def test_the_list_stops_scrolling(long_queue, how):
    _, window, rows = long_queue
    at = edge(rows, "bottom")
    pull(window, f"queueGrip{A}#1", at)
    wait_until(lambda: rows.property("contentY") > 100)
    if how == "middle":
        QTest.mouseMove(window, edge(rows, "bottom", 100))
    elif how == "outside":
        QTest.mouseMove(window, edge(rows, "bottom", -10))
    elif how == "let go":
        let_go(window, at)
    else:
        rows.parentItem().setProperty("drag", None)
    QTest.qWait(40)
    y = rows.property("contentY")
    QTest.qWait(80)
    assert rows.property("contentY") == y
    let_go(window, at)
