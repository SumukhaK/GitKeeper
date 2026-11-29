import sqlite3
from dataclasses import replace

import pytest

from gitkeeper.queue.errors import GitHubUnavailable, MergeRefused, StorageUnavailable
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


def make(phase=Phase.review_needed, *, templates=None, required_checks=None):
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    relay = FakeRelay(phase)
    view_model = ReviewsViewModel(
        relay,
        relay,
        TEMPLATES if templates is None else templates,
        {REPO: CHECKS} if required_checks is None else required_checks,
    )
    return relay, view_model


@pytest.mark.parametrize(
    ("phase", "actions", "waiting"),
    [
        (Phase.ci_pending, [], False),
        (Phase.ci_failed, ["ci_fix_prompt"], False),
        (Phase.review_needed, ["review_packet"], True),
        (Phase.awaiting_verdict, ["review_packet", "submit_verdict"], True),
        (Phase.changes_requested, [], False),
        (Phase.ready_to_merge, ["merge"], False),
        (Phase.blocked, ["reset"], False),
    ],
)
def test_refresh_projects_items_actions_and_review_waiting(phase, actions, waiting):
    _, view_model = make(phase)

    assert view_model.refresh() is True

    assert view_model.items == [
        {
            "repository": REPO,
            "pr_number": 56,
            "title": "Add fox pet",
            "head_sha": HEAD,
            "phase": phase.value,
            "review_rounds": 1,
            "ci_attempts": 2,
            "allowed_actions": actions,
        }
    ]
    assert view_model.review_waiting is waiting
    assert view_model.error_message == ""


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


def test_review_packet_builds_packet_and_marks_awaiting_verdict():
    relay, view_model = make()

    packet = view_model.review_packet(REPO, 56)

    assert "Review this:" in packet
    assert "Issue #59: R14 Reviews QML" in packet
    assert "Pull request #56: Add fox pet" in packet
    assert "unit-tests: failure" in packet
    assert "+ fox spirit" in packet
    assert relay.record.phase is Phase.awaiting_verdict
    assert view_model.error_message == ""


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("review_packet", (REPO, 56)),
        ("submit_verdict", (REPO, 56, APPROVE)),
        ("ci_fix_prompt", (REPO, 56)),
        ("merge", (REPO, 56)),
        ("reset", (REPO, 56)),
    ],
)
def test_every_pr_slot_refuses_a_missing_pr(method, args):
    relay, view_model = make()
    relay.records = []

    assert getattr(view_model, method)(*args) in ("", False)

    assert view_model.error_message == "The pull request was not found."


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("review_packet", (REPO, 56)),
        ("submit_verdict", (REPO, 56, APPROVE)),
        ("ci_fix_prompt", (REPO, 56)),
        ("merge", (REPO, 56)),
        ("reset", (REPO, 56)),
    ],
)
def test_every_pr_slot_refuses_an_illegal_phase(method, args):
    relay, view_model = make(Phase.ci_pending)

    assert getattr(view_model, method)(*args) in ("", False)

    assert relay.record.phase is Phase.ci_pending
    assert relay.comments == []
    assert relay.merges == []
    assert view_model.error_message


@pytest.mark.parametrize("failure", ["stale", "github", "store"])
def test_review_packet_refuses_stale_github_and_store_failures(failure):
    relay, view_model = make()
    if failure == "stale":
        relay.pr = replace(relay.pr, head_sha=NEW_HEAD)
    elif failure == "github":
        relay.errors["get_pr_diff"] = GitHubUnavailable()
    else:
        relay.errors["put"] = StorageUnavailable()

    assert view_model.review_packet(REPO, 56) == ""

    assert relay.record.phase is Phase.review_needed
    assert view_model.error_message


def test_submit_verdict_approval_comments_and_records_reviewed_head():
    relay, view_model = make(Phase.awaiting_verdict)

    assert view_model.submit_verdict(REPO, 56, APPROVE) == ""

    assert relay.comments == [(REPO, 56, APPROVE)]
    assert relay.record.phase is Phase.ready_to_merge
    assert relay.record.reviewed_sha == HEAD


@pytest.mark.parametrize(
    ("rounds", "phase", "reason"),
    [(0, Phase.changes_requested, None), (2, Phase.blocked, "review_rounds_exhausted")],
)
def test_submit_verdict_changes_returns_and_stores_worker_prompt(rounds, phase, reason):
    relay, view_model = make(Phase.awaiting_verdict)
    relay.record = replace(relay.record, review_rounds=rounds)
    relay.records = [relay.record]

    prompt = view_model.submit_verdict(REPO, 56, CHANGES)

    assert "Fix PR 56 on feature/fox: Fix the fox." in prompt
    assert relay.comments == [(REPO, 56, CHANGES)]
    assert relay.prompt == prompt
    assert relay.record.phase is phase
    assert relay.record.review_rounds == rounds + 1
    assert relay.record.blocked_reason == reason


@pytest.mark.parametrize("failure", ["parse", "stale", "comment", "store", "template"])
def test_submit_verdict_refusals_never_record_a_verdict(failure):
    relay, view_model = make(Phase.awaiting_verdict)
    text = CHANGES
    if failure == "parse":
        text = "not a verdict"
    elif failure == "stale":
        relay.pr = replace(relay.pr, head_sha=NEW_HEAD)
    elif failure == "comment":
        relay.errors["post_pr_comment"] = GitHubUnavailable()
    elif failure == "store":
        relay.errors["put"] = StorageUnavailable()
    else:
        templates = {key: value for key, value in TEMPLATES.items() if key != "changes"}
        relay, view_model = make(Phase.awaiting_verdict, templates=templates)

    assert view_model.submit_verdict(REPO, 56, text) == ""

    assert relay.record.phase is Phase.awaiting_verdict
    assert view_model.error_message
    if failure != "store":
        assert relay.comments == []


def test_ci_fix_prompt_uses_injected_checks_annotations_and_attempt():
    relay, view_model = make(Phase.ci_failed)

    prompt = view_model.ci_fix_prompt(REPO, 56)

    assert "CI-fix attempt 2 of 3" in prompt
    assert "unit-tests" in prompt
    assert "AssertionError: expected fox" in prompt
    assert "detekt" not in prompt
    assert relay.record.phase is Phase.ci_failed


@pytest.mark.parametrize("failure", ["stale", "no_failures", "missing_checks", "github"])
def test_ci_fix_prompt_refuses_invalid_or_unavailable_failures(failure):
    relay, view_model = make(Phase.ci_failed)
    checks = {REPO: CHECKS}
    if failure == "stale":
        relay.pr = replace(relay.pr, head_sha=NEW_HEAD)
    elif failure == "no_failures":
        relay.checks = replace(
            relay.checks,
            results=(replace(relay.checks.results[0], conclusion=CheckConclusion.success),),
        )
    elif failure == "missing_checks":
        checks = {}
        relay, view_model = make(Phase.ci_failed, required_checks=checks)
    else:
        relay.errors["get_check_state"] = GitHubUnavailable()

    assert view_model.ci_fix_prompt(REPO, 56) == ""

    assert view_model.error_message
    assert relay.record.phase is Phase.ci_failed


def test_merge_pins_reviewed_head_and_leaves_done_transition_to_poller():
    relay, view_model = make(Phase.ready_to_merge)

    assert view_model.merge(REPO, 56) is True

    assert relay.merges == [(REPO, 56, HEAD)]
    assert relay.record.phase is Phase.ready_to_merge


@pytest.mark.parametrize("failure", ["missing_review", "local_mismatch", "stale", "refused"])
def test_merge_refuses_unreviewed_stale_or_refused_heads(failure):
    relay, view_model = make(Phase.ready_to_merge)
    if failure == "missing_review":
        relay.record = replace(relay.record, reviewed_sha=None)
    elif failure == "local_mismatch":
        relay.record = replace(relay.record, head_sha=NEW_HEAD)
        relay.pr = replace(relay.pr, head_sha=NEW_HEAD)
    elif failure == "stale":
        relay.pr = replace(relay.pr, head_sha=NEW_HEAD)
    else:
        relay.errors["merge_pull_request"] = MergeRefused()
    relay.records = [relay.record]

    assert view_model.merge(REPO, 56) is False

    assert relay.merges == []
    assert view_model.error_message


def test_reset_clears_blocked_counters_and_state():
    relay, view_model = make(Phase.blocked)

    assert view_model.reset(REPO, 56) is True

    assert relay.record.phase is Phase.ci_pending
    assert relay.record.review_rounds == 0
    assert relay.record.ci_attempts == 0
    assert relay.record.reviewed_sha is None
    assert relay.record.blocked_reason is None


def test_reset_store_failure_is_safe_and_preserves_blocked_state():
    relay, view_model = make(Phase.blocked)
    relay.errors["put"] = StorageUnavailable()

    assert view_model.reset(REPO, 56) is False

    assert relay.record.phase is Phase.blocked
    assert view_model.error_message


def test_next_task_prompt_builds_oldest_available_task():
    _, view_model = make()

    prompt = view_model.next_task_prompt(REPO)

    assert "Task 60: R15 Config\nTask body" in prompt
    assert view_model.error_message == ""


@pytest.mark.parametrize("failure", ["none", "github", "template"])
def test_next_task_prompt_refuses_missing_or_unavailable_tasks(failure):
    relay, view_model = make()
    if failure == "none":
        relay.task = None
    elif failure == "github":
        relay.errors["next_task_issue"] = GitHubUnavailable()
    else:
        templates = {key: value for key, value in TEMPLATES.items() if key != "task"}
        relay, view_model = make(templates=templates)

    assert view_model.next_task_prompt(REPO) == ""

    assert view_model.error_message
