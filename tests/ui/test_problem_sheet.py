from datetime import datetime, timezone

import pytest
from PySide6.QtCore import QMetaObject, QObject, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from test_qml_accessibility import (
    card_part,
    click,
    find_control,
    find_visual_child,
    load_main_window,
    press,
)

from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel


@pytest.fixture
def window(tmp_path, request):
    """The panel, with a failed review and, newest, a build that failed twice."""
    store, translator = RelayStore(tmp_path / "relay.sqlite3"), Translator()
    now = datetime.now(timezone.utc)
    for source, code, number, detail in (
        ("review", "review.failing", 7, "timeout"),
        ("build", "builder.failed", 58, "Traceback\nWorkspaceError: disk full"),
        ("build", "builder.failed", 58, "Traceback\nWorkspaceError: disk full"),
    ):
        store.record_problem(
            source, "stopped", code, "", detail, repository="o/setu", number=number, at=now
        )
    problems = ProblemsViewModel(store, translator, logs=tmp_path / "logs")
    problems.refresh()
    application, engine, window, _, reviews = load_main_window(
        problems=problems, translator=translator, home_store=store
    )
    window.resize(1000, 700)
    window.setProperty("panelVisible", True)
    window.requestActivate()
    application.processEvents()
    window.problems, window.app, window.reviews = problems, application, reviews
    yield window
    engine.deleteLater()
    application.processEvents()
    store.close()


def open_newest(window):
    window.problems.open(0)
    window.app.processEvents()


def shown(window, name):
    return find_control(window, name).property("text")


def test_the_sheet_explains_the_newest_problem_and_escape_gives_focus_back(window):
    assert shown(window, "panelProblemCount") == "2 problems"
    find_control(window, "panelProblemCount").forceActiveFocus()
    open_newest(window)

    sheet = window.findChild(QObject, "problemSheet")
    assert sheet.property("opened")
    assert sheet.property("width") == 430
    assert shown(window, "problemSeverity") == "Build stopped"
    assert shown(window, "problemTitle") == "The build of a task failed"
    assert shown(window, "problemMeta").endswith(" · setu #58 · seen 2 times")
    assert shown(window, "problemCause") == "WorkspaceError: disk full"
    assert "Start builder" in shown(window, "problemStep")
    assert shown(window, "problemAction") == "Open logs"
    assert window.activeFocusItem().objectName() == "problemTitle"

    QTest.keyClick(window, Qt.Key.Key_Escape)
    window.app.processEvents()

    assert not sheet.property("opened")
    assert window.activeFocusItem().objectName() == "panelProblemCount"
    assert window.problems.current == {}


def test_the_tabs_show_the_proof_and_follow_the_arrow_keys(window):
    open_newest(window)
    assert shown(window, "problemText") == "Traceback\nWorkspaceError: disk full"
    assert find_control(window, "problemText").property("readOnly")
    find_control(window, "problemTab_error").forceActiveFocus()

    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.problems.tab == "output"
    assert window.activeFocusItem().objectName() == "problemTab_output"
    assert shown(window, "problemText") == "The model's output was not kept."

    QTest.keyClick(window, Qt.Key.Key_Left)
    QTest.keyClick(window, Qt.Key.Key_Left)
    assert window.problems.tab == "log"
    assert shown(window, "problemText") == "The log has no lines from around this time."


def test_copy_report_says_that_it_copied(window):
    open_newest(window)
    click(window, "problemCopy")
    assert "WorkspaceError: disk full" in window.app.clipboard().text()
    assert shown(window, "problemCopy") == "Copied"


def test_mark_as_solved_closes_the_sheet_and_lowers_the_count(window):
    open_newest(window)
    click(window, "problemSolve")
    assert not window.findChild(QObject, "problemSheet").property("opened")
    assert shown(window, "panelProblemCount") == "1 problem"

    open_newest(window)
    click(window, "problemSolve")
    assert not find_control(window, "panelProblemCount").property("visible")


def test_the_action_does_its_work_and_a_narrow_window_is_filled(window):
    window.resize(560, 700)
    window.app.processEvents()
    window.problems.open(1)
    window.app.processEvents()
    sheet = window.findChild(QObject, "problemSheet")
    assert sheet.property("width") == window.width()
    assert shown(window, "problemSeverity") == "Review blocked"
    click(window, "problemAction")
    assert not sheet.property("opened")
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 2


def test_details_on_the_builder_card_opens_that_builds_problem(window):
    store = window.problems._store
    store.record_event("o/setu", 58, "builder_failed", "disk full")
    build = store.problems(repository="o/setu", number=58)[0]
    store.record_problem("app", "stopped", "unknown", "", "newer", at=datetime.now(timezone.utc))
    window._home_view_model.refreshStore()
    window.app.processEvents()
    details = card_part(window, "builderCard", "Secondary")
    assert details.property("text") == "Details"
    name = QAccessible.queryAccessibleInterface(details).text(QAccessible.Text.Name)
    assert name == "Details: The build of #58 stopped"

    press(window, "builderCard", "Secondary")

    assert window.problems.current["id"] == build.id
    assert window.findChild(QObject, "problemSheet").property("opened")


def test_only_an_activity_line_with_a_problem_has_a_details_link(window):
    home = window._home_view_model
    home.autopilotStatus("Autopilot stopped: Something went wrong.")
    home.showProblem(1)
    home.append("INFO", "a normal line")
    rows = find_control(window, "homeActivity")
    QMetaObject.invokeMethod(rows, "forceLayout")  # Else it makes its rows at the next drawing.
    found = [
        find_visual_child(row, "homeActivityDetails")
        for row in sorted(rows.property("contentItem").childItems(), key=lambda row: row.y())
    ]
    links = [link for link in found if link is not None]
    assert [link.property("visible") for link in links] == [True, False]
    name = QAccessible.queryAccessibleInterface(links[0]).text(QAccessible.Text.Name)
    assert name == "Details: Autopilot stopped: Something went wrong."

    QMetaObject.invokeMethod(links[0], "clicked")
    window.app.processEvents()

    assert window.problems.current["id"] == 1


@pytest.fixture(params=["Reviews", "Home"])
def why(window, request):
    """The Why? button of a blocked pull request, on Reviews or on the Reviewer card."""

    def button(number):
        store = window.problems._store
        store.put(PrRecord("o/setu", number, "a" * 40, Phase.blocked, 3, 0, None, "a_new_code"))
        if request.param == "Home":
            window._home_view_model.refreshStore()
            window.app.processEvents()
            return card_part(window, "reviewerCard", "Secondary")
        relay = window.reviews._store
        relay.list_active.return_value = store.list_active()
        relay.problems.side_effect = store.problems
        window.reviews.refresh()
        window.findChild(QObject, "reviewsTabButton").click()
        window.app.processEvents()
        return find_control(window, f"reviewsWhy{number}Button")

    return button


def test_why_opens_the_newest_problem_of_that_pull_request(window, why):
    button = why(7)
    assert button.property("text") == "Why?"
    name = QAccessible.queryAccessibleInterface(button).text(QAccessible.Text.Name)
    assert name == "Why is PR 7 blocked"

    QMetaObject.invokeMethod(button, "clicked")
    window.app.processEvents()

    assert window.problems.current["number"] == 7
    assert window.findChild(QObject, "problemSheet").property("opened")


def test_why_without_a_problem_opens_diagnostics(window, why):
    QMetaObject.invokeMethod(why(309), "clicked")
    window.app.processEvents()

    assert find_control(window, "diagnosticsPage").property("active")
    assert window.problems.current == {}
