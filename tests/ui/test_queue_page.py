"""QueuePage.qml in the real window, on the view model of test_queue_viewmodel."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QObject, QPoint, QPointF, Qt, QUrl, Slot
from PySide6.QtGui import QContextMenuEvent, QDesktopServices, QGuiApplication
from PySide6.QtTest import QTest

from gitkeeper.queue.errors import GitHubAuthorizationError, StorageUnavailable
from gitkeeper.relay import live_steps
from tests.ui.test_home_viewmodel import next_task
from tests.ui.test_qml_accessibility import find_control, load_main_window
from tests.ui.test_queue_viewmodel import (  # noqa: F401 - the fixtures
    A,
    B,
    held_back,
    queue,
    task,
    wait_for,
)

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


@pytest.mark.parametrize("leave", ["Back", "Esc", "Home tab"])
def test_back_and_esc_return_to_home_and_look_up_the_next_task(queue, open_window, leave):  # noqa: F811
    lookups = []
    window = open_window(queue.make(), home_next_task=lambda: lookups.append(1))
    before = len(lookups)
    if leave == "Back":
        find_control(window, "queueBack").click()
    elif leave == "Home tab":
        find_control(window, "homeTabButton").click()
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


def test_the_queue_shows_no_number_while_it_loads(queue, held_back, open_window):  # noqa: F811
    model = queue.make(run_async=True)
    window = open_window(model)
    subtitle = find_control(window, "queueSubtitle")
    assert (model.loading, subtitle.property("text")) == (True, "Loading")
    held_back.set()
    wait_for(lambda: not model.loading)
    assert subtitle.property("text") == "4 waiting in 2 repositories"


def test_the_ring_of_the_parked_line_is_whole_without_rows(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    find_control(window, "queueFilter").forceActiveFocus()
    for key in "zzz":
        QTest.keyClick(window, key)
    QTest.qWait(20)
    assert shown_rows(window) == []
    rows, line = find_control(window, "queueList"), find_control(window, "queueParked")
    ring = line.findChild(QObject, "focusRing")
    drawn = ring.mapRectToItem(rows, ring.boundingRect())
    assert rows.boundingRect().contains(drawn), drawn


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


class Browser(QObject):
    def __init__(self):
        super().__init__()
        self.urls = []

    @Slot(QUrl)
    def open(self, url):
        self.urls.append(url.toString())


@pytest.fixture
def browser():
    opened = Browser()
    QDesktopServices.setUrlHandler("https", opened, "open")
    yield opened.urls
    QDesktopServices.unsetUrlHandler("https")


def focused(window):
    return window.activeFocusItem().objectName()


def test_the_list_works_from_the_keyboard(queue, open_window, browser):  # noqa: F811
    window = open_window(queue.make())
    seen = [focused(window)]
    for key in (Qt.Key.Key_Down, Qt.Key.Key_End, Qt.Key.Key_Up, Qt.Key.Key_Home, Qt.Key.Key_Down):
        QTest.keyClick(window, key)
        seen.append(focused(window))
    assert seen == [f"queueRow{key}" for key in (f"{A}#1", f"{B}#2", f"{B}#4", f"{A}#3")] + [
        f"queueRow{A}#1",
        f"queueRow{B}#2",
    ]
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert browser == [f"https://github.com/{B}/issues/2"]

    QTest.keyClick(window, Qt.Key.Key_F, Qt.ControlModifier)
    assert focused(window) == "queueFilter"


def test_focus_stays_in_view_in_a_long_queue(queue, open_window):  # noqa: F811
    queue.github.tasks = {A: [task(A, number, 1) for number in range(1, 31)], B: []}
    window = open_window(queue.make())
    rows = find_control(window, "queueList")
    rows.forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_End)
    QTest.qWait(20)
    row = window.activeFocusItem()
    top = row.mapToItem(rows, QPointF(0, 0)).y()
    assert row.objectName() == f"queueRow{A}#30"
    assert top >= 0 and top + row.height() <= rows.height()


def ask_for_menu(window, row=None):
    """What Windows sends for Shift+F10 and after the Menu key, or for a right click on a row."""
    reason = QContextMenuEvent.Reason.Mouse if row else QContextMenuEvent.Reason.Keyboard
    at = row.mapToScene(QPointF(300, 10)).toPoint() if row else QPoint()  # as Qt does on Windows
    QCoreApplication.sendEvent(window, QContextMenuEvent(reason, at, at))


@pytest.mark.parametrize("way", ["More", "Shift+F10", "right click"])
def test_the_menu_opens_the_issue_and_copies_the_prompt(queue, open_window, browser, way):  # noqa: F811
    model = queue.make(prompt=lambda found: f"Do {found.title}")
    window = open_window(model)

    def choose(entry):
        if way == "More":
            find_control(window, f"queueMore{A}#3").click()
        elif way == "right click":
            ask_for_menu(window, find_control(window, f"queueRow{A}#3"))
        else:
            find_control(window, "queueList").forceActiveFocus()
            ask_for_menu(window)
        menu = window.findChild(QObject, "queueMenu")
        assert menu.property("visible")
        window.findChild(QObject, entry).triggered.emit()
        menu.close()

    number = 1 if way == "Shift+F10" else 3
    choose("queueMenuOpen")
    assert browser == [f"https://github.com/{A}/issues/{number}"]
    choose("queueMenuCopy")
    assert QGuiApplication.clipboard().text() == f"Do Task {number}"
    assert find_control(window, "queueNotice").property("text") == "Worker prompt copied"


def test_the_menu_key_opens_the_menu_once(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    find_control(window, "queueList").forceActiveFocus()
    opened = []
    menu = window.findChild(QObject, "queueMenu")
    menu.aboutToShow.connect(lambda: opened.append(menu.property("task")["number"]))

    QTest.keyClick(window, Qt.Key.Key_Down)
    QTest.keyClick(window, Qt.Key.Key_Menu)
    ask_for_menu(window)

    assert opened == [2] and menu.property("visible")


def test_shift_f10_on_a_repository_heading_opens_no_menu(queue, open_window):  # noqa: F811
    model = queue.make()
    window = open_window(model)
    model.setMode("grouped")
    find_control(window, f"queueGroup{A}").forceActiveFocus()

    ask_for_menu(window)

    assert not window.findChild(QObject, "queueMenu").property("visible")


def test_esc_closes_an_open_menu_and_not_the_page(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    find_control(window, f"queueMore{A}#3").click()
    menu = window.findChild(QObject, "queueMenu")
    QTest.keyClick(window, Qt.Key.Key_Escape)
    QTest.qWait(20)
    assert not menu.property("visible")
    assert page(window) == PAGES["queue"]
    assert focused(window) == f"queueRow{A}#3"


def test_the_now_row_shows_only_while_a_build_runs(queue, open_window):  # noqa: F811
    window = open_window(queue.make())
    assert not visible(window, "queueNow")
    live_steps.begin_run("builder", "build", "opencode-go/hy4", B, 58, "Show a pairing QR code")
    try:
        window._home_view_model.tick()
        QTest.qWait(20)
        assert visible(window, "queueNow")
        card = find_control(window, "queueNow").property("card")
        assert (card["headline"], card["model"]) == (
            "Building #58 · Show a pairing QR code",
            "hy4",
        )
        live_steps.begin_run("reviewer", "fix", "opencode-go/hy4", A, 606, "Clearer headline")
        window._home_view_model.tick()
        assert find_control(window, "queueNow").property("card")["number"] == 58
        live_steps.end("builder")
        window._home_view_model.tick()
        assert not visible(window, "queueNow"), "a fix is no build"
    finally:
        live_steps.end("builder")
        live_steps.end("reviewer")


@pytest.mark.parametrize("alone", [False, True])
def test_the_task_being_built_is_only_in_the_now_row(queue, open_window, alone):  # noqa: F811
    if alone:
        queue.github.tasks = {A: [], B: [task(B, 4, 23)]}
    window = open_window(queue.make())
    home = window._home_view_model
    live_steps.begin_run("builder", "build", "opencode-go/hy4", B, 4, "Task 4")
    try:
        home.tick()
        QTest.qWait(20)
        assert f"queueRow{B}#4" not in shown_rows(window)
        subtitle = find_control(window, "queueSubtitle").property("text")
        assert subtitle == ("0 waiting" if alone else "3 waiting in 2 repositories")
        assert find_control(window, "queueNow").property("hue") == 1
        assert not visible(window, "queueNote")
    finally:
        live_steps.end("builder")
    home.tick()
    QTest.qWait(20)
    assert f"queueRow{B}#4" in shown_rows(window)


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


def test_late_details_keep_the_row_the_place_and_the_focus(queue, held_back, open_window):  # noqa: F811
    queue.github.tasks = {A: [task(A, n, 1, n % 2) for n in range(1, 40)], B: []}
    model = queue.make(run_async=True)
    window = open_window(model)
    wait_for(lambda: model.rows)
    QTest.qWait(20)
    rows = find_control(window, "queueList")
    rows.forceActiveFocus()
    rows.setProperty("currentIndex", 12)
    rows.setProperty("contentY", 600)
    QTest.qWait(20)
    name = f"queueRow{A}#13"
    row = find_control(window, name)
    assert row.property("accessibleLabel").endswith(", blocked")

    held_back.set()
    wait_for(lambda: not model.loading)
    QTest.qWait(20)

    assert (rows.property("contentY"), focused(window)) == (600, name)
    assert find_control(window, name).property("accessibleLabel").endswith("Blocked by #61")
    assert visible(window, "queueParked")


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


@pytest.mark.parametrize("part", ["roleCardQueue", "roleCardLine"])
def test_the_builder_card_opens_the_queue(queue, open_window, part):  # noqa: F811
    window = open_window(queue.make(), press=False)
    home = window._home_view_model
    home._state = "working"
    home._next_task_value = replace(next_task(), following=((B, 4),), queue_count=4)
    home.tick()
    QTest.qWait(20)
    card = find_control(window, "builderCard")
    control = card.findChild(QObject, part)
    assert control.property("text") == ("Queue · 4" if "Queue" in part else "Then beta #4")
    at = control.mapToScene(QPointF(8, 8)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at)
    assert page(window) == PAGES["queue"]
