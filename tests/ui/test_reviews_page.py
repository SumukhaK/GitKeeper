"""Reviews reads like a to-do list: needs you, in progress, on its way, finished today."""

from dataclasses import replace
from datetime import datetime, timezone

import pytest
from PySide6.QtCore import QPointF, QTimer
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest

from gitkeeper.relay import live_steps
from gitkeeper.relay.state import Phase
from tests.ui.test_qml_accessibility import click, find_control, open_reviews
from tests.ui.test_reviews_viewmodel import HEAD, REPO, live_step, set_live


@pytest.fixture
def page():
    """Reviews with the given pull requests, all at once."""
    opened = []

    def show(open_prs, finished=()):
        _, engine, window, reviews = open_reviews(autopilot=True)
        store = reviews._store
        opened.append((engine, reviews))
        store.list_active.return_value = [
            replace(store.record, number=n, phase=phase, title=f"PR {n}") for n, phase in open_prs
        ]
        store.finished_since.return_value = [(REPO, n) for n in finished]
        now = datetime.now(timezone.utc).isoformat()
        store.get_pr_details.return_value = store.pr._replace(is_merged=True, closed_at=now)
        reviews.refresh()
        QTest.qWait(50)
        return window, reviews

    yield show
    live_steps.end("builder")
    live_steps.end("reviewer")
    for engine, reviews in opened:
        reviews.findChild(QTimer).stop()
        engine.deleteLater()


def headings(window):
    """The groups on the page from top to bottom, as a screen reader names them."""
    found, todo = [], [window.contentItem()]
    while todo:
        item = todo.pop()
        todo += [child for child in item.childItems() if child.isVisible()]
        if item.objectName().endswith("Heading"):
            face = QAccessible.queryAccessibleInterface(item)
            assert face.role() == QAccessible.Role.Heading
            found.append((item.mapToScene(QPointF(0, 0)).y(), face.text(QAccessible.Text.Name)))
    return [name for _, name in sorted(found)]


def test_the_four_groups_come_in_order_with_their_counts(page):
    window, reviews = page(
        [(40, Phase.ci_pending), (41, Phase.blocked), (42, Phase.ready_to_merge)], finished=(38, 39)
    )
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "setu", 58, "Pair by QR")
    window._home_view_model.followRun()
    window.resize(1100, 1400)
    QTest.qWait(50)

    names = ["Needs you, 2", "In progress, 1", "On its way, 1", "Finished today, 2"]
    assert headings(window) == names
    assert [item["pr_number"] for item in reviews.items] == [41, 42, 40]


def test_an_empty_group_is_hidden(page):
    window, _ = page([(40, Phase.ci_pending)])
    assert headings(window) == ["In progress, 1"]


def test_a_finished_row_is_one_quiet_line(page):
    window, reviews = page([], finished=(38,))
    row = find_control(window, "reviewsFinished38")
    merged = reviews.finished[0]["statusLine"]
    assert merged.startswith("Merged ")
    assert row.property("accessibleLabel") == f"#38, Add fox pet, {merged}"
    assert find_control(window, "reviewMerge38Button") is None


def test_a_half_typed_verdict_stays_while_a_model_works_on_another_row(page, monkeypatch):
    window, reviews = page([(40, Phase.changes_requested), (41, Phase.awaiting_verdict)])
    find_control(window, "reviewVerdict41Input").setProperty("text", "Half a")
    set_live(monkeypatch, live_step("fix", number=40))
    reviews._poll_live_reviewer()
    QTest.qWait(50)
    assert find_control(window, "reviewVerdict41Input").property("text") == "Half a"


def test_opening_a_pull_request_scrolls_to_it(page):
    prs = [(n, Phase.ready_to_merge) for n in range(20, 30)]
    window, reviews = page([*prs, (40, Phase.ci_pending), (41, Phase.ci_pending)])
    rows = find_control(window, "reviewsList")
    reviews.focusOn(reviews._store.record.repository, 41)
    QTest.qWait(50)
    top = find_control(window, "reviewsItem41").mapToItem(rows, QPointF(0, 0)).y()
    assert 0 <= top < rows.height()


def test_a_row_shows_only_the_buttons_and_marks_that_its_state_needs(page):
    window, _ = page([(40, Phase.ci_pending), (41, Phase.blocked), (42, Phase.ready_to_merge)])
    names = ["reviewsSteps{}", "reviewMerge{}Button", "reviewsWhy{}Button", "reviewReset{}Button"]

    def shown(number):
        return [n for n in names if find_control(window, n.format(number)).property("visible")]

    assert (shown(40), shown(41), shown(42)) == (names[:1], names[2:], names[:2])
    assert find_control(window, "reviewsSeal42").property("letters") == "SM"
    assert find_control(window, "reviewMerge42Button").property("fill").name() == "#e4633f"
    mark = find_control(window, "reviewsMark40Dot")  # Hollow: nothing for the owner to do.
    assert mark.property("color").alpha() == 0


def test_a_stopped_row_starts_gitkeeper():
    _, engine, window, _ = open_reviews(autopilot=False)
    home = window._home_view_model
    assert home.state == "idle"
    start = find_control(window, "reviewStart56Button")
    assert (start.property("visible"), start.property("text")) == (True, "Start")
    start.clicked.emit()
    assert home.state != "idle"
    engine.deleteLater()


@pytest.mark.parametrize(
    ("phase", "tool"),
    [
        (Phase.review_needed, "reviewPacket"),
        (Phase.awaiting_verdict, "reviewVerdictRecord"),
        (Phase.awaiting_verdict, "reviewReReview"),
        (Phase.ci_failed, "reviewCiPrompt"),
        (Phase.changes_requested, "reviewWorkerPrompt"),
    ],
)
def test_more_shows_the_hand_tools_and_less_hides_them(phase, tool):
    _, engine, window, _ = open_reviews(phase, review_worker_prompt="Fix it.")
    button = find_control(window, f"{tool}56Button")
    seen = [button.property("visible")]
    for _ in range(2):
        click(window, "reviewMore56Button")
        seen.append(button.property("visible"))
    assert seen == [False, True, False]
    engine.deleteLater()


def test_more_lists_what_the_last_round_asked_for(page):
    window, reviews = page([(40, Phase.changes_requested)])
    store = reviews._store
    store.get_pr_comments.return_value = [
        f"GitKeeper autopilot review · opencode-go/step-5 · {HEAD}\n\nVERDICT: CHANGES_REQUESTED\n"
        "WORKER PROMPT:\nPlease fix:\n1. A real review.\n2. A lock test.\n"
    ]
    reviews.refresh()
    QTest.qWait(50)
    asks = find_control(window, "reviewsAsks40")
    assert asks.property("visible") is False
    click(window, "reviewMore40Button")
    assert asks.property("visible") is True
    assert asks.property("text") == "1. A real review.\n2. A lock test."
    heading = find_control(window, "reviewsAsksHeading40").property("text")
    assert heading == "Round 1 · step-5 asked for"


def test_a_row_that_a_model_works_on_has_no_more(page, monkeypatch):
    window, reviews = page([(40, Phase.review_needed)])
    click(window, "reviewMore40Button")
    set_live(monkeypatch, live_step("review", number=40))
    reviews._poll_live_reviewer()
    QTest.qWait(50)
    assert find_control(window, "reviewMore40Button").property("visible") is False
    assert find_control(window, "reviewPacket40Button").property("visible") is False


def start_build(window, number=894):
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "setu", number, "Pair by QR")
    window._home_view_model.followRun()
    QTest.qWait(50)


def test_a_build_names_its_task_on_the_top_line(page):
    window, reviews = page([])
    reviews.autopilot_status_posted.emit("idle: nothing to do")
    start_build(window)
    status = find_control(window, "autopilotStatusText")

    assert status.property("text") == "Autopilot: on · building #894"
    assert find_control(window, "onItsWay").property("visible") is True


@pytest.mark.parametrize("kind", ["review", "fix"])
def test_a_review_or_fix_keeps_the_reviews_status(page, kind):
    window, reviews = page([])
    reviews.autopilot_status_posted.emit("#56: reviewing with step-5")
    live_steps.begin_run("reviewer", kind, "opencode-go/hy4", REPO, 56, "Fix the fox")
    reviews._poll_live_reviewer()
    start_build(window)

    assert find_control(window, "autopilotStatusText").property("text") == (
        "Autopilot: on · #56: reviewing with step-5"
    )


def test_the_top_line_goes_back_to_the_reviews_status_when_the_build_ends(page):
    window, reviews = page([])
    reviews.autopilot_status_posted.emit("idle: nothing to do")
    start_build(window)
    status = find_control(window, "autopilotStatusText")
    reviews.autopilot_status_posted.emit("#56: approved by kimi-k3.1-pro")
    assert status.property("text") == "Autopilot: on · building #894"

    live_steps.end("builder")
    window._home_view_model.followRun()
    QTest.qWait(50)

    assert status.property("text") == "Autopilot: on · #56: approved by kimi-k3.1-pro"


def test_the_top_line_stays_put_with_autopilot_off_and_nothing_running():
    _, engine, window, _ = open_reviews(autopilot=False)
    try:
        assert find_control(window, "autopilotBar").property("visible") is False
        assert find_control(window, "autopilotStatusText").property("text") == (
            "Autopilot: on · autopilot off"
        )
    finally:
        engine.deleteLater()
