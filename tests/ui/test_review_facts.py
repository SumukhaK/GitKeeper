"""What only GitHub knows about the rows in Reviews. It arrives after the rows themselves."""

import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QTest

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.relay.prompts import changes_prompt
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import review_groups
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.review_groups import finished_facts, finished_rows, local_midnight
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel
from tests.ui.test_reviews_viewmodel import (
    HEAD,
    NEW_HEAD,
    REPO,
    Check,
    Checks,
    live_step,
    make,
    set_live,
)

STEP5 = "opencode-go/step-5"
POINTS = ["A test that uses the real review, not a fake one.", "A lock test on two threads."]
ASKED = (
    f"GitKeeper {{by}} · {HEAD}\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nPlease fix:\n"
    "1. A test that uses the real review,\n   not a fake one.\n2. A lock test on two threads.\n"
)


def shown(phase, *, rounds=1, by=f"autopilot review · {STEP5}"):
    relay, view_model = make(phase, autopilot=True, review_models=(STEP5,))
    relay.list_active.return_value = [replace(relay.record, review_rounds=rounds, title="T")]
    relay.last_model.return_value = STEP5
    relay.get_pr_details.return_value = relay.pr._replace(
        changed_files=4, additions=133, deletions=9
    )
    relay.get_pr_comments.return_value = ("Looks good.", ASKED.format(by=by), "Thanks!")
    view_model.refresh()
    return view_model, relay


def line(view_model):
    return view_model.items[0]["statusLine"]


def test_a_ready_row_names_the_approver_and_the_size():
    view_model, _ = shown(Phase.ready_to_merge, rounds=0)
    assert line(view_model) == "CI passed · approved by step-5 in round 1 · 4 files, +133 −9"


def test_a_row_that_waits_for_ci_counts_the_checks_until_the_next_commit():
    view_model, relay = shown(Phase.ci_pending)
    running = Check("detekt", "2", HEAD, CheckConclusion.action_required)
    relay.get_check_state.return_value = Checks(HEAD, (*relay.checks.results, running))
    view_model.refresh()
    assert line(view_model) == "Waiting for CI · 1 of 2 checks done"
    relay.get_check_state.side_effect = GitHubUnavailable()
    view_model.refresh()
    assert line(view_model) == "Waiting for CI · 1 of 2 checks done"
    relay.list_active.return_value = [replace(relay.record, head_sha=NEW_HEAD, title="T")]
    view_model.refresh()
    assert line(view_model) == "Waiting for CI"


def test_the_asked_points_are_a_list_under_their_round(monkeypatch):
    view_model, _ = shown(Phase.changes_requested)
    item = view_model.items[0]
    assert (item["asksHeading"], item["asks"]) == ("Round 1 · step-5 asked for", POINTS)
    set_live(monkeypatch, live_step())
    view_model._poll_live_reviewer()
    view_model._live_timer.stop()
    assert line(view_model).startswith("hy4 is fixing 2 points from round 1 · ")

    set_live(monkeypatch, None)
    item = shown(Phase.changes_requested, by="review · recorded by the owner")[0].items[0]
    assert (item["asksHeading"], item["asks"]) == ("Round 1 · the review asked for", POINTS)


def test_home_and_reviews_count_the_same_points(monkeypatch, tmp_path):
    template = "On <BRANCH>:\n<WORKER PROMPT from the reviewer's verdict block>\n1. Pull.\n2. Push."
    templates = {REPO: {"changes": template}}
    prompt = changes_prompt(
        template,
        pr_number=56,
        branch="b",
        worker_prompt="1. One.\n2. Two.",
        open_asks=("Ask 1 (reviewed head abc):\nThree.",),
    )
    relay, _ = make(Phase.changes_requested)
    relay.get_pr_comments.side_effect = GitHubUnavailable()
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(replace(relay.record, review_rounds=1, title="T"), worker_prompt=prompt)
    reviews = ReviewsViewModel(relay, store, templates, {}, autopilot_enabled=True)
    home = HomeViewModel(store, autopilot_on=True, templates=templates, quota_async=False)
    try:
        reviews.refresh()
        home.tick()
        assert reviews.items[0]["asks"] == ["One.", "Two.", "Three."]
        assert line(reviews) == "GitKeeper fixes this next · 3 review points"
        assert home.reviewerCard["line"] == line(reviews)

        at = datetime.now(timezone.utc)
        set_live(
            monkeypatch, LiveStep("fix", "opencode-go/hy4", REPO, 56, "T", "Edits", at, at, "")
        )
        reviews._poll_live_reviewer()
        reviews._live_timer.stop()
        home.tick()
        assert line(reviews).startswith("hy4 is fixing 3 points from round 1 · ")
        assert home.reviewerCard["headline"] == "Fixing #56 · 3 review points"
    finally:
        store.close()


def test_the_rows_do_not_wait_for_github(tmp_path):
    relay, _ = make(Phase.ready_to_merge)
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(replace(relay.record, title="T"))
    answer, asked, refreshed = threading.Event(), [], []

    def details(repository, number):
        asked.append(number)
        answer.wait(5)
        return relay.pr._replace(changed_files=1, additions=2, deletions=3)

    relay.get_pr_details.side_effect = details
    view_model = ReviewsViewModel(relay, store, {}, {}, refresh_async=True)
    view_model.refreshed.connect(lambda: refreshed.append(line(view_model)))

    def wait_for(done):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not done():
            QTest.qWait(10)
        assert done()

    try:
        view_model.refresh()
        wait_for(lambda: refreshed)
        view_model.refresh()  # Its facts wait for the ones that are being read.
        wait_for(lambda: len(refreshed) == 2)
        assert refreshed == ["approved in round 2"] * 2
        assert asked == [56]
        answer.set()
        wait_for(lambda: line(view_model) == "approved in round 2 · 1 file, +2 −3")
        wait_for(lambda: asked == [56, 56] and view_model._facts_thread is None)
    finally:
        answer.set()
        store.close()


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="Windows cannot change its zone in a test")
def test_finished_rows_leave_at_local_midnight(monkeypatch, tmp_path):
    monkeypatch.setenv("TZ", "IST-5:30")
    time.tzset()
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        for number in (602, 603, 604):
            store.put(replace(make(Phase.done)[0].record, number=number))
        store._db.execute("UPDATE pull_requests SET updated_at = '2026-12-24T16:20:00+00:00'")
        closed = {602: "2026-12-23T18:29:00Z", 603: "2026-12-24T15:54:00Z"}
        closed[604] = "2026-12-24T16:19:00Z"  # 21:49 in India.

        def details(repository, number):
            return SimpleNamespace(title="", is_merged=number == 604, closed_at=closed[number])

        def rows(now):
            midnight = local_midnight(now)
            keys = store.finished_since(midnight)
            github = SimpleNamespace(get_pr_details=details)
            return finished_rows(finished_facts(keys, github, midnight, {}), Translator().text)

        at_2359 = datetime(2026, 12, 24, 18, 29, tzinfo=timezone.utc)
        assert [(row["pr_number"], row["statusLine"]) for row in rows(at_2359)] == [
            (604, "Merged 21:49"),
            (603, "Closed 21:24"),
        ]
        assert {(r["group"], r["step"]) for r in rows(at_2359)} == {("finished", "merge")}
        assert rows(at_2359 + timedelta(minutes=2)) == []
    finally:
        store.close()
        monkeypatch.undo()
        time.tzset()


def test_finished_rows_are_read_once_and_wait_for_github():
    relay, view_model = make(Phase.done)
    relay.finished_since.return_value = [(REPO, 57)]
    relay.get_pr_details.side_effect = GitHubUnavailable()
    view_model.refresh()
    assert view_model.finished == []
    relay.get_pr_details.side_effect = None
    now = datetime.now(timezone.utc).isoformat()
    relay.get_pr_details.return_value = relay.pr._replace(is_merged=True, closed_at=now)
    view_model.refresh()
    relay.get_pr_details.reset_mock()
    view_model.refresh()
    assert [row["pr_number"] for row in view_model.finished] == [57]
    relay.get_pr_details.assert_not_called()


def test_the_count_and_the_finished_list_move_without_a_new_phase(monkeypatch):
    view_model, relay = shown(Phase.ci_pending)
    timer = view_model._facts_timer
    assert (timer.isActive(), timer.isSingleShot(), timer.interval()) == (True, True, 60_000)
    done = Check("detekt", "2", HEAD, CheckConclusion.success)
    relay.get_check_state.return_value = Checks(HEAD, (*relay.checks.results, done))
    timer.stop()
    timer.timeout.emit()
    assert line(view_model) == "Waiting for CI · 2 of 2 checks done"
    assert timer.isActive()

    timer.stop()
    relay.list_active.return_value = []
    relay.finished_since.return_value = [(REPO, 57)]
    now = datetime.now(timezone.utc)
    relay.get_pr_details.return_value = relay.pr._replace(is_merged=True, closed_at=now.isoformat())
    view_model.refresh()
    assert (len(view_model.finished), timer.isActive()) == (1, True)
    timer.stop()
    monkeypatch.setattr(review_groups, "local_midnight", lambda at: now + timedelta(minutes=1))
    timer.timeout.emit()
    assert (view_model.finished, timer.isActive()) == ([], False)


def test_nothing_is_asked_again_without_a_count_or_a_finished_row():
    view_model, _ = shown(Phase.ready_to_merge, rounds=0)
    assert not view_model._facts_timer.isActive()
