import sqlite3
from dataclasses import replace

import pytest

from gitkeeper.queue.errors import GitHubUnavailable, MergeRefused
from gitkeeper.queue.models import CheckConclusion
from gitkeeper.relay.state import Phase
from tests.fakes.fake_relay import CHECKS, HEAD, NEW_HEAD, REPO, FakeRelay

TEMPLATES = {
    "review": "Review this:\n<REVIEW PACKET>",
    "changes": "Fix PR <PR_NUMBER> on <BRANCH>: <WORKER PROMPT from the reviewer's verdict block>",
    "task": "Task <ISSUE_NUMBER>: <ISSUE_TITLE>\n<ISSUE_BODY>",
}
APPROVE = "VERDICT: APPROVE"
CHANGES = "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the fox."
R = Phase.review_needed
A = Phase.awaiting_verdict
C = Phase.ci_failed
M = Phase.ready_to_merge
B = Phase.blocked
ACTIONS = {
    Phase.ci_failed: ["ci_fix_prompt"],
    R: ["review_packet"],
    A: ["review_packet", "submit_verdict"],
    M: ["merge"],
    B: ["reset"],
}
PR_SLOTS = ("review_packet", "submit_verdict", "ci_fix_prompt", "merge", "reset")


def make(phase=R, *, templates=None, required_checks=None):
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    relay = FakeRelay(phase)
    templates = TEMPLATES if templates is None else templates
    checks = {REPO: CHECKS} if required_checks is None else required_checks
    return relay, ReviewsViewModel(relay, relay, templates, checks)


def call(view_model, method, text=CHANGES):
    args = (REPO, 56, text) if method == "submit_verdict" else (REPO, 56)
    return getattr(view_model, method)(*args)


@pytest.mark.parametrize("phase", list(Phase))
def test_refresh_projects_items_actions_and_review_waiting(phase):
    _, view_model = make(phase)
    assert view_model.refresh() is True
    item = view_model.items[0]
    assert tuple(item.values()) == (
        REPO,
        56,
        "Add fox pet",
        HEAD,
        phase.value,
        1,
        2,
        ACTIONS.get(phase, []),
    )
    assert view_model.review_waiting is (phase in (R, A))


@pytest.mark.parametrize("method", ["list_active", "get_pr_details"])
def test_refresh_failure_preserves_items_and_hides_exception_text(method):
    relay, view_model = make()
    view_model.refresh()
    relay.errors[method] = (
        sqlite3.Error("secret database detail") if method == "list_active" else GitHubUnavailable()
    )
    assert view_model.refresh() is False
    assert view_model.items[0]["pr_number"] == 56
    assert "secret database detail" not in view_model.error_message
    assert view_model.error_message


@pytest.mark.parametrize("method", PR_SLOTS)
@pytest.mark.parametrize("missing", [False, True])
def test_every_pr_slot_refuses_missing_pr_or_illegal_phase(method, missing):
    relay, view_model = make(Phase.ci_pending)
    if missing:
        relay.records = []
    assert call(view_model, method) in ("", False)
    assert relay.record.phase is Phase.ci_pending
    assert relay.comments == [] and relay.merges == []
    assert view_model.error_message


@pytest.mark.parametrize(
    ("method", "phase"),
    [("review_packet", R), ("submit_verdict", A), ("ci_fix_prompt", C), ("merge", M)],
)
def test_remote_slots_refuse_a_stale_head(method, phase):
    relay, view_model = make(phase)
    relay.pr.head_sha = NEW_HEAD
    assert call(view_model, method) in ("", False)
    assert relay.comments == [] and relay.merges == []
    assert view_model.error_message


def test_every_slot_success_path():
    relay, view_model = make()
    packet = view_model.review_packet(REPO, 56)
    assert "Issue #59: R14 Reviews QML" in packet and "+ fox spirit" in packet
    assert "unit-tests: failure" in packet and relay.record.phase is A
    relay, view_model = make(A)
    assert view_model.submit_verdict(REPO, 56, APPROVE) == ""
    assert relay.comments == [(REPO, 56, APPROVE)]
    assert relay.record.phase is M and relay.record.reviewed_sha == HEAD
    relay, view_model = make(A)
    relay.record = replace(relay.record, review_rounds=2)
    relay.records = [relay.record]
    prompt = view_model.submit_verdict(REPO, 56, CHANGES)
    assert "Fix PR 56 on feature/fox: Fix the fox." in prompt
    assert relay.prompt == prompt and relay.comments == [(REPO, 56, CHANGES)]
    assert relay.record.phase is B and relay.record.blocked_reason == "review_rounds_exhausted"
    relay, view_model = make(C)
    prompt = view_model.ci_fix_prompt(REPO, 56)
    assert "CI-fix attempt 2 of 3" in prompt and "AssertionError: expected fox" in prompt
    assert relay.record.phase is C
    relay, view_model = make(M)
    assert view_model.merge(REPO, 56) is True
    assert relay.merges == [(REPO, 56, HEAD)] and relay.record.phase is M
    relay, view_model = make(B)
    assert view_model.reset(REPO, 56) is True
    assert (relay.record.phase, relay.record.review_rounds, relay.record.ci_attempts) == (
        Phase.ci_pending,
        0,
        0,
    )
    assert relay.record.reviewed_sha is None and relay.record.blocked_reason is None
    _, view_model = make()
    assert "Task 60: R15 Config\nTask body" in view_model.next_task_prompt(REPO)


REFUSALS = {
    "packet_github": ("review_packet", R, "get_pr_diff"),
    "packet_store": ("review_packet", R, "put"),
    "verdict_parse": ("submit_verdict", A, "parse"),
    "verdict_comment": ("submit_verdict", A, "post_pr_comment"),
    "verdict_store": ("submit_verdict", A, "put"),
    "verdict_template": ("submit_verdict", A, "changes"),
    "ci_no_failures": ("ci_fix_prompt", C, "no_failures"),
    "ci_missing_checks": ("ci_fix_prompt", C, "missing_checks"),
    "merge_missing_review": ("merge", M, "missing_review"),
    "merge_local_mismatch": ("merge", M, "local_mismatch"),
    "merge_refused": ("merge", M, "merge_pull_request"),
    "reset_store": ("reset", B, "put"),
    "next_none": ("next_task_prompt", R, "none"),
    "next_github": ("next_task_prompt", R, "next_task_issue"),
    "next_template": ("next_task_prompt", R, "task"),
}


@pytest.mark.parametrize("case", REFUSALS)
def test_failures_are_refused_without_leaking_exception_text(case):
    method, phase, failure = REFUSALS[case]
    relay, view_model = make(phase)
    text = "not a verdict" if failure == "parse" else CHANGES
    if failure in ("changes", "task"):
        view_model = make(phase, templates={k: v for k, v in TEMPLATES.items() if k != failure})[1]
    elif failure == "missing_checks":
        view_model = make(phase, required_checks={})[1]
    elif failure == "no_failures":
        relay.checks.results = (
            replace(relay.checks.results[0], conclusion=CheckConclusion.success),
        )
    elif failure == "missing_review":
        relay.record = replace(relay.record, reviewed_sha=None)
        relay.records = [relay.record]
    elif failure == "local_mismatch":
        relay.record = replace(relay.record, head_sha=NEW_HEAD)
        relay.pr.head_sha = NEW_HEAD
        relay.records = [relay.record]
    elif failure == "none":
        relay.task = None
    elif failure == "put":
        relay.errors[failure] = sqlite3.Error("secret storage detail")
    else:
        relay.errors[failure] = (
            MergeRefused() if failure == "merge_pull_request" else GitHubUnavailable()
        )

    assert call(view_model, method, text) in ("", False)
    assert relay.record.phase is phase
    assert relay.merges == []
    assert "secret storage detail" not in view_model.error_message
    assert view_model.error_message
    if failure in ("parse", "changes", "post_pr_comment"):
        assert relay.comments == []
