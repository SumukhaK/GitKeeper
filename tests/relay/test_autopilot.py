import sqlite3
import threading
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
from gitkeeper.relay.workspace import WorkspaceError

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
    def __init__(self, conclusion=CheckConclusion.success, checks_error=None, comment_error=None):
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


def recorder(name, calls):
    def run(*args, **kwargs):
        calls.append((name, args[3] if name == "review" else args[5]))
        return "done"

    return run


@pytest.fixture
def store(tmp_path):
    store = RelayStore(tmp_path / "data" / "relay.sqlite3")
    yield store
    store.close()


def put(store, number, phase, *, head=SHA, reviewed=None):
    store.put(PrRecord(REPO, number, head, phase, 0, 0, reviewed, None))


def pilot(store, cfg=None, *, github=None, actions=None, runtime=None, progress=None, fix=None):
    calls = []
    return Autopilot(
        actions or FakeActions(),
        store,
        workspace=object(),
        github=github or FakeGitHub(),
        config=cfg or config(),
        runtime=runtime,
        review=recorder("review", calls),
        fix=fix or recorder("fix", calls),
        progress=progress,
    ), calls


def test_workspace_error_is_reported_not_raised(store):
    put(store, 1, Phase.changes_requested)

    def broken(*args, **kwargs):
        raise WorkspaceError("fatal: branch is already used by worktree")

    autopilot, _ = pilot(store, fix=broken)
    assert autopilot.step(NOW) == "#1: fix failed: fatal: branch is already used by worktree"


def test_progress_reports_the_started_action(store):
    put(store, 1, Phase.review_needed)
    progress = []
    autopilot, calls = pilot(store, progress=progress.append)

    autopilot.step(NOW)

    assert progress == ["#1: review in progress"]
    assert calls == [("review", 1)]


@pytest.mark.parametrize(
    ("cfg", "paused", "phase", "status"),
    [
        (config(enabled=False), False, Phase.review_needed, "autopilot off"),
        (config(), True, Phase.review_needed, "autopilot paused"),
        (config(), False, Phase.ci_pending, "idle: nothing to do"),
    ],
)
def test_off_paused_or_idle_does_nothing(store, cfg, paused, phase, status):
    put(store, 1, phase)
    set_paused(store, paused)
    autopilot, calls = pilot(store, cfg)
    assert autopilot.step(NOW) == status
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


def test_runtime_switch_overrides_the_config_and_stops_actions(store):
    runtime = threading.Event()
    put(store, 1, Phase.review_needed)
    autopilot, calls = pilot(store, config(enabled=False), runtime=runtime)
    assert autopilot.step(NOW) == "autopilot stopped"
    runtime.set()
    assert autopilot.step(NOW) == "#1: done"
    assert calls == [("review", 1)]


def test_oldest_pr_first_within_a_phase(store):
    put(store, 9, Phase.review_needed)
    put(store, 5, Phase.review_needed)
    autopilot, calls = pilot(store)
    autopilot.step(NOW)
    assert calls == [("review", 5)]


def test_focus_pr_is_handled_before_older_prs(store):
    put(store, 5, Phase.review_needed)
    put(store, 9, Phase.review_needed)
    store.set_focus_pr(REPO, 9)
    autopilot, calls = pilot(store)
    autopilot.step(NOW)
    assert calls == [("review", 9)]


def test_focus_without_an_action_falls_back_to_the_rest(store):
    put(store, 9, Phase.blocked)
    put(store, 5, Phase.review_needed)
    store.set_focus_pr(REPO, 9)
    autopilot, calls = pilot(store)
    autopilot.step(NOW)
    assert calls == [("review", 5)]


@pytest.mark.parametrize("focus_in_store", [True, False])
def test_done_or_missing_focus_is_cleared_with_a_notice_and_the_rest_continues(
    store, focus_in_store
):
    put(store, 5, Phase.review_needed)
    if focus_in_store:
        put(store, 9, Phase.done)
    store.set_focus_pr(REPO, 9)
    autopilot, calls = pilot(store)
    status = autopilot.step(NOW)
    assert status.startswith(f"focus {REPO}#9 is no longer open; cleared.")
    assert "#5: done" in status
    assert calls == [("review", 5)]
    assert store.focus_pr() is None


@pytest.mark.parametrize(
    ("cfg", "head", "conclusion", "status"),
    [
        (config(merge="manual"), SHA, CheckConclusion.success, "#3: done"),
        (config(), "b" * 40, CheckConclusion.success, "#3: done"),
        (config(), SHA, CheckConclusion.failure, "#3: done"),
    ],
)
def test_never_merges_when_manual_moved_or_failing_and_moves_on(
    store, cfg, head, conclusion, status
):
    put(store, 4, Phase.ready_to_merge, head=head, reviewed=SHA)
    put(store, 3, Phase.review_needed)
    actions = FakeActions()
    autopilot, _ = pilot(store, cfg, github=FakeGitHub(conclusion), actions=actions)
    assert autopilot.step(NOW) == status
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


def test_merging_does_not_change_the_recorded_last_model(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    store.set_last_model(REPO, 4, "opencode-go/kimi-k3.1-pro")
    autopilot, calls = pilot(store)

    assert autopilot.step(NOW) == f"merged #4 at {SHA[:7]}"
    assert store.last_model(REPO, 4) == "opencode-go/kimi-k3.1-pro"
    assert calls == []


@pytest.mark.parametrize("method", ["is_paused_setting", "list_active"])
def test_storage_error_is_reported_not_raised(store, monkeypatch, method):
    def broken(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store, "get_setting" if method == "is_paused_setting" else method, broken)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "autopilot error: database is locked"
