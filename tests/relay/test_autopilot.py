from dataclasses import replace
from datetime import datetime, timezone

import pytest

from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState
from gitkeeper.queue.errors import GitHubUnavailable, StaleHead
from gitkeeper.relay.autopilot import Autopilot
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.ladder import set_paused
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore

REPO = "SumukhaK/Setu-mobile"
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
SHA = "a" * 40


def config(**autopilot):
    return Config(
        owner="SumukhaK",
        repositories=(REPO,),
        required_checks={REPO: ("Android CI",)},
        autopilot=AutopilotConfig(**{"enabled": True, **autopilot}),
    )


class FakeGitHub:
    def __init__(
        self, conclusion=CheckConclusion.success, *, checks_error=None, comment_error=None
    ):
        self.conclusion = conclusion
        self.comments = []
        self.checks_error = checks_error
        self.comment_error = comment_error

    def get_check_state(self, repository, number, head_sha, required):
        if self.checks_error:
            raise self.checks_error
        results = tuple(CheckResult(c, "1", head_sha, self.conclusion) for c in required)
        return CheckState(head_sha, tuple(required), results)

    def post_pr_comment(self, repository, number, body):
        if self.comment_error:
            raise self.comment_error
        self.comments.append((number, body))
        return "url"


class FakeActions:
    def __init__(self, error=None):
        self.merged = []
        self.error = error

    def merge(self, repository, number):
        if self.error:
            raise self.error
        self.merged.append(number)
        return True


class Recorder:
    def __init__(self, name, calls, status="done"):
        self.name, self.calls, self.status = name, calls, status

    def __call__(self, *args, **kwargs):
        number = args[3] if self.name == "review" else args[5]
        self.calls.append((self.name, number))
        return self.status


@pytest.fixture
def store(tmp_path):
    store = RelayStore(tmp_path / "data" / "relay.sqlite3")
    yield store
    store.close()


def put(store, number, phase, *, head=SHA, reviewed=None):
    store.put(PrRecord(REPO, number, head, phase, 0, 0, reviewed, None))


def pilot(store, cfg=None, *, github=None, actions=None, calls=None):
    calls = [] if calls is None else calls
    return Autopilot(
        actions or FakeActions(),
        store,
        workspace=object(),
        github=github or FakeGitHub(),
        config=cfg or config(),
        review=Recorder("review", calls),
        fix=Recorder("fix", calls),
        review_root=None,
    ), calls


def test_disabled_does_nothing(store):
    put(store, 1, Phase.review_needed)
    autopilot, calls = pilot(store, config(enabled=False))
    assert autopilot.step(NOW) == "autopilot off"
    assert calls == []


def test_paused_does_nothing(store):
    put(store, 1, Phase.review_needed)
    set_paused(store, True)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "autopilot paused"
    assert calls == []


def test_idle_when_nothing_needs_action(store):
    put(store, 1, Phase.ci_pending)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "idle: nothing to do"
    assert calls == []


def test_priority_merge_then_review_then_changes_then_ci_one_action_per_step(store):
    put(store, 1, Phase.ci_failed)
    put(store, 2, Phase.changes_requested)
    put(store, 3, Phase.review_needed)
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    github, actions = FakeGitHub(), FakeActions()
    autopilot, calls = pilot(store, github=github, actions=actions)

    assert autopilot.step(NOW) == f"merged #4 at {SHA[:7]}"
    assert actions.merged == [4] and calls == []
    assert github.comments == [(4, f"Merged by GitKeeper autopilot at {SHA}")]

    store.put(replace(store.get(REPO, 4), phase=Phase.done))
    assert autopilot.step(NOW) == "#3: done"
    store.put(replace(store.get(REPO, 3), phase=Phase.ci_pending))
    assert autopilot.step(NOW) == "#2: done"
    store.put(replace(store.get(REPO, 2), phase=Phase.ci_pending))
    assert autopilot.step(NOW) == "#1: done"
    assert calls == [("review", 3), ("fix", 2), ("fix", 1)]


def test_oldest_pr_first_within_a_phase(store):
    put(store, 9, Phase.review_needed)
    put(store, 5, Phase.review_needed)
    autopilot, calls = pilot(store)
    autopilot.step(NOW)
    assert calls == [("review", 5)]


def test_manual_merge_never_merges_and_moves_on(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    put(store, 3, Phase.review_needed)
    actions = FakeActions()
    autopilot, calls = pilot(store, config(merge="manual"), actions=actions)
    assert autopilot.step(NOW) == "#3: done"
    assert actions.merged == []


def test_head_different_from_reviewed_sha_never_merges(store):
    put(store, 4, Phase.ready_to_merge, head="b" * 40, reviewed=SHA)
    actions = FakeActions()
    autopilot, _ = pilot(store, actions=actions)
    assert autopilot.step(NOW) == "idle: nothing to do"
    assert actions.merged == []


def test_failing_checks_never_merge(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    actions = FakeActions()
    autopilot, _ = pilot(store, github=FakeGitHub(CheckConclusion.failure), actions=actions)
    assert autopilot.step(NOW) == "idle: nothing to do"
    assert actions.merged == []


def test_github_refusal_is_reported_not_raised(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    github = FakeGitHub()
    autopilot, _ = pilot(store, github=github, actions=FakeActions(error=StaleHead()))
    status = autopilot.step(NOW)
    assert status.startswith("#4: merge failed:")
    assert github.comments == []


def test_github_error_while_choosing_is_reported_not_raised(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    put(store, 3, Phase.review_needed)
    github = FakeGitHub(checks_error=GitHubUnavailable())
    autopilot, calls = pilot(store, github=github)
    status = autopilot.step(NOW)
    assert status.startswith("autopilot error:")
    assert calls == []


def test_merge_that_succeeds_with_a_failed_comment_says_merged(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    actions = FakeActions()
    github = FakeGitHub(comment_error=GitHubUnavailable())
    autopilot, _ = pilot(store, github=github, actions=actions)
    status = autopilot.step(NOW)
    assert actions.merged == [4]
    assert status.startswith(f"merged #4 at {SHA[:7]} (comment failed:")
