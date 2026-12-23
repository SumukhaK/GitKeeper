"""DiagnosticsPage.qml in the real window, on the problems of test_problem_sheet."""

from datetime import datetime, timedelta, timezone

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from test_problem_sheet import shown, window  # noqa: F401 - the fixture
from test_qml_accessibility import click, find_control

from gitkeeper.relay.opencode import RunResult, RunUsage
from gitkeeper.relay.run_archive import record_run

HOME, REVIEWS, SETTINGS = 0, 1, 2
ENTRIES = ("panelProblemCount", "homeDiagnostics", "shortcut")


def go(window, entry="shortcut"):  # noqa: F811
    if entry == "shortcut":
        QTest.keyClick(window, Qt.Key.Key_L, Qt.ControlModifier | Qt.ShiftModifier)
    else:
        click(window, entry)
    window.app.processEvents()


def draw(window):  # noqa: F811
    """Draws a frame now: a list makes its rows only then."""
    window.app.processEvents()
    assert not window.grabWindow().isNull()


def page(window):  # noqa: F811
    return window.findChild(QObject, "handscrollPages").property("currentIndex")


def rows(window, table="diagnosticsList", row="problemRow"):  # noqa: F811
    """What a screen reader says for each row, from the top."""
    draw(window)
    children = find_control(window, table).property("contentItem").childItems()
    found = [item for item in children if item.objectName().startswith(row)]
    return [
        QAccessible.queryAccessibleInterface(item).text(QAccessible.Text.Name)
        for item in sorted(found, key=lambda item: item.y())
    ]


@pytest.mark.parametrize("entry", ENTRIES)
def test_each_way_in_opens_the_page_with_the_open_problems(window, entry):  # noqa: F811
    go(window, entry)

    assert find_control(window, "diagnosticsPage").property("active")
    assert shown(window, "diagnosticsOpen") == "Open 2"
    first, second = rows(window)
    assert first.startswith("Build stopped, The build of a task failed, setu #58 · Today ")
    assert first.endswith(" · seen 2 times")
    assert second.startswith("Review blocked, ")


@pytest.mark.parametrize("leave", ["Back", "Esc"])
@pytest.mark.parametrize("start", [HOME, REVIEWS, SETTINGS])
def test_back_and_esc_return_to_the_page_that_opened_it(window, start, leave):  # noqa: F811
    window.findChild(QObject, "handscrollPages").setProperty("currentIndex", start)
    go(window)
    go(window)  # A second press must not make the page its own way back.
    assert page(window) not in (HOME, REVIEWS, SETTINGS)
    assert window.problems.listing

    if leave == "Back":
        click(window, "diagnosticsBack")
    else:
        QTest.keyClick(window, Qt.Key.Key_Escape)

    assert page(window) == start
    assert not window.problems.listing


def test_the_arrow_keys_choose_a_row_and_enter_opens_its_details(window):  # noqa: F811
    go(window)
    rows(window)
    find_control(window, "diagnosticsList").forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_Down)
    QTest.keyClick(window, Qt.Key.Key_Return)
    window.app.processEvents()

    assert window.problems.current["number"] == 7
    assert window.findChild(QObject, "problemSheet").property("opened")

    QTest.keyClick(window, Qt.Key.Key_Escape)  # It closes the panel, not the page.
    window.app.processEvents()
    assert find_control(window, "diagnosticsPage").property("active")
    assert window.activeFocusItem().objectName() == "problemRow1"


def test_a_solved_problem_moves_to_the_solved_list(window):  # noqa: F811
    go(window)
    rows(window)
    click(window, "problemRowDetails")
    click(window, "problemSolve")
    assert shown(window, "diagnosticsOpen") == "Open 1"
    assert len(rows(window)) == 1

    click(window, "diagnosticsSolved")
    assert [name.split(", ")[0] for name in rows(window)] == ["Build stopped"]


def test_without_problems_the_page_says_so(window):  # noqa: F811
    go(window)
    click(window, "diagnosticsSolved")
    assert rows(window) == []
    assert find_control(window, "diagnosticsEmpty").property("visible")
    assert shown(window, "diagnosticsEmpty") == (
        "No problems. GitKeeper will list them here if something fails."
    )


def test_export_waits_for_its_own_part(window):  # noqa: F811
    go(window)
    export = find_control(window, "diagnosticsExport")
    assert not export.property("enabled")
    middle = export.mapToScene(QPointF(export.width() / 2, export.height() / 2)).toPoint()
    tip = window.findChild(QObject, "diagnosticsExportTip")
    seen = []
    for point in (middle + QPoint(0, 200), middle):  # Beside the button, then on it.
        QTest.mouseMove(window, point)
        window.app.processEvents()
        seen.append(tip.property("visible"))
    assert seen == [False, True]
    assert tip.property("text") == find_control(window, "diagnosticsPage").property("exportHint")


@pytest.fixture
def runs(window):  # noqa: F811
    """Two saved runs and, newest, one that was not kept."""
    store, now = window.problems._store, datetime.now(timezone.utc)
    usage = RunUsage(17_000, 1_000, 0, 0, 0, 0.02)
    for minutes, kind, result in (
        (-3, "review", RunResult("An approval", "none", "", usage, stderr="review log")),
        (-2, "build", RunResult("The build's reply", "other", "timeout", stderr="build log")),
    ):
        at = now + timedelta(minutes=minutes)
        record_run(store, kind, "o/setu", 58, "go/hy4", ["opencode"], result, at, at)
    store.record_run_usage(now, "o/setu", 9, "fix", "go/m3", None, "limit")
    go(window)
    window.names = rows(window, "runsTable", "runRow")
    return window


def test_the_model_runs_are_listed_newest_first(runs):
    for table in ("diagnosticsList", "runsTable"):  # They share the page.
        assert find_control(runs, table).height() > 150
    fix, build, review = runs.names
    assert fix.startswith("fix, #9, m3, limit reached, ")
    assert fix.endswith(", n/a, n/a")
    assert build.startswith("build, #58, hy4, timed out, ")
    assert review.startswith("review, #58, hy4, done, ")
    assert review.endswith(", 18.0k, $0.02")


def test_a_run_opens_to_its_reply_and_log_with_the_keyboard_and_copies_them(runs):
    find_control(runs, "runsTable").forceActiveFocus()
    QTest.keyClick(runs, Qt.Key.Key_Down)
    QTest.keyClick(runs, Qt.Key.Key_Return)
    draw(runs)
    text = find_control(runs, "runText")
    assert text.property("text") == "The build's reply\n\nbuild log"
    assert text.property("readOnly")

    click(runs, "runCopy")
    assert runs.app.clipboard().text() == "The build's reply\n\nbuild log"

    QTest.keyClick(runs, Qt.Key.Key_Return)
    draw(runs)
    assert find_control(runs, "runDetails") is None


def test_a_run_without_files_says_not_kept(runs):
    click(runs, "runRow0")
    draw(runs)
    assert shown(runs, "runText") == "Not kept"


def test_without_runs_the_table_says_so(window):  # noqa: F811
    go(window)
    assert rows(window, "runsTable", "runRow") == []
    assert shown(window, "runsEmpty") == "No model runs kept yet."
    assert find_control(window, "runsEmpty").property("visible")
