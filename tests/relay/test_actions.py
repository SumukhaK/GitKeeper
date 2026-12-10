from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import PullRequestNotFound, StaleHead
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.state import Phase, PrRecord

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
worker_prompt = "Fix the fox."


def make(
    phase=Phase.review_needed, *, stored_prompt=worker_prompt, head=HEAD, required=("unit-tests",)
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
    templates = {REPO: {"changes": "x", "review": "<REVIEW PACKET>"}}
    checks = {REPO: required}
    actions = RelayActions(relay, relay, templates, checks)
    return relay, actions


def test_review_packet_without_required_checks_does_not_read_checks():
    relay, actions = make(required=())
    relay.pr.configure_mock(number=56, title="Fox", body="", url="", linked_issue=None)
    relay.get_pr_diff.return_value = "+ fox"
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
