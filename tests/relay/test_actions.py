from dataclasses import replace
from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import (
    GitHubResponseError,
    MergeRefused,
    PullRequestNotFound,
    StaleHead,
)
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.verdict import VerdictError

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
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
    relay.pr = Mock(head_sha=head, head_ref="feature/fox", is_open=True, is_merged=False)

    def put(rec, *, worker_prompt=None):
        relay.record = relay.get.return_value = rec
        if worker_prompt is not None:
            relay.stored_prompt = worker_prompt
        relay.get_prompt.return_value = relay.stored_prompt

    relay.put.side_effect = put
    relay.get_pr_details.return_value = relay.pr
    relay.get_pr_comments.return_value = ()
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
        actions.submit_verdict(REPO, 56, "VERDICT: APPROVE")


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
    actions.submit_verdict(REPO, 56, "Meets the issue.\n\nVERDICT: APPROVE")
    assert posted(relay) == [(HEAD, "success", "Approved: Meets the issue.", COMMENT_URL)]
    assert relay.record.reviewed_sha == HEAD


def test_changes_requested_posts_failure_with_the_reason():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(
        REPO, 56, "No.\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Add the test."
    )
    assert posted(relay) == [(HEAD, "failure", "Changes requested: Add the test.", COMMENT_URL)]


def test_the_summary_skips_the_byline():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, "Fine.\n\nVERDICT: APPROVE", byline="GitKeeper autopilot")
    relay.post_pr_comment.assert_called_once_with(
        REPO, 56, "GitKeeper autopilot\n\nFine.\n\nVERDICT: APPROVE"
    )
    assert posted(relay)[0][2] == "Approved: Fine."


def test_a_review_without_a_verdict_posts_error():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.review_failed(REPO, 56, "all review models resting")
    assert relay.record.phase is Phase.review_needed
    assert posted(relay) == [
        (HEAD, "error", "Review did not finish: all review models resting", f"{PR_URL}/files")
    ]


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
    actions.submit_verdict(REPO, 56, "VERDICT: APPROVE")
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
        actions.submit_verdict(REPO, 56, "VERDICT: APPROVE", "c" * 40)
    relay.post_pr_comment.assert_not_called()
    assert posted(relay) == []
    assert relay.record.phase is Phase.awaiting_verdict


def test_verdict_for_the_reviewed_head_is_recorded():
    relay, actions = opted_in(Phase.awaiting_verdict)
    actions.submit_verdict(REPO, 56, "VERDICT: APPROVE", HEAD)
    assert relay.record.reviewed_sha == HEAD


def ready_to_merge():
    relay, actions = make(Phase.ready_to_merge)
    relay.record = replace(relay.record, reviewed_sha=HEAD)
    relay.get.return_value = relay.record
    return relay, actions


def test_a_merge_takes_the_pull_request_off_the_list_at_once():
    relay, actions = ready_to_merge()

    assert actions.merge(REPO, 56) is True

    relay.merge_pull_request.assert_called_once_with(REPO, 56, expected_head_sha=HEAD)
    assert relay.record.phase is Phase.done


def test_a_refused_merge_leaves_the_pull_request_ready():
    relay, actions = ready_to_merge()
    relay.merge_pull_request.side_effect = MergeRefused()

    with pytest.raises(MergeRefused):
        actions.merge(REPO, 56)

    assert relay.record.phase is Phase.ready_to_merge
    relay.put.assert_not_called()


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


def test_review_packet_includes_earlier_review_comments():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_commit_diff.return_value = "+ fox"
    first, second = "a" * 40, "b" * 40
    relay.get_pr_comments.return_value = (
        f"GitKeeper autopilot review · m1 · {first}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Fix the first ask.",
        f"GitKeeper autopilot review · m2 · {second}\n\nVERDICT: APPROVE",
    )
    packet = actions.review_packet(REPO, 56)
    earlier = packet.split("## Earlier reviews", 1)[1].split("## Diff", 1)[0]
    assert first in earlier and second in earlier and "1. Fix the first ask." in earlier
    assert earlier.index(first) < earlier.index(second)


def test_changes_requested_prompt_carries_open_earlier_asks():
    relay, actions = make(Phase.awaiting_verdict)
    actions.templates[REPO]["changes"] = "Fix: <WORKER PROMPT from the reviewer's verdict block>"
    first, second = "a" * 40, "b" * 40
    relay.get_pr_comments.return_value = (
        f"GitKeeper autopilot review · m1 · {first}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Done ask.",
        f"GitKeeper autopilot review · m2 · {second}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Still open ask.",
    )
    prompt = actions.submit_verdict(
        REPO,
        56,
        "ASKS:\n1. done\n2. open — still missing\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Latest ask.",
    )
    assert "1. Latest ask." in prompt and "1. Still open ask." in prompt
    assert "1. Done ask." not in prompt


def test_approval_is_refused_before_posting_while_an_earlier_ask_is_open():
    relay, actions = opted_in(Phase.awaiting_verdict)
    with pytest.raises(VerdictError, match="an earlier ask is still open"):
        actions.submit_verdict(REPO, 56, "ASKS:\n1. open\n\nVERDICT: APPROVE")
    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_open_asks_follow_the_ask_labels_of_the_interleaved_reviews():
    relay, actions = make(Phase.awaiting_verdict)
    actions.templates[REPO]["changes"] = "Fix: <WORKER PROMPT from the reviewer's verdict block>"
    first, second, third = "a" * 40, "b" * 40, "c" * 40
    relay.get_pr_comments.return_value = (
        f"GitKeeper autopilot review · m1 · {first}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nfirst",
        f"GitKeeper autopilot review · m2 · {second}\n\nVERDICT: APPROVE",
        f"GitKeeper autopilot review · m3 · {third}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nthird",
    )

    prompt = actions.submit_verdict(
        REPO,
        56,
        "ASKS:\n1. done\n2. open — still missing\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nlatest",
    )

    assert "third" in prompt
    assert "first" not in prompt


def test_a_failing_comment_read_is_not_accepted_as_an_approval():
    relay, actions = opted_in(Phase.awaiting_verdict)
    relay.get_pr_comments.side_effect = GitHubResponseError()

    with pytest.raises(GitHubResponseError):
        actions.submit_verdict(REPO, 56, "VERDICT: APPROVE")

    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def four_earlier_asks(relay):
    relay.get_pr_comments.return_value = tuple(
        f"GitKeeper autopilot review · m{number} · {number:040x}\n\n"
        "VERDICT: CHANGES_REQUESTED\n"
        f"WORKER PROMPT:\nAsk {number}."
        for number in range(1, 5)
    )


def test_incomplete_asks_list_is_refused_before_posting():
    relay, actions = opted_in(Phase.awaiting_verdict)
    four_earlier_asks(relay)

    with pytest.raises(VerdictError, match="ASKS list is missing an earlier ask"):
        actions.submit_verdict(REPO, 56, "ASKS:\n1. done\n\nVERDICT: APPROVE")

    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_out_of_range_ask_number_is_refused_before_posting():
    relay, actions = opted_in(Phase.awaiting_verdict)
    relay.get_pr_comments.return_value = (
        f"GitKeeper autopilot review · m1 · {'a' * 40}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nAsk 1.",
    )

    with pytest.raises(VerdictError, match="ASKS list is missing an earlier ask"):
        actions.submit_verdict(REPO, 56, "ASKS:\n1. done\n2. done\n\nVERDICT: APPROVE")

    relay.post_pr_comment.assert_not_called()
    assert relay.record.phase is Phase.awaiting_verdict


def test_a_complete_done_and_waived_asks_list_is_accepted():
    relay, actions = opted_in(Phase.awaiting_verdict)
    four_earlier_asks(relay)

    actions.submit_verdict(
        REPO,
        56,
        "ASKS:\n1. done\n2. done\n3. done\n4. waived — superseded\n\nVERDICT: APPROVE",
    )

    assert relay.record.phase is Phase.ready_to_merge
    relay.post_pr_comment.assert_called_once()


def test_no_earlier_asks_and_no_asks_list_still_approves():
    relay, actions = opted_in(Phase.awaiting_verdict)

    actions.submit_verdict(REPO, 56, "VERDICT: APPROVE")

    assert relay.record.phase is Phase.ready_to_merge
