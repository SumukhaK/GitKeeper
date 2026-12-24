"""Reviews puts each pull request in a group and says in one line what goes on with it."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.state import Phase
from tests.ui.test_reviews_viewmodel import (
    BLOCKED_LINES,
    HEAD,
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
POINTS = ["A test that uses the real review, not a fake one.", "A lock test on two threads."]
ASKED = (
    f"GitKeeper {{by}} · {HEAD}\n\nVERDICT: CHANGES_REQUESTED\n"
    "WORKER PROMPT:\nPlease fix:\n1. A test that uses the real review,\n   not a fake one.\n"
    "2. A lock test on two threads.\n"
)


def shown(phase, *, rounds=1, by="autopilot review · " + STEP5, autopilot=True, **changes):
    """The row of one pull request, and what it was made from."""
    relay, view_model = make(phase, autopilot=autopilot, review_models=(STEP5,), fix_models=(HY4,))
    record = replace(relay.record, review_rounds=rounds, title="Add fox pet", **changes)
    relay.list_active.return_value = [record]
    relay.last_model.return_value = STEP5
    relay.get_pr_details.return_value = relay.pr._replace(
        changed_files=4, additions=133, deletions=9
    )
    relay.get_pr_comments.return_value = ("Looks good.", ASKED.format(by=by), "Thanks!")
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


def test_a_ready_row_names_the_approver_and_the_size():
    item, view_model, relay = shown(M, rounds=0)
    assert item["statusLine"] == "CI passed · approved by step-5 in round 1 · 4 files, +133 −9"
    relay.last_model.return_value = HY4  # The owner recorded the approval.
    relay.get_pr_details.side_effect = GitHubUnavailable()
    view_model.refresh()
    assert view_model.items[0]["statusLine"] == "CI passed · approved in round 1"


def test_a_blocked_row_says_why():
    item, _, _ = shown(B, rounds=3, blocked_reason="review_rounds_exhausted")
    assert item["statusLine"] == "Blocked: it still has an open point after 3 review rounds"
    assert item["step"] == "review"
    line = BLOCKED_LINES["ci_infrastructure"]
    assert shown(B)[0]["statusLine"] == f"Blocked: {line}"


def test_a_row_that_waits_for_ci_counts_the_checks():
    item, view_model, relay = shown(C)
    assert item["statusLine"] == "Waiting for CI · 1 of 2 checks done"
    running = Check("detekt", "2", HEAD, CheckConclusion.action_required)
    relay.get_check_state.return_value = Checks(HEAD, (*relay.checks.results, running))
    view_model.refresh()
    assert view_model.items[0]["statusLine"] == "Waiting for CI · 1 of 2 checks done"
    relay.get_check_state.side_effect = GitHubUnavailable()
    view_model.refresh()
    assert view_model.items[0]["statusLine"] == "Waiting for CI"


@pytest.mark.parametrize(
    ("kind", "phase", "line"),
    [
        ("fix", F, "hy4 is fixing 2 points from round 1 · 6 s ago"),
        ("fix_ci", Phase.ci_failed, "hy4 is fixing the failing checks · 6 s ago"),
        ("review", R, "hy4 is reviewing round 2 · 6 s ago"),
    ],
)
def test_a_running_row_says_what_the_model_does(monkeypatch, kind, phase, line):
    _, view_model, _ = shown(phase)
    step = live_step(kind, HY4)
    step.at = datetime.now(timezone.utc) - timedelta(seconds=6.2)
    set_live(monkeypatch, step)
    view_model._poll_live_reviewer()
    view_model._live_timer.stop()
    item = view_model.items[0]
    assert (item["statusLine"], item["group"]) == (line, "inProgress")
    assert item["step"] == kind.removesuffix("_ci")


def test_a_row_that_gitkeeper_does_not_work_on_says_what_to_do():
    assert shown(R, autopilot=False)[0]["statusLine"] == STOPPED


def test_the_asked_points_are_a_list_under_their_round():
    item, _, _ = shown(F)
    assert (item["asksHeading"], item["asks"]) == ("Round 1 · step-5 asked for", POINTS)
    item, _, _ = shown(F, by="review · recorded by the owner")
    assert (item["asksHeading"], item["asks"]) == ("Round 1 · the review asked for", POINTS)
    item, _, _ = shown(R, rounds=0)
    assert (item["asksHeading"], item["asks"]) == ("", [])
