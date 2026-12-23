"""QueuePage.qml in the real window, on the view model of test_queue_viewmodel."""

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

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
