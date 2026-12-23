"""QueuePage.qml in the real window, on the view model of test_queue_viewmodel."""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

from gitkeeper.queue.errors import GitHubAuthorizationError, StorageUnavailable
from tests.ui.test_qml_accessibility import find_control, load_main_window
from tests.ui.test_queue_viewmodel import A, B, queue, task  # noqa: F401 - the fixture

PAGES = {"home": 0, "queue": 3}


@pytest.fixture
def open_window(queue):  # noqa: F811
    kept = []  # QML does not own what it shows

    def load(queue_view_model, press=True, **kwargs):
        _, engine, window, *_ = load_main_window(queue_view_model=queue_view_model, **kwargs)
        kept.append((engine, queue_view_model))
        window.findChild(QObject, "foxPetButton").click()
        if press:
            QTest.keyClick(window, Qt.Key.Key_Q, Qt.ControlModifier | Qt.ShiftModifier)
        QTest.qWait(20)  # the list makes its rows when the next frame is drawn
        return window

    yield load
    for engine, _ in kept:
        engine.deleteLater()


def page(window):
    return window.findChild(QObject, "handscrollPages").property("currentIndex")


def shown_rows(window):
    items = []

    def walk(item):
        if item.objectName().startswith(("queueRow", "queueGroup")) and item.isVisible():
            items.append((item.mapToScene(item.position()).y(), item.objectName()))
        for child in item.childItems():
            walk(child)

    walk(find_control(window, "queueList"))
    return [name for _, name in sorted(items)]


def test_the_shortcut_opens_the_queue_and_the_rows_follow_both_layouts(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    assert page(window) == PAGES["queue"]
    assert shown_rows(window) == [
        f"queueRow{key}" for key in (f"{A}#1", f"{B}#2", f"{A}#3", f"{B}#4")
    ]
    assert find_control(window, "queueSubtitle").property("text") == "4 waiting in 2 repositories"

    find_control(window, "queueMode_grouped").click()
    QTest.qWait(20)

    assert shown_rows(window) == [
        f"queueGroup{A}",
        f"queueRow{A}#1",
        f"queueRow{A}#3",
        f"queueGroup{B}",
        f"queueRow{B}#2",
        f"queueRow{B}#4",
    ]


@pytest.mark.parametrize("leave", ["Back", "Esc"])
def test_back_and_esc_return_to_home_and_look_up_the_next_task(queue, open_window, leave):  # noqa: F811
    lookups = []
    window = open_window(queue.make(), home_next_task=lambda: lookups.append(1))
    before = len(lookups)
    if leave == "Back":
        find_control(window, "queueBack").click()
    else:
        QTest.keyClick(window, Qt.Key.Key_Escape)
    assert page(window) == PAGES["home"]
    assert len(lookups) == before + 1


def test_a_row_says_its_place_and_its_state(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    labels = [
        find_control(window, f"queueRow{key}").property("accessibleLabel")
        for key in (f"{A}#1", f"{B}#2", f"{A}#3")
    ]
    assert labels == [
        "1 of 4, alpha-app issue 1, Task 1, Next",
        "2 of 4, beta issue 2, Task 2, Blocked by #61",
        "3 of 4, alpha-app issue 3, Task 3, ready",
    ]
    assert find_control(window, f"queueTag{A}#3").property("visible") is False
    assert find_control(window, f"queueRow{A}#1").property("height") >= 60


def test_without_a_queue_the_shortcut_does_nothing(open_window):
    assert page(open_window(None)) == PAGES["home"]


def visible(window, name):
    control = find_control(window, name)
    return control is not None and control.isVisible()


def note(window):
    return find_control(window, "queueNote").property("text")


def test_the_filter_and_the_chips_hide_rows_and_keep_their_positions(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    find_control(window, "queueFilter").forceActiveFocus()
    for key in "task 3":
        QTest.keyClick(window, key)
    QTest.qWait(20)
    assert shown_rows(window) == [f"queueRow{A}#3"]
    assert find_control(window, f"queueRow{A}#3").property("accessibleLabel").startswith("3 of 4")

    find_control(window, f"queueChip{A}").click()
    QTest.qWait(20)
    assert shown_rows(window) == []
    assert note(window) == "No task matches the filter."


def test_parked_starts_collapsed_and_expands(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    line = find_control(window, "queueParked")
    assert line.property("text") == "Parked: 1 issue labelled queued. GitKeeper won't pick it."
    assert find_control(window, "queueParkedIssue") is None
    line.click()
    QTest.qWait(20)
    assert find_control(window, "queueParkedIssue").property("text") == "beta · #9 · Later"


def test_a_failing_repository_has_a_banner_and_the_others_show(queue, open_window):  # noqa: F811
    queue.github.down = {B}
    window = open_window(queue.make())
    assert visible(window, f"queueError{B}")
    assert not visible(window, "queueOffline")
    assert shown_rows(window) == [f"queueRow{A}#1", f"queueRow{A}#3"]

    queue.github.down = set()
    find_control(window, f"queueError{B}Retry").click()
    QTest.qWait(20)
    assert not visible(window, f"queueError{B}")
    assert len(shown_rows(window)) == 4


def test_offline_keeps_the_rows_and_says_how_old_they_are(queue, open_window):  # noqa: F811
    model = queue.make()
    window = open_window(model)
    queue.github.down = {A, B}
    model.refresh()
    QTest.qWait(20)
    assert visible(window, "queueOffline")
    assert find_control(window, "queueOffline").property("text") == (
        f"GitHub can't be reached. This is the queue from {model.updated}."
    )
    assert model.updated
    assert len(shown_rows(window)) == 4


def test_an_empty_queue_and_a_blocked_queue_explain_themselves(queue, open_window):  # noqa: F811
    model = queue.make()
    queue.github.tasks = {A: [], B: [task(B, 2, 14, 1)]}
    window = open_window(model)
    assert note(window) == "Every task is blocked by another issue."
    queue.github.tasks = {A: [], B: []}
    model.refresh()
    assert note(window).startswith("No open tasks.")


def test_the_first_load_shows_three_quiet_rows(queue, open_window, monkeypatch):  # noqa: F811
    model = queue.make()
    monkeypatch.setattr(model, "_start", lambda work, name: None)
    window = open_window(model)
    states = find_control(window, "queueSkeleton").parentItem()
    names = [item.objectName() for item in states.childItems() if item.isVisible()]
    assert names.count("queueSkeleton") == 3
    assert note(window) == ""


def test_a_refresh_keeps_the_place_in_a_long_queue(queue, open_window):  # noqa: F811
    queue.github.tasks = {A: [task(A, number, 1) for number in range(1, 41)], B: []}
    model = queue.make()
    window = open_window(model)
    rows = find_control(window, "queueList")
    rows.setProperty("contentY", 600)
    QTest.qWait(20)

    model.refresh()
    QTest.qWait(20)
    assert rows.property("contentY") == 600
    assert find_control(window, f"queueRow{A}#12").isVisible()


def test_a_failed_sign_in_is_not_offline(queue, open_window):  # noqa: F811
    queue.github.down, queue.github.failure = {A}, GitHubAuthorizationError
    model = queue.make(repositories=(A,))
    window = open_window(model)
    assert not visible(window, "queueOffline")
    assert visible(window, f"queueError{A}")
    assert find_control(window, f"queueError{A}").property("text") == (
        "alpha-app: GitHub authorization failed."
    )
    assert model.updated == ""


def test_offline_does_not_hide_a_problem_on_this_computer(queue, open_window):  # noqa: F811
    queue.github.down = {A, B}
    model = queue.make()
    model._open_store = Mock(side_effect=StorageUnavailable)
    window = open_window(model)
    assert visible(window, "queueOffline")
    assert visible(window, "queueError")
    assert not visible(window, f"queueError{A}")


def test_without_repositories_there_is_nothing_to_do(queue, open_window):  # noqa: F811
    window = open_window(queue.make(repositories=()))
    assert not visible(window, "queueOffline")
    assert note(window).startswith("No open tasks.")


def test_a_chip_keeps_the_keyboard_focus(queue, open_window):  # noqa: F811
    model = queue.make()
    window = open_window(model)
    find_control(window, f"queueChip{A}").forceActiveFocus(Qt.TabFocusReason)
    for shown in (False, True):
        QTest.keyClick(window, Qt.Key.Key_Space)
        QTest.qWait(20)
        chip = window.activeFocusItem()
        assert chip.objectName() == f"queueChip{A}"
        assert chip.property("checked") is shown
        assert (f"queueRow{A}#1" in shown_rows(window)) is shown

    model.refresh()
    QTest.qWait(20)
    assert window.activeFocusItem().objectName() == f"queueChip{A}"
