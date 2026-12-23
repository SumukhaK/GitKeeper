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
