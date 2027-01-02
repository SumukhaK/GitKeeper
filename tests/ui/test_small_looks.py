"""Home, Reviews and Diagnostics follow the same small rules as the rest of the app (#1047)."""

from datetime import datetime, timezone

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QFontMetricsF

from tests.ui.test_problem_sheet import open_newest, window  # noqa: F401 - the fixture
from tests.ui.test_qml_accessibility import REPO, click, find_control, open_reviews


@pytest.fixture
def reviews_page():
    application, engine, shown, reviews = open_reviews(more=True, autopilot=True)
    yield shown, reviews
    engine.deleteLater()
    application.processEvents()


def items(item):
    yield item
    for child in item.childItems():
        if child.isVisible():
            yield from items(child)


def texts(item):
    """Every text that is drawn, with its font size."""
    return [
        (str(child.property("text")), child.property("font").pixelSize())
        for child in items(item)
        if child.inherits("QQuickText") and child.property("text")
    ]


def solve_everything(window):  # noqa: F811
    for row in window.problems._store.problems():
        window.problems._store.resolve_problem(row.id, datetime.now(timezone.utc))
    window.problems.refresh()
    window.app.processEvents()


def test_the_footer_keeps_its_height_when_the_problems_go(window):  # noqa: F811
    pages = find_control(window, "handscrollPages")
    count = find_control(window, "panelProblemCount")
    window.grabWindow()
    before = pages.height()
    assert count.isVisible()

    solve_everything(window)
    window.grabWindow()

    assert not count.isVisible()
    assert pages.height() == before


def test_a_time_in_activity_stands_on_the_line_of_its_text(window):  # noqa: F811
    window._home_view_model.append("INFO", "a normal line")
    window.app.processEvents()
    window.grabWindow()
    row = find_control(window, "homeActivityRow0")
    lines = [
        label.mapToScene(QPointF(0, 0)).y() + QFontMetricsF(label.property("font")).ascent()
        for label in row.childItems()
        if label.inherits("QQuickText")
    ]
    assert len(lines) == 3
    assert max(lines) - min(lines) <= 1


def test_reviews_does_not_repeat_the_footer(reviews_page):
    shown, _ = reviews_page
    page = find_control(shown, "reviewsList").parentItem()
    assert not [text for text, _ in texts(page) if "Autopilot" in text]


def test_reviews_still_names_the_resting_models(reviews_page):
    shown, reviews = reviews_page
    resting = find_control(shown, "reviewsResting")
    assert not resting.isVisible()

    reviews._resting = "kimi-k3.1-pro until 14:05"
    reviews.changed.emit()

    assert resting.isVisible()
    assert resting.property("text") == "Resting: kimi-k3.1-pro until 14:05"


def test_everything_under_more_is_readable_and_its_tools_have_an_outline(reviews_page):
    shown, _ = reviews_page
    click(shown, "reviewWorkerPromptToggle56Button")
    row = find_control(shown, "reviewsItem56")
    drawn = texts(row)
    assert [entry for entry in drawn if entry[1] < 12] == []
    assert any(text.startswith("HEAD ") for text, _ in drawn)
    tools = [
        item
        for item in items(row)
        if item.property("tone") is not None
        and item.objectName() != "reviewMore56Button"  # Not a tool: it opens the row.
        and item.property("text") not in ("▸", "▾")
    ]
    assert tools
    assert [t.objectName() for t in tools if t.property("tone") == "ghost"] == []


@pytest.mark.parametrize(("number", "left"), [(56, "GitHub said no"), (57, "")])
def test_an_error_goes_when_another_row_is_opened(reviews_page, number, left):
    _, reviews = reviews_page
    reviews._finish_action("merge", REPO, 56, None, "GitHub said no")
    assert reviews.error_message == "GitHub said no"

    reviews.rowOpened(REPO, number)

    assert reviews.error_message == left


def test_an_error_about_the_whole_page_stays_when_a_row_is_opened(reviews_page):
    _, reviews = reviews_page
    reviews._finish_action("merge", REPO, 56, None, "GitHub said no")
    reviews._apply_items({"error": "GitHub is not available"})

    reviews.rowOpened(REPO, 57)

    assert reviews.error_message == "GitHub is not available"


def test_opening_a_row_tells_reviews_which_one(reviews_page):
    shown, reviews = reviews_page
    reviews._finish_action("merge", REPO, 999, None, "GitHub said no")
    click(shown, "reviewMore56Button")  # closes
    assert reviews.error_message == "GitHub said no"
    click(shown, "reviewMore56Button")  # opens
    assert reviews.error_message == ""


def test_a_warning_is_as_yellow_in_the_sheet_as_in_the_list(window):  # noqa: F811
    window.problems._store.record_problem(
        "fix",
        "warning",
        "model.timeout",
        "",
        "x",
        repository="o/setu",
        number=9,
        at=datetime.now(timezone.utc),
    )
    window.problems.refresh()
    open_newest(window)
    severity = find_control(window, "problemSeverity")
    assert severity.property("color") == QColor("#d2ae5b")  # kincha, as in the list
