import logging
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState
from gitkeeper.queue.errors import (
    GitHubResponseError,
    GitHubUnavailable,
    MergeRefused,
    PullRequestNotFound,
    StaleHead,
)
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.github_reads import IssueDetails, pr_details
from gitkeeper.relay.issue_close import close_linked_issue
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.verdict import VerdictError

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
SCOPE = "## Re-review scope"
APPROVE = "PROOF:\n- It works | shown | pytest: 3 passed\n\nVERDICT: APPROVE"
CHANGES = "No.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Add the test."
STEP_5 = "opencode-go/step-5"
worker_prompt = "Fix the fox."


def make(
    phase=Phase.review_needed,
    *,
    stored_prompt=worker_prompt,
    head=HEAD,
    required=("unit-tests",),
    review_status=(),
):
    relay = Mock()
    record = PrRecord(REPO, 56, head, phase, 1, 2, None, None)
    relay.record = record
    relay.get.return_value = record
    relay.list_active.return_value = [] if phase is Phase.done else [record]
    relay.stored_prompt = stored_prompt
    relay.get_prompt.return_value = stored_prompt
    relay.pr = Mock(
        head_sha=head,
        head_ref="feature/fox",
        base_ref="develop",
        is_open=True,
        is_merged=False,
    )
    relay.merge_pull_request.return_value = "d" * 40

    def put(rec, *, worker_prompt=None):
        relay.record = relay.get.return_value = rec
        if worker_prompt is not None:
            relay.stored_prompt = worker_prompt
        relay.get_prompt.return_value = relay.stored_prompt

    relay.put.side_effect = put
    relay.get_pr_details.return_value = relay.pr
    relay.get_pr_comments.return_value = ()
    relay.last_reviewed.return_value = ""
    if required:
        relay.get_check_state.return_value = CheckState(
            head,
            tuple(required),
            tuple(
                CheckResult(name, str(index), head, CheckConclusion.success)
                for index, name in enumerate(required, 1)
            ),
        )
    templates = {REPO: {"changes": "x", "review": "<REVIEW PACKET>"}}
    checks = {REPO: required}
    actions = RelayActions(relay, relay, templates, checks, review_status=review_status)
    return relay, actions


def test_review_packet_without_required_checks_does_not_read_checks():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    packet = actions.review_packet(REPO, 56)
    assert "+ fox" in packet
    relay.get_check_state.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_changes_prompt_returns_stored_prompt():
    relay, actions = make(stored_prompt=worker_prompt)
    assert actions.changes_prompt(REPO, 56) == worker_prompt


def test_changes_prompt_raises_when_no_prompt():
    relay, actions = make(stored_prompt=None)
    with pytest.raises(ValueError):
        actions.changes_prompt(REPO, 56)


def test_block_persists_blocked_record_with_reason():
    relay, actions = make()
    result = actions.block(REPO, 56, "manual")
    assert result is None
    assert relay.record.phase is Phase.blocked
    assert relay.record.blocked_reason == "manual"
    assert relay.put.called


@pytest.mark.parametrize(
    "prompt, phase",
    [(worker_prompt, Phase.changes_requested), ("", Phase.ci_pending), (None, Phase.ci_pending)],
)
def test_reset_goes_to_the_fix_only_with_a_stored_prompt(prompt, phase):
    relay, actions = make(phase=Phase.blocked, stored_prompt=prompt)

    actions.reset(REPO, 56)

    assert (relay.record.phase, relay.stored_prompt) == (phase, prompt)
    relay.record_event.assert_called_once_with(REPO, 56, "owner_reset", HEAD)


def test_a_refused_reset_records_no_event():
    relay, actions = make(phase=Phase.review_needed)
    with pytest.raises(ValueError):
        actions.reset(REPO, 56)
    relay.record_event.assert_not_called()


def test_an_approval_forgets_the_prompt_of_an_earlier_verdict():
    relay, actions = make(phase=Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, APPROVE)
    assert relay.stored_prompt == ""


def test_block_done_raises():
    relay, actions = make(phase=Phase.done, stored_prompt=None)
    with pytest.raises(ValueError):
        actions.block(REPO, 56, "manual")


def test_missing_record_raises_pull_request_not_found():
    relay, actions = make()
    relay.get.return_value = None
    with pytest.raises(PullRequestNotFound):
        actions.changes_prompt(REPO, 56)


def test_stale_head_raises_on_remote_record():
    relay, actions = make()
    relay.pr.head_sha = "b" * 40
    with pytest.raises(StaleHead):
        actions.submit_verdict(REPO, 56, APPROVE)


PR_URL = f"https://github.com/{REPO}/pull/56"
COMMENT_URL = f"{PR_URL}#issuecomment-9"


def opted_in(phase):
    relay, actions = make(phase, required=(), review_status=(REPO,))
    relay.pr.configure_mock(number=56, title="Fox", body="", url=PR_URL, linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    relay.post_pr_comment.return_value = COMMENT_URL
    return relay, actions


def posted(relay):
    return [
        (call.args[1], call.kwargs["state"], call.kwargs["description"], call.kwargs["target_url"])
        for call in relay.post_commit_status.call_args_list
        if call.kwargs["context"] == "gitkeeper/review"
    ]


def test_starting_a_review_posts_pending_on_the_head_sha():
    relay, actions = opted_in(Phase.review_needed)
    actions.review_packet(REPO, 56)
    assert posted(relay) == [(HEAD, "pending", "GitKeeper is reviewing", f"{PR_URL}/files")]


def test_approval_posts_success_on_the_reviewed_sha_with_the_comment_link():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, f"Meets the issue.\n\n{APPROVE}")
    assert posted(relay) == [(HEAD, "success", "Approved: Meets the issue.", COMMENT_URL)]
    assert relay.record.reviewed_sha == HEAD
    relay.finish_step.assert_called_once_with(REPO)


def test_changes_requested_posts_failure_with_the_reason():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(
        REPO, 56, "No.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Add the test."
    )
    assert posted(relay) == [(HEAD, "failure", "Changes requested: Add the test.", COMMENT_URL)]
    relay.finish_step.assert_called_once_with(REPO)


def test_a_manual_verdict_is_posted_with_an_owner_byline():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, f"Meets the issue.\n\n{APPROVE}")
    byline = f"GitKeeper review · recorded by the owner · {HEAD}"
    relay.post_pr_comment.assert_called_once_with(
        REPO,
        56,
        f"{byline}\n\nMeets the issue.\n\n{APPROVE}",
    )
    assert posted(relay) == [(HEAD, "success", "Approved: Meets the issue.", COMMENT_URL)]


def test_a_manual_changes_requested_verdict_can_be_counted_later():
    from gitkeeper.relay.verdict import count_changes_requested

    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(
        REPO, 56, "No.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Add the test."
    )
    body = relay.post_pr_comment.call_args.args[2]
    assert count_changes_requested((body,)) == 1


@pytest.fixture
def step_5_asked(tmp_path):
    """Actions over a real store, after step-5 asked for changes on PR 56."""
    relay, _ = make()
    store = RelayStore(tmp_path / "relay.sqlite3")
    actions = RelayActions(relay, store, {REPO: {"changes": "x"}}, {REPO: ()})
    store.put(PrRecord(REPO, 56, HEAD, Phase.awaiting_verdict, 0, 0, None, None))
    byline = f"GitKeeper autopilot review · {STEP_5} · {HEAD}"
    actions.submit_verdict(REPO, 56, CHANGES, byline=byline)
    assert store.asked_by(REPO, 56) == STEP_5
    yield store, actions
    store.close()


def review_again(store):
    store.put(replace(store.get(REPO, 56), phase=Phase.awaiting_verdict))


def test_a_fix_run_after_the_review_keeps_who_asked(step_5_asked):
    store, _ = step_5_asked
    store.set_last_model(REPO, 56, "opencode-go/hy4")  # What a fix run saves.
    assert store.asked_by(REPO, 56) == STEP_5


@pytest.mark.parametrize("quoted", ["", f"GitKeeper autopilot review · {STEP_5} · {HEAD}\n\n"])
def test_a_pasted_verdict_clears_who_asked(step_5_asked, quoted):
    store, actions = step_5_asked
    review_again(store)
    actions.submit_verdict(REPO, 56, quoted + CHANGES)
    assert store.get(REPO, 56).phase is Phase.changes_requested
    assert store.asked_by(REPO, 56) == ""


def test_an_approval_clears_who_asked(step_5_asked):
    store, actions = step_5_asked
    review_again(store)
    byline = f"GitKeeper autopilot review · {STEP_5} · {HEAD}"
    actions.submit_verdict(REPO, 56, APPROVE, byline=byline)
    assert store.asked_by(REPO, 56) == ""


def test_the_summary_skips_the_byline():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, f"Fine.\n\n{APPROVE}", byline="GitKeeper autopilot")
    relay.post_pr_comment.assert_called_once_with(
        REPO, 56, f"GitKeeper autopilot\n\nFine.\n\n{APPROVE}"
    )
    assert posted(relay)[0][2] == "Approved: Fine."


def test_a_review_without_a_verdict_posts_error():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.review_failed(REPO, 56, "all review models resting")
    assert relay.record.phase is Phase.review_needed
    assert posted(relay) == [
        (HEAD, "error", "Review did not finish: all review models resting", f"{PR_URL}/files")
    ]


def test_re_review_sends_an_awaiting_pr_back_to_the_review_queue():
    relay, actions = make(Phase.awaiting_verdict)
    assert actions.re_review(REPO, 56) is True
    assert relay.record.phase is Phase.review_needed
    assert relay.record.review_rounds == 1


def test_re_review_refuses_a_pr_not_awaiting_a_verdict():
    relay, actions = make(Phase.review_needed)
    with pytest.raises(ValueError):
        actions.re_review(REPO, 56)
    assert relay.record.phase is Phase.review_needed


def test_blocking_a_started_review_posts_error():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.block(REPO, 56, "review_unreadable")
    assert posted(relay) == [
        (HEAD, "error", "Review did not finish: review_unreadable", f"{PR_URL}/files")
    ]


def test_blocking_outside_a_review_leaves_the_status_alone():
    relay, actions = opted_in(Phase.changes_requested)
    actions.block(REPO, 56, "worker_no_progress")
    relay.post_commit_status.assert_not_called()


def test_repositories_not_opted_in_get_no_status():
    relay, actions = make(Phase.review_needed, required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url=PR_URL, linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    actions.review_packet(REPO, 56)
    actions.submit_verdict(REPO, 56, APPROVE)
    relay.post_commit_status.assert_not_called()


BASE = "b" * 40


def test_review_packet_diff_is_pinned_to_the_stored_head():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.pr.base_sha = BASE
    relay.get_commit_diff.return_value = "+ fox"
    packet, head = actions.pinned_review_packet(REPO, 56)
    assert head == HEAD and f"head {HEAD}" in packet
    relay.get_commit_diff.assert_called_once_with(REPO, BASE, HEAD)


def test_verdict_for_an_older_head_is_refused_before_anything_is_posted():
    relay, actions = opted_in(Phase.awaiting_verdict)
    with pytest.raises(StaleHead):
        actions.submit_verdict(REPO, 56, APPROVE, "c" * 40)
    relay.post_pr_comment.assert_not_called()
    assert posted(relay) == []
    assert relay.record.phase is Phase.awaiting_verdict


def test_verdict_for_the_reviewed_head_is_recorded():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, APPROVE, HEAD)
    assert relay.record.reviewed_sha == HEAD


def ready_to_merge(*, required=("unit-tests",)):
    relay, actions = make(Phase.ready_to_merge, required=required)
    relay.record = replace(relay.record, reviewed_sha=HEAD)
    relay.get.return_value = relay.record
    return relay, actions


def test_a_merge_takes_the_pull_request_off_the_list_at_once():
    relay, actions = ready_to_merge()

    assert actions.merge(REPO, 56) == "Merged #56 into develop (ddddddd)"

    relay.get_check_state.assert_called_once_with(REPO, 56, HEAD, ("unit-tests",))
    relay.merge_pull_request.assert_called_once_with(REPO, 56, expected_head_sha=HEAD)
    relay.record_merge.assert_called_once_with(REPO, 56)
    assert relay.record.phase is Phase.done


@pytest.mark.parametrize(
    "results",
    [
        (CheckResult("unit-tests", "1", HEAD, CheckConclusion.success),),
        (
            CheckResult("unit-tests", "1", HEAD, CheckConclusion.success),
            CheckResult("lint", "2", HEAD, CheckConclusion.failure),
        ),
    ],
)
def test_merge_refuses_while_a_required_check_is_missing_or_failed(results):
    relay, actions = ready_to_merge(required=("unit-tests", "lint"))
    relay.get_check_state.return_value = CheckState(HEAD, ("unit-tests", "lint"), results)

    with pytest.raises(ValueError):
        actions.merge(REPO, 56)

    relay.merge_pull_request.assert_not_called()
    assert relay.record.phase is Phase.ready_to_merge


def test_merge_refuses_when_github_cannot_be_reached():
    relay, actions = ready_to_merge()
    relay.get_check_state.side_effect = GitHubUnavailable()

    with pytest.raises(GitHubUnavailable):
        actions.merge(REPO, 56)

    relay.merge_pull_request.assert_not_called()
    assert relay.record.phase is Phase.ready_to_merge


def test_a_refused_merge_leaves_the_pull_request_ready():
    relay, actions = ready_to_merge()
    relay.merge_pull_request.side_effect = MergeRefused()

    with pytest.raises(MergeRefused):
        actions.merge(REPO, 56)

    assert relay.record.phase is Phase.ready_to_merge
    relay.put.assert_not_called()
    relay.record_merge.assert_not_called()


def pr_payload(*, body="Closes #548", base_ref="develop", is_merged=True):
    return {
        "number": 56,
        "title": "Fix the fox",
        "body": body,
        "html_url": PR_URL,
        "state": "closed" if is_merged else "open",
        "merged": is_merged,
        "draft": False,
        "head": {"sha": HEAD, "ref": "feature/548", "repo": {"full_name": REPO}},
        "base": {"sha": BASE, "ref": base_ref},
        "user": {"login": "SumukhaK"},
        "merge_commit_sha": "d" * 40,
    }


def issue_closing(relay, monkeypatch, *, base_ref="develop", body="Closes #548", failure=None):
    relay.get_pr_details.side_effect = [
        pr_details(pr_payload(body=body, base_ref=base_ref, is_merged=False), 56),
        pr_details(pr_payload(body=body, base_ref=base_ref), 56),
    ]
    relay.integration_branch.return_value = "develop"
    relay.default_branch.return_value = "main"
    relay.get_issue.return_value = IssueDetails(548, "Task", "", True)
    relay.close_issue.side_effect = failure
    monkeypatch.setattr(
        "gitkeeper.relay.actions.close_issues",
        lambda github, merged: [close_linked_issue(github, *key) for key in merged],
    )


@pytest.mark.parametrize("body", ["Closes #548", "Fixes #548", "Resolves #548"])
def test_a_merge_by_gitkeeper_closes_the_linked_issue(monkeypatch, body):
    relay, actions = ready_to_merge()
    issue_closing(relay, monkeypatch, body=body)
    assert actions.merge(REPO, 56) == "Merged #56 into develop (ddddddd)"
    relay.post_issue_comment.assert_called_once_with(
        REPO, 548, f"Closed by PR #56: merged into develop as {'d' * 40}."
    )
    relay.close_issue.assert_called_once_with(REPO, 548)


def test_a_merge_into_the_default_branch_closes_no_issue(monkeypatch):
    relay, actions = ready_to_merge()
    issue_closing(relay, monkeypatch, base_ref="main")
    assert actions.merge(REPO, 56) == "Merged #56 into main (ddddddd)"
    relay.post_issue_comment.assert_not_called()
    relay.close_issue.assert_not_called()


def test_a_failed_issue_close_does_not_undo_the_merge(monkeypatch, caplog):
    relay, actions = ready_to_merge()
    issue_closing(relay, monkeypatch, failure=GitHubUnavailable())
    with caplog.at_level(logging.WARNING):
        assert actions.merge(REPO, 56) == "Merged #56 into develop (ddddddd)"
    assert relay.record.phase is Phase.done
    assert f"Could not close the issue linked to {REPO}#56" in caplog.text


def infra_checks(relay, runs):
    """Three jobs on the head: 11 failed, 12 passed, 13 cancelled; runs maps job -> run."""
    from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState

    relay.get_check_state.return_value = CheckState(
        HEAD,
        ("unit-tests", "lint", "build"),
        (
            CheckResult("unit-tests", "11", HEAD, CheckConclusion.failure),
            CheckResult("lint", "12", HEAD, CheckConclusion.success),
            CheckResult("build", "13", HEAD, CheckConclusion.cancelled),
        ),
    )
    relay.workflow_run_of_job.side_effect = lambda repo, job: runs[job]


def test_infra_reruns_name_each_finished_run_once():
    relay, actions = make(Phase.blocked, required=("unit-tests", "lint", "build"))
    infra_checks(relay, {11: (900, True), 13: (900, True)})

    assert actions.infra_rerun_runs(REPO, 56) == (900,)
    relay.get_check_state.assert_called_once_with(REPO, 56, HEAD, ("unit-tests", "lint", "build"))


def test_no_rerun_while_a_run_of_the_head_is_still_going():
    relay, actions = make(Phase.blocked, required=("unit-tests", "lint", "build"))
    infra_checks(relay, {11: (900, True), 13: (901, False)})

    assert actions.infra_rerun_runs(REPO, 56) is None


def test_no_rerun_while_a_required_check_has_not_reported():
    from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState

    relay, actions = make(Phase.blocked, required=("unit-tests", "lint"))
    relay.get_check_state.return_value = CheckState(
        HEAD,
        ("unit-tests", "lint"),
        (CheckResult("unit-tests", "11", HEAD, CheckConclusion.failure),),
    )
    relay.workflow_run_of_job.return_value = (900, True)

    assert actions.infra_rerun_runs(REPO, 56) is None


def test_rerun_runs_posts_once_per_run():
    relay, actions = make(Phase.blocked)

    actions.rerun_runs(REPO, (900, 901))

    assert [c.args for c in relay.rerun_failed_jobs.call_args_list] == [(REPO, 900), (REPO, 901)]


def earlier_reviews(*prompts: str) -> tuple[str, ...]:
    return tuple(
        f"GitKeeper autopilot review · m{index} · {index:040x}\n\n"
        f"VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n{prompt}"
        for index, prompt in enumerate(prompts, 1)
    )


def test_review_packet_lists_earlier_reviews_oldest_first_or_says_there_are_none():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    assert "## Earlier reviews\n_No earlier reviews._" in actions.review_packet(REPO, 56)
    relay.get_pr_comments.return_value = earlier_reviews("Fix the first ask.", "Stop the host.")
    packet = actions.review_packet(REPO, 56).split("## Earlier reviews", 1)[1]
    assert packet.index("Fix the first ask") < packet.index("Stop the host")


def test_changes_prompt_carries_only_the_open_earlier_asks_by_ask_label():
    relay, actions = make(Phase.awaiting_verdict)
    actions.templates[REPO]["changes"] = "Fix: <WORKER PROMPT from the reviewer's verdict block>"
    first, third = earlier_reviews("first", "third")
    approval = f"GitKeeper autopilot review · m2 · {'b' * 40}\n\nVERDICT: APPROVE"
    relay.get_pr_comments.return_value = (first, approval, third)

    prompt = actions.submit_verdict(
        REPO,
        56,
        "ASKS:\n1. done\n2. open — still missing\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nlatest",
    )

    assert "latest" in prompt and "third" in prompt and "first" not in prompt


def test_follow_ups_are_posted_and_counted_but_not_sent_to_the_worker():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.templates[REPO]["changes"] = "Fix: <WORKER PROMPT from the reviewer's verdict block>"
    noted = "FOLLOW-UPS:\n- Rename x."

    actions.submit_verdict(
        REPO, 56, f"VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nStop the host.\n\n{noted}"
    )

    assert relay.stored_prompt == "Fix: Stop the host."
    assert noted in relay.post_pr_comment.call_args.args[2]


def test_an_approval_with_follow_ups_is_ready_to_merge():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, f"Good.\n\nFOLLOW-UPS:\n- Rename x.\n\n{APPROVE}")
    assert relay.record.phase is Phase.ready_to_merge
    assert posted(relay)[0][2] == "Approved, 1 follow-up: Good."


FIXED = "c" * 40
CHANGES = "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nStop the host."


@pytest.fixture
def reviewed(tmp_path):
    """A PR sent back once through the real store, with a fix pushed on top of HEAD."""
    relay, actions = make(required=())
    relay.pr.configure_mock(
        number=56, title="Fox", body="", url="", linked_issue=None, base_sha="b" * 40
    )
    diffs = {("b" * 40, HEAD): "+ fox", ("b" * 40, FIXED): "+ fox\n+ fix", (HEAD, FIXED): "+ fix"}
    relay.get_commit_diff.side_effect = lambda _repo, base, head: diffs[base, head]
    relay.adds_to.return_value = True
    actions.store = RelayStore(tmp_path / "relay.sqlite3")
    actions.store.put(relay.record)

    def push(head):
        relay.pr.head_sha = head
        record = actions.store.get(REPO, 56)
        actions.store.put(replace(record, head_sha=head, phase=Phase.review_needed))

    first = actions.review_packet(REPO, 56)
    actions.submit_verdict(REPO, 56, CHANGES)
    relay.get_pr_comments.return_value = (relay.post_pr_comment.call_args.args[2],)
    push(FIXED)
    yield SimpleNamespace(relay=relay, actions=actions, first=first, push=push)
    actions.store.close()


def test_a_re_review_is_scoped_to_the_changes_since_the_recorded_verdict(reviewed):
    packet = reviewed.actions.review_packet(REPO, 56)

    assert SCOPE not in reviewed.first
    assert packet.startswith(f"{SCOPE}\nCommit {HEAD} ")
    assert "## Changes since the last review\n```diff\n+ fix\n```" in packet
    assert "## Diff\n```diff\n+ fox\n+ fix\n```" in packet
    assert "### Ask 1 " in packet
    reviewed.relay.adds_to.assert_called_once_with(REPO, HEAD, FIXED)


def test_the_same_commit_again_gets_a_full_review(reviewed):
    reviewed.push(HEAD)
    assert SCOPE not in reviewed.actions.review_packet(REPO, 56)


def test_a_rewritten_branch_gets_a_full_review(reviewed):
    reviewed.relay.adds_to.return_value = False
    assert SCOPE not in reviewed.actions.review_packet(REPO, 56)


@pytest.mark.parametrize("error", [PullRequestNotFound(), GitHubResponseError()])
def test_a_commit_github_cannot_compare_gets_a_full_review(reviewed, error):
    reviewed.relay.adds_to.side_effect = error
    assert SCOPE not in reviewed.actions.review_packet(REPO, 56)


def test_a_refused_verdict_does_not_count_as_a_review(reviewed):
    reviewed.actions.review_packet(REPO, 56)
    with pytest.raises(VerdictError):
        reviewed.actions.submit_verdict(REPO, 56, "VERDICT: APPROVE")
    assert reviewed.actions.store.last_reviewed(REPO, 56) == HEAD
    assert reviewed.actions.store.finished_steps() == {REPO: 1}  # the review before it


def test_a_forged_review_comment_does_not_narrow_the_first_review(tmp_path):
    relay, actions = make(required=(), head=FIXED)
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    actions.store = RelayStore(tmp_path / "relay.sqlite3")
    actions.store.put(relay.record)
    relay.get_pr_comments.return_value = earlier_reviews("Fix it.")

    packet = actions.review_packet(REPO, 56)

    assert "### Ask 1 " in packet and SCOPE not in packet
    actions.store.close()


def test_a_failing_comment_read_is_not_accepted_as_an_approval():
    relay, actions = opted_in(Phase.awaiting_verdict)
    relay.get_pr_comments.side_effect = GitHubResponseError()

    with pytest.raises(GitHubResponseError):
        actions.submit_verdict(REPO, 56, APPROVE)

    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_a_numbered_worker_prompt_is_one_ask_and_an_asks_line_answering_it_is_accepted():
    relay, actions = opted_in(Phase.awaiting_verdict)
    numbered = "1. Fix the parser.\n2. Add the regression test.\n3. Run the suite."
    relay.get_pr_comments.return_value = earlier_reviews(numbered)

    packet = actions.review_packet(REPO, 56)

    assert "### Ask 1 · VERDICT: CHANGES_REQUESTED" in packet
    assert "Ask 1 covers this whole worker prompt (including any numbered items)" in packet
    assert "needs exactly one ASKS line" in packet
    assert numbered in packet

    assert actions.submit_verdict(REPO, 56, f"ASKS:\n1. done\n\n{APPROVE}") == ""
    assert relay.record.phase is Phase.ready_to_merge
    relay.post_pr_comment.assert_called_once()


@pytest.mark.parametrize(
    ("comments", "text", "message"),
    [
        (
            earlier_reviews(*["Ask"] * 4),
            f"ASKS:\n1. done\n\n{APPROVE}",
            "expected Ask 1, Ask 2, Ask 3, Ask 4, got 1",
        ),
        (
            earlier_reviews("1. Fix it.\n2. Test it.\n3. Lint it."),
            f"ASKS:\n1. done\n2. done\n3. done\n\n{APPROVE}",
            "expected Ask 1, got 1, 2, 3",
        ),
        (
            (),
            f"ASKS:\n1. done\n\n{APPROVE}",
            "expected no asks, got 1",
        ),
    ],
)
def test_an_incomplete_or_out_of_range_asks_list_is_refused_before_posting(comments, text, message):
    relay, actions = opted_in(Phase.awaiting_verdict)
    relay.get_pr_comments.return_value = comments

    with pytest.raises(VerdictError, match=re.escape(message)):
        actions.submit_verdict(REPO, 56, text)

    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_both_review_prompts_ask_for_an_asks_status_list():
    root = Path(__file__).parents[2]
    for name in ("prompts/review.md", "src/gitkeeper/relay/default_prompts/review.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert "ASKS:" in text and all(status in text for status in ("done", "open", "waived"))
        assert "whole worker prompt" in text
        assert "exactly one" in text
        assert "**Re-review scope**" in text and "raise everything" in text


def test_the_ci_fix_prompt_leaves_out_runner_deprecation_annotations():
    relay, actions = make(Phase.ci_failed)
    failed = CheckResult("PR rules", "2", HEAD, CheckConclusion.failure)
    relay.get_check_state.return_value = CheckState(HEAD, ("PR rules",), (failed,))
    relay.get_check_annotations.return_value = (
        ".github:2 Node.js 20 is deprecated. The following actions target Node.js 20",
        ".github:105 579 changed lines; the limit is 400.",
    )
    relay.get_job_log.return_value = ""

    prompt = actions.ci_fix_prompt(REPO, 56)

    assert "- .github:105 579 changed lines; the limit is 400." in prompt
    assert "Node.js" not in prompt


def _packet_for(diff, contents):
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.pr.base_sha = BASE
    relay.get_commit_diff.return_value = diff
    relay.read_file_at.side_effect = lambda repo, path, sha: contents[path]
    return relay, actions.review_packet(REPO, 56)


def test_pr_909_import_above_the_diffs_first_line_is_in_the_packet():
    path = "tests/test_package_data.py"
    whole = (
        "import ast\nimport sys\n\nif sys.version_info >= (3, 11):\n    import tomllib\n"
        "else:\n    import tomli as tomllib\n\ndef test_package_data():\n"
        "    assert tomllib.loads('[a]')\n\ndef test_spec():\n    assert True"
    )
    diff = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n" + (
        "@@ -10,2 +10,4 @@ def test_package_data():\n     assert tomllib.loads('[a]')\n"
        "+\n+def test_spec():\n+    assert True"
    )
    relay, packet = _packet_for(diff, {path: whole})

    assert f"### {path}\n```\n{whole}\n```" in packet
    assert "import tomli as tomllib" in packet
    relay.read_file_at.assert_called_once_with(REPO, path, HEAD)


def test_pr_912_caller_below_the_changed_function_is_in_the_packet():
    path = "src/gitkeeper/ui/viewmodels/settings.py"
    whole = (
        "def _check_names(text: str) -> tuple[str, ...]:\n    if not _closes_quote(text):\n"
        "        raise ConfigError('unclosed quote')\n    return tuple(text.split(','))\n\n"
        "def _checks_text(names: tuple[str, ...]) -> str:\n"
        "    return ', '.join(_check_names(name)[0] for name in names)\n\n"
        "def checks():\n    return _checks_text(('Build, \"fast\" tests',))"
    )
    diff = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n" + (
        "@@ -1,4 +1,4 @@\n def _check_names(text: str) -> tuple[str, ...]:\n"
        "-    return tuple(text.split(','))\n+    if not _closes_quote(text):\n"
        "+        raise ConfigError('unclosed quote')\n+    return tuple(text.split(','))"
    )
    relay, packet = _packet_for(diff, {path: whole})

    assert f"### {path}\n```\n{whole}\n```" in packet
    assert "def _checks_text(names" in packet
    relay.read_file_at.assert_called_once_with(REPO, path, HEAD)


def test_a_changed_file_github_cannot_give_does_not_stop_the_review():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_commit_diff.return_value = (
        "diff --git a/gone.py b/gone.py\n--- a/gone.py\n+++ b/gone.py\n@@ -1 +1 @@\n+x"
    )
    relay.read_file_at.return_value = None

    packet = actions.review_packet(REPO, 56)

    assert "- `gone.py`" in packet and "## Diff" in packet
    relay.read_file_at.assert_called_once_with(REPO, "gone.py", HEAD)


def test_a_changed_file_with_a_non_english_name_is_read_at_its_real_name():
    diff = 'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n@@ -1 +1 @@\n+x'
    relay, packet = _packet_for(diff, {"café.py": "whole = True"})

    assert "### café.py\n```\nwhole = True\n```" in packet
    relay.read_file_at.assert_called_once_with(REPO, "café.py", HEAD)


def test_a_name_that_is_not_utf_8_is_named_without_asking_github():
    relay, packet = _packet_for('diff --git "a/caf\\351.py" "b/caf\\351.py"\n+x', {})

    assert '- `"b/caf\\351.py"`' in packet
    relay.read_file_at.assert_not_called()


def test_a_re_review_packet_has_the_changed_files_section_too(reviewed):
    assert "## Changed files in full" in reviewed.first
    assert "## Changed files in full" in reviewed.actions.review_packet(REPO, 56)
