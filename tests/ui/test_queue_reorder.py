"""Reordering the Queue page from the keyboard and the menus."""

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

from tests.ui.test_qml_accessibility import find_control
from tests.ui.test_queue_page import (  # noqa: F401 - the fixture
    PAGES,
    focused,
    open_window,
    page,
    shown_rows,
)
from tests.ui.test_queue_viewmodel import A, B, numbers, queue, task  # noqa: F401

KEY, ALT, CTRL = Qt.Key, Qt.AltModifier, Qt.ControlModifier
A1, B2, A3, B4 = (f"queueRow{key}" for key in (f"{A}#1", f"{B}#2", f"{A}#3", f"{B}#4"))


@pytest.fixture
def opened(queue, open_window):  # noqa: F811
    model = queue.make()
    return model, open_window(model)


def press(window, *keys, modifiers=Qt.NoModifier):
    for key in keys:
        QTest.keyClick(window, key, modifiers)
    QTest.qWait(20)


def toast(window):
    return find_control(window, "queueToast").property("text")


@pytest.mark.parametrize(
    "start, key, order, place",
    [
        ([KEY.Key_Down], KEY.Key_Up, [2, 1, 3, 4], "beta #2 to 1 of 4"),
        ([], KEY.Key_Down, [2, 1, 3, 4], "alpha-app #1 to 2 of 4"),
        ([KEY.Key_End], KEY.Key_Home, [4, 1, 2, 3], "beta #4 to 1 of 4"),
        ([], KEY.Key_End, [2, 3, 4, 1], "alpha-app #1 to 4 of 4"),
    ],
)
def test_alt_and_a_key_move_the_task_and_focus_goes_with_it(opened, start, key, order, place):
    model, window = opened
    press(window, *start)
    row = focused(window)
    press(window, key, modifiers=ALT)
    assert numbers(model) == order
    assert focused(window) == row
    assert toast(window) == f"Moved {place}"
    assert find_control(window, "queueNotice").property("text") == "Saved"


def test_space_picks_up_and_drops_and_esc_puts_back(opened):
    model, window = opened
    press(window, KEY.Key_Space, KEY.Key_Down, KEY.Key_Down)
    assert find_control(window, A1).property("held")
    press(window, KEY.Key_Space, KEY.Key_Up)
    assert (numbers(model), focused(window)) == ([2, 3, 1, 4], A3)

    press(window, KEY.Key_Space, KEY.Key_End)
    assert numbers(model) == [2, 1, 4, 3]
    press(window, KEY.Key_Escape)
    assert (numbers(model), focused(window)) == ([2, 3, 1, 4], A3)
    assert page(window) == PAGES["queue"]
    press(window, KEY.Key_Escape)
    assert page(window) == PAGES["home"]


def test_ctrl_z_and_the_toast_undo(opened):
    model, window = opened
    press(window, KEY.Key_End, modifiers=ALT)
    press(window, KEY.Key_Z, modifiers=CTRL)
    assert (numbers(model), focused(window), toast(window)) == ([1, 2, 3, 4], A1, "")

    press(window, KEY.Key_Down, modifiers=ALT)
    assert window.findChild(QObject, "queueToastTimer").property("interval") == 4000
    find_control(window, "queueUndo").click()
    assert (numbers(model), focused(window), toast(window)) == ([1, 2, 3, 4], A1, "")


def test_undo_drops_a_task_that_is_picked_up(opened):
    model, window = opened
    press(window, KEY.Key_Down, modifiers=ALT)
    press(window, KEY.Key_Space)
    press(window, KEY.Key_Z, modifiers=CTRL)
    assert not find_control(window, A1).property("held")
    press(window, KEY.Key_Escape)
    assert (numbers(model), page(window)) == ([1, 2, 3, 4], PAGES["home"])


def test_undo_keeps_the_layout_that_was_chosen_since(opened):
    model, window = opened
    press(window, KEY.Key_End, modifiers=ALT)
    model.setMode("grouped")
    press(window, KEY.Key_Z, modifiers=CTRL)
    assert (model.mode, numbers(model)) == ("grouped", [1, 3, 2, 4])


def refresh_without(queue, model, number):  # noqa: F811
    queue.github.tasks[A] = [one for one in queue.github.tasks[A] if one.number != number]
    model.refresh()
    QTest.qWait(20)


@pytest.mark.parametrize("gone, row", [(1, A3), (3, B4)])
def test_a_refresh_keeps_the_focus_on_the_task_or_the_nearest(opened, queue, gone, row):  # noqa: F811
    model, window = opened
    press(window, KEY.Key_Down, KEY.Key_Down)
    refresh_without(queue, model, gone)
    assert focused(window) == row


def test_a_refresh_does_not_change_which_task_is_picked_up(opened, queue):  # noqa: F811
    model, window = opened
    press(window, KEY.Key_Down, KEY.Key_Down, KEY.Key_Space)
    refresh_without(queue, model, 1)
    press(window, KEY.Key_Up)
    assert (numbers(model), focused(window)) == ([3, 2, 4], A3)


def test_a_picked_up_task_that_is_gone_is_let_go(opened, queue):  # noqa: F811
    model, window = opened
    press(window, KEY.Key_Space)
    refresh_without(queue, model, 1)
    for change in (model.moveUp, model.moveDown, model.moveToTop, model.moveToBottom):
        change(f"{A}#1")
    model.moveTo(f"{A}#1", 0)
    assert (numbers(model), toast(window)) == ([2, 3, 4], "")
    press(window, KEY.Key_Escape)
    assert page(window) == PAGES["home"]


def test_a_move_that_changes_nothing_shows_no_toast(opened):
    _, window = opened
    press(window, KEY.Key_Up, modifiers=ALT)
    assert toast(window) == ""


@pytest.mark.parametrize(
    "entry, order",
    [
        (3, [3, 1, 2, 4]),
        (4, [1, 3, 2, 4]),
        (5, [1, 2, 4, 3]),
        (6, [1, 2, 4, 3]),
    ],
)
def test_the_more_menu_moves_its_own_row(opened, entry, order):
    model, window = opened
    find_control(window, f"queueMore{A}#3").click()
    press(window, *[KEY.Key_Down] * entry, KEY.Key_Return)
    assert (numbers(model), focused(window)) == (order, A3)


@pytest.mark.parametrize(
    "how, order",
    [
        (1, [1, 2, 3, 4]),
        (2, [3, 4, 1, 2]),
        (3, [3, 1, 4, 2]),
        (4, [4, 3, 1, 2]),
    ],
)
def test_each_arrange_entry(opened, how, order):
    model, window = opened
    for key in (f"{B}#2", f"{A}#3", f"{B}#4"):
        model.moveToTop(key)
    press(window, KEY.Key_Space)
    find_control(window, "queueArrange").click()
    press(window, *[KEY.Key_Down] * how, KEY.Key_Return)
    assert numbers(model) == order
    assert toast(window) == "Order changed"
    press(window, KEY.Key_Escape)  # nothing is picked up any more, so Esc leaves the page
    assert (numbers(model), page(window)) == (order, PAGES["home"])


def test_alt_and_a_key_on_a_header_move_the_repository(opened):
    model, window = opened
    model.setMode("grouped")
    QTest.qWait(20)
    find_control(window, f"queueGroup{B}").forceActiveFocus()
    for key, order in (
        (KEY.Key_Up, [2, 4, 1, 3]),
        (KEY.Key_Down, [1, 3, 2, 4]),
        (KEY.Key_Home, [2, 4, 1, 3]),
        (KEY.Key_End, [1, 3, 2, 4]),
    ):
        press(window, key, modifiers=ALT)
        assert (numbers(model), focused(window)) == (order, f"queueGroup{B}")
    assert toast(window) == "Moved beta to 2 of 2"


def test_tab_reaches_the_headers(opened):
    model, window = opened
    model.setMode("grouped")
    find_control(window, "queueArrange").forceActiveFocus()
    seen = set()
    for _ in range(4):
        press(window, KEY.Key_Tab)
        seen.add(focused(window))
    assert {f"queueGroup{A}", f"queueGroup{B}"} <= seen


@pytest.mark.parametrize("why", ["new task", "undo"])
def test_a_header_keeps_the_focus_when_the_rows_are_new(opened, queue, why):  # noqa: F811
    model, window = opened
    model.setMode("grouped")
    QTest.qWait(20)
    find_control(window, f"queueGroup{B}").forceActiveFocus()
    if why == "undo":
        press(window, KEY.Key_Up, modifiers=ALT)
        press(window, KEY.Key_Z, modifiers=CTRL)
    else:
        queue.github.tasks[A].append(task(A, 7, 23))
        model.refresh()
        QTest.qWait(20)
    assert numbers(model) == ([1, 3, 2, 4] if why == "undo" else [1, 3, 7, 2, 4])
    assert focused(window) == f"queueGroup{B}"

    queue.github.tasks[B] = []
    model.refresh()
    QTest.qWait(20)
    assert focused(window) == A1


def test_a_long_queue_stays_where_the_moved_task_is(queue, open_window):  # noqa: F811
    queue.github.tasks = {A: [task(A, number, 1) for number in range(1, 31)], B: []}
    window = open_window(queue.make())
    press(window, KEY.Key_End)
    press(window, KEY.Key_Up, KEY.Key_Up, modifiers=ALT)
    row, rows = window.activeFocusItem(), find_control(window, "queueList")
    top = row.mapToItem(rows, row.position()).y()
    assert row.objectName() == f"queueRow{A}#30"
    assert 0 <= top <= rows.height() - row.height()
