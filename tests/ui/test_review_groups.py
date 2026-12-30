"""Reviews puts each pull request in a group and says in one line what goes on with it."""

import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from PySide6.QtTest import QTest

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from tests.ui.test_reviews_viewmodel import (
    BLOCKED_LINES,
    HEAD,
    REPO,
    STOPPED,
    Check,
    Checks,
    live_step,
    make,
    set_live,
)

STEP5, HY4 = "opencode-go/step-5", "opencode-go/hy4"
C, R, A, F, M, B = (
    Phase.ci_pending,
    Phase.review_needed,
    Phase.awaiting_verdict,
    Phase.changes_requested,
    Phase.ready_to_merge,
    Phase.blocked,
)


def shown(phase, *, rounds=1, autopilot=True, **changes):
    """The row of one pull request, and what it was made from."""
    relay, view_model = make(phase, autopilot=autopilot, review_models=(STEP5,), fix_models=(HY4,))
    record = replace(relay.record, review_rounds=rounds, title="Add fox pet", **changes)
    relay.list_active.return_value = [record]
    relay.last_model.return_value = STEP5
    view_model.refresh()
    return view_model.items[0], view_model, relay


@pytest.mark.parametrize(
    ("phase", "autopilot", "group", "step"),
    [
        (C, True, "inProgress", "ci"),
        (Phase.ci_failed, True, "inProgress", "fix"),
        (R, True, "inProgress", "review"),
        (A, True, "inProgress", "review"),
        (F, True, "inProgress", "fix"),
        (M, True, "needsYou", "merge"),
        (B, True, "needsYou", "ci"),
        (C, False, "inProgress", "ci"),
        (R, False, "needsYou", "review"),
        (F, False, "needsYou", "fix"),
    ],
)
def test_the_owner_decides_the_group_and_the_phase_the_step(phase, autopilot, group, step):
    item, _, _ = shown(phase, autopilot=autopilot)
    assert (item["group"], item["step"]) == (group, step)


def test_a_ready_row_names_the_approver():
    item, view_model, relay = shown(M, rounds=0)
    assert item["statusLine"] == "CI passed · approved by step-5 in round 1"
    relay.last_model.return_value = HY4  # The owner recorded the approval.
    view_model.refresh()
    assert view_model.items[0]["statusLine"] == "CI passed · approved in round 1"


def test_a_ready_row_carries_what_the_merge_dialog_shows():
    item, view_model, relay = shown(M, rounds=0)
    merge = {
        "base": "develop",
        "approvedBy": "step-5",
        "round": 1,
        "checks": 2,
        "checksText": "2 of 2 checks passed",
        "checksTone": "",
        "ready": True,
    }
    assert item["merge"] == merge
    relay.get_check_state.side_effect = GitHubUnavailable()
    view_model.refresh()
    relay.get_check_state.side_effect = None
    view_model.mergeOpened(REPO, 56)
    assert view_model.items[0]["merge"]["checksText"] == "2 of 2 checks passed"
    assert view_model.items[0]["merge"]["ready"] is True
    relay.get_pr_details.side_effect = GitHubUnavailable()
    relay.last_model.return_value = HY4
    view_model._facts, view_model._required_checks = {}, {}
    view_model.refresh()
    assert view_model.items[0]["merge"] == {
        "base": "",
        "approvedBy": "",
        "round": 1,
        "checks": 0,
        "checksText": "GitHub can't be reached",
        "checksTone": "warning",
        "ready": False,
    }


def test_a_ready_row_names_the_checks_that_never_ran_or_failed():
    relay, view_model = make(
        M,
        required_checks={REPO: ("unit-tests", "detekt", "lint", "deploy", "No such check")},
    )
    relay.list_active.return_value = [replace(relay.record, title="T")]
    relay.get_check_state.return_value = Checks(
        HEAD,
        (
            Check("unit-tests", "1", HEAD, CheckConclusion.success),
            Check("detekt", "2", HEAD, CheckConclusion.success),
            Check("lint", "3", HEAD, CheckConclusion.success),
            Check("deploy", "4", HEAD, CheckConclusion.success),
        ),
    )
    view_model.refresh()
    merge = view_model.items[0]["merge"]
    assert merge["checksText"] == '4 of 5 passed · "No such check" never ran'
    assert (merge["checksTone"], merge["ready"]) == ("warning", False)

    relay.get_check_state.return_value = Checks(
        HEAD,
        (
            Check("unit-tests", "1", HEAD, CheckConclusion.success),
            Check("detekt", "2", HEAD, CheckConclusion.failure),
            Check("lint", "3", HEAD, CheckConclusion.success),
            Check("deploy", "4", HEAD, CheckConclusion.success),
            Check("No such check", "5", HEAD, CheckConclusion.success),
        ),
    )
    view_model.refresh()
    merge = view_model.items[0]["merge"]
    assert merge["checksText"] == '4 of 5 passed · "detekt" failed'
    assert (merge["checksTone"], merge["ready"]) == ("warning", False)


def test_a_ready_row_says_when_github_cannot_be_reached():
    relay, view_model = make(M)
    relay.list_active.return_value = [replace(relay.record, title="T")]
    relay.get_check_state.side_effect = GitHubUnavailable()
    view_model.refresh()
    merge = view_model.items[0]["merge"]
    assert merge["checksText"] == "GitHub can't be reached"
    assert (merge["checksTone"], merge["ready"]) == ("warning", False)
    assert merge["base"] == "develop"


def test_opening_the_merge_window_forgets_checks_that_passed_before():
    _, vm, relay = shown(M)
    relay.get_check_state.return_value = relay.checks._replace(results=relay.checks.results[:1])
    vm.mergeOpened(REPO, 56)
    merge = vm.items[0]["merge"]
    assert merge["checksText"] == '1 of 2 passed · "detekt" never ran' and not merge["ready"]


def test_opening_the_merge_window_says_checking_until_its_read_answers():
    _, vm, relay = shown(M)
    answer = threading.Event()
    relay.get_check_state.side_effect = lambda *a: (answer.wait(5), relay.checks)[1]
    vm._refresh_async = True
    vm.mergeOpened(REPO, 56)
    merge = vm.items[0]["merge"]
    assert merge["checksText"] == "Checking…" and merge["ready"] is False
    answer.set()
    while vm._facts_thread is not None:
        QTest.qWait(10)


def test_a_blocked_row_says_why():
    item, _, _ = shown(B, rounds=3, blocked_reason="review_rounds_exhausted")
    assert item["statusLine"] == "Blocked: it still has an open point after 3 review rounds"
    assert item["step"] == "review"
    line = BLOCKED_LINES["ci_infrastructure"]
    assert shown(B)[0]["statusLine"] == f"Blocked: {line}"


@pytest.mark.parametrize(
    ("kind", "phase", "line"),
    [
        ("fix", F, "hy4 is fixing 1 point from round 1 · 6 s ago"),
        ("fix_ci", Phase.ci_failed, "hy4 is fixing the failing checks · 6 s ago"),
        ("review", R, "hy4 is reviewing round 2 · 6 s ago"),
    ],
)
def test_a_running_row_says_what_the_model_does(monkeypatch, kind, phase, line):
    _, view_model, _ = shown(phase)
    at = datetime.now(timezone.utc) - timedelta(seconds=6.2)
    set_live(monkeypatch, replace(live_step(kind, HY4), at=at))
    view_model._poll_live_reviewer()
    view_model._live_timer.stop()
    item = view_model.items[0]
    assert (item["statusLine"], item["group"]) == (line, "inProgress")
    assert item["step"] == kind.removesuffix("_ci")


def test_a_row_that_gitkeeper_does_not_work_on_says_what_to_do():
    assert shown(R, autopilot=False)[0]["statusLine"] == STOPPED
    assert shown(C)[0]["statusLine"] == "Waiting for CI · 1 of 2 checks done"


def test_a_change_during_a_read_shows_without_another_refresh(monkeypatch, tmp_path):
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    relay, _ = make(R)
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(replace(relay.record, title="T"))
    view_model = ReviewsViewModel(relay, store, {}, {}, autopilot_enabled=True, refresh_async=True)
    reading, go_on, build = threading.Event(), threading.Event(), view_model._build_items

    def slow_build(opened):
        data = build(opened)
        reading.set()
        go_on.wait(5)
        return data

    monkeypatch.setattr(view_model, "_build_items", slow_build)
    try:
        view_model.refresh()
        assert reading.wait(5)
        store.put(replace(relay.record, title="T", phase=M))
        assert view_model.refresh() is False
        go_on.set()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and view_model.youCount == 0:
            QTest.qWait(10)
        assert [item["phase"] for item in view_model.items] == ["ready_to_merge"]
    finally:
        store.close()
