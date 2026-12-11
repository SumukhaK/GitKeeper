import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from gitkeeper.relay.builder import build_once, builder_branch, claim
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.ladder import save_catalog
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.workspace import WorkspaceError

REPO = "SumukhaK/GitKeeper"
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
FLASH = "opencode-go/deepseek-v4.1-flash"
TITLE = "Owner-triggered Start builder orchestration"


class FakeGitHub:
    def __init__(self):
        self.pulls = []

    def integration_branch(self, repository):
        return "develop"

    def create_pull_request(self, repository, *, title, body, head, base):
        self.pulls.append((repository, title, body, head, base))
        return "https://github.com/SumukhaK/GitKeeper/pull/400"


class FakeWorkspace:
    def __init__(self, head="head"):
        self.head_sha = head
        self.prepared = []
        self.pushed = []

    def prepare_new(self, repository, branch, base):
        self.prepared.append((repository, branch, base))
        return Path("worktree"), "base"

    def head(self, worktree):
        return self.head_sha

    def push(self, worktree, branch):
        self.pushed.append((str(worktree), branch))


class FakeRunner:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv, *, timeout_s, limit_patterns):
        self.calls.append(argv)
        return self.results.pop(0)


def task():
    return NextTask(
        repository=REPO,
        number=308,
        title=TITLE,
        body="Body",
        url="https://github.com/SumukhaK/GitKeeper/issues/308",
        state="ready",
        blocked_by=(),
        branch="feature/owner-triggered-start-builder-orchestration",
        prompt="TASK PROMPT",
        prompt_available=True,
    )


CONFIG = Config(
    owner="SumukhaK",
    repositories=(REPO,),
    required_checks={REPO: ("CI",)},
    autopilot=AutopilotConfig(enabled=True, worker_models=(FLASH,)),
)


@pytest.fixture
def store(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    yield store
    store.close()


def run(store, workspace=None, github=None, runner=None, paused=None):
    return build_once(
        task(),
        store,
        workspace or FakeWorkspace(),
        github or FakeGitHub(),
        config=CONFIG,
        runner=runner or FakeRunner(RunResult("Implemented.", "none", "")),
        now=NOW,
        paused=paused,
    )


def test_build_claims_opens_one_pr_and_releases(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    status = run(store, workspace, github)

    assert status == "opened https://github.com/SumukhaK/GitKeeper/pull/400"
    branch = builder_branch(task())
    assert branch.startswith("feature/308-owner-triggered-start")
    assert workspace.prepared == [(REPO, branch, "develop")]
    assert workspace.pushed == [("worktree", branch)]
    assert claim(store, REPO) is None
    repo, title, body, head, base = github.pulls[0]
    assert (repo, title, head, base) == (REPO, f"#308 {TITLE}", branch, "develop")
    assert "Closes #308" in body and "## Verification" in body


def test_second_start_is_refused_while_claimed(store):
    store.set_setting(f"builder_claim/{REPO}", json.dumps({"number": 308}))
    runner = FakeRunner()

    assert run(store, runner=runner) == "already building"
    assert runner.calls == []


def test_worker_error_opens_no_pr_and_the_next_start_runs(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    status = run(store, workspace, github, FakeRunner(RunResult("", "other", "timeout")))

    assert status == "failed: timeout"
    assert workspace.pushed == [] and github.pulls == []
    assert store.count_events(REPO, 308, "builder_failed", "timeout") == 1
    assert run(store, workspace, github).startswith("opened ")


def test_no_commit_opens_no_pr_and_the_next_start_runs(store):
    github = FakeGitHub()

    assert run(store, FakeWorkspace(head="base"), github) == "no commit"
    assert github.pulls == []
    assert run(store, github=github).startswith("opened ")


def test_a_git_failure_is_recorded_and_the_next_start_runs(store):
    class Broken(FakeWorkspace):
        def prepare_new(self, repository, branch, base):
            raise WorkspaceError("disk full")

    with pytest.raises(WorkspaceError):
        run(store, Broken())

    assert store.count_events(REPO, 308, "builder_failed", "disk full") == 1
    assert run(store).startswith("opened ")


def test_paused_refuses_without_claiming(store):
    assert run(store, paused=lambda: True) == "paused"
    assert claim(store, REPO) is None


def test_prompt_carries_the_task_and_the_branch(store):
    runner = FakeRunner(RunResult("Implemented.", "none", ""))

    run(store, runner=runner)

    message = runner.calls[0][-1]
    assert "TASK PROMPT" in message
    assert "owner-triggered builder" in message
    assert builder_branch(task()) in message


def test_branches_from_and_targets_the_integration_branch(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    run(store, workspace, github)

    assert workspace.prepared[0][2] == "develop"
    assert github.pulls[0][4] == "develop"


def test_never_pushes_to_the_default_branch(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    run(store, workspace, github)

    branch = workspace.pushed[0][1]
    assert branch.startswith("feature/")
    assert branch != "develop"
    assert github.pulls[0][3] == branch and github.pulls[0][4] == "develop"


def test_build_waits_when_no_worker_model_is_available(store):
    save_catalog(store, Catalog(("anthropic/claude-sonnet-4-5",)))
    runner = FakeRunner()

    assert run(store, runner=runner) == "waiting: pick models in Settings"
    assert runner.calls == []
    assert claim(store, REPO) is None


def test_every_build_call_records_its_usage(store):
    run(store)

    db = sqlite3.connect(store.path)
    try:
        rows = db.execute("SELECT number, kind, model, outcome FROM run_usage").fetchall()
    finally:
        db.close()
    assert rows == [(308, "build", FLASH, "none")]
