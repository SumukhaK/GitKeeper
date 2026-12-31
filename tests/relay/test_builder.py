import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from gitkeeper.relay import live_steps
from gitkeeper.relay.builder import build_once, claim, end_cut_off_build
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.explain import CODES
from gitkeeper.relay.ladder import save_catalog
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.prompts import PROVE_IT
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.workspace import Workspace, WorkspaceError, _git
from tests.relay.argv_engine import ArgvEngine
from tests.relay.test_workspace import seed_bare_remote

REPO = "SumukhaK/GitKeeper"
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
FLASH = "opencode-go/deepseek-v4.1-flash"
BRANCH = "feature/308-owner-triggered-start-builder-orchestration"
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
        self.unfinished = False
        self.resumes = []

    def prepare_new(self, repository, branch, base, *, resume, progress):
        self.prepared.append((repository, branch, base))
        self.resumes.append(resume)
        return Path("worktree"), "base", self.unfinished and resume

    def head(self, worktree):
        return self.head_sha

    def push(self, worktree, branch):
        self.pushed.append((str(worktree), branch))


class FakeRunner:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv, *, timeout_s, limit_patterns, **kwargs):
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
        branch=BRANCH,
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


def run(store, workspace=None, github=None, runner=None, paused=None, progress=None):
    return build_once(
        task(),
        store,
        workspace or FakeWorkspace(),
        github or FakeGitHub(),
        config=CONFIG,
        engine=ArgvEngine(runner or FakeRunner(RunResult("Implemented.", "none", ""))),
        now=NOW,
        paused=paused,
        progress=progress,
    )


def test_build_shows_live_steps_and_clears_them(store):
    def runner(argv, *, on_step, **kwargs):
        assert live_steps.current("builder").text == "Starting"
        on_step("Running tests")
        assert live_steps.current("builder").text == "Running tests"
        return RunResult("Implemented.", "none", "")

    assert run(store, runner=runner).startswith("opened ")
    assert live_steps.current("builder") is None


def test_build_claims_opens_one_pr_and_releases(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    status = run(store, workspace, github)

    assert status == "opened https://github.com/SumukhaK/GitKeeper/pull/400"
    assert workspace.prepared == [(REPO, BRANCH, "develop")]
    assert workspace.pushed == [("worktree", BRANCH)]
    assert store.finished_steps() == {REPO: 1}
    assert claim(store, REPO) is None
    repo, title, body, head, base = github.pulls[0]
    assert (repo, title, head, base) == (REPO, f"#308 {TITLE}", BRANCH, "develop")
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


def test_no_commit_says_why_opens_no_pr_and_the_next_start_runs(store):
    github = FakeGitHub()
    reply = FakeRunner(RunResult("I looked around.\n\nThe SDK field is missing.", "none", ""))

    status = run(store, FakeWorkspace(head="base"), github, reply)

    assert status == "no commit: The SDK field is missing."
    detail = f"{status}\n{FLASH}: I looked around.\n\nThe SDK field is missing."
    assert store.count_events(REPO, 308, "builder_no_commit", detail) == 1
    assert store.last_build_failure() == (REPO, 308, detail)
    assert github.pulls == []
    assert run(store, github=github).startswith("opened ")


def test_a_git_failure_is_recorded_and_the_next_start_runs(store):
    class Broken(FakeWorkspace):
        def prepare_new(self, repository, branch, base, **kwargs):
            raise WorkspaceError("disk full")

    with pytest.raises(WorkspaceError):
        run(store, Broken())

    assert store.count_events(REPO, 308, "builder_failed", "disk full") == 1
    assert run(store).startswith("opened ")


def test_paused_refuses_without_claiming(store):
    assert run(store, paused=lambda: True) == "paused"
    assert claim(store, REPO) is None


def test_a_stop_between_two_models_names_the_earlier_failure_and_releases_the_claim(store):
    paused = [False]
    calls = []
    github, workspace = FakeGitHub(), FakeWorkspace()
    config = replace(
        CONFIG,
        autopilot=replace(CONFIG.autopilot, worker_models=(FLASH, "opencode-go/glm-5.3")),
    )

    def runner(argv, *, timeout_s, limit_patterns, **kwargs):
        calls.append(argv)
        paused[0] = True
        return RunResult("", "limit", "429 rate limit")

    status = build_once(
        task(),
        store,
        workspace,
        github,
        config=config,
        engine=ArgvEngine(runner),
        now=NOW,
        paused=lambda: paused[0],
    )

    reason = "deepseek-v4.1-flash: 429 rate limit"
    assert status == f"stopped: {reason}"
    assert len(calls) == 1
    assert store.count_events(REPO, 308, "builder_start", BRANCH) == 1
    assert store.count_events(REPO, 308, "builder_stopped", f"Stopped by you · {reason}") == 1
    assert store.last_build_failure() is None
    assert claim(store, REPO) is None
    assert workspace.pushed == [] and github.pulls == []


def test_a_build_ended_by_stop_is_no_failure_and_the_next_start_runs(store):
    github, workspace = FakeGitHub(), FakeWorkspace()

    status = run(store, workspace, github, FakeRunner(RunResult("", "interrupted", "")))

    assert status == "stopped"
    assert store.count_events(REPO, 308, "builder_stopped", "Stopped by you") == 1
    assert store.last_build_failure() is None
    assert claim(store, REPO) is None
    assert workspace.pushed == [] and github.pulls == []
    assert run(store, workspace, github).startswith("opened ")


def test_the_worker_gets_one_set_of_git_rules(store):
    runner = FakeRunner(RunResult("Implemented.", "none", ""))

    run(store, runner=runner)

    message = runner.calls[0][-1]
    assert message.startswith("TASK PROMPT")
    assert f"`{BRANCH}` is already checked out" in message and "`develop`" in message
    assert "Do not push, merge or open a pull request" in message
    assert "git push" not in message
    assert message.count(PROVE_IT) == 1


REPLY = "Done.\n\n## What changed\nAdds it.\n\n## Verification\n`pytest -q`: 3 passed"


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (REPLY, REPLY.removeprefix("Done.\n\n")),
        (REPLY + "x" * 70_000, "3 passedx"),
    ],
    ids=["sections", "over-github-limit"],
)
def test_the_pr_body_carries_the_workers_own_proof(store, reply, expected):
    github = FakeGitHub()

    run(store, github=github, runner=FakeRunner(RunResult(reply, "none", "")))

    body = github.pulls[0][2]
    assert body.startswith("## Linked issue\nCloses #308\n")
    assert expected in body
    assert f"{FLASH} at head" in body
    assert len(body) < 65_536


@pytest.mark.parametrize(
    ("reply", "tail"),
    [
        ("All good.", "All good."),
        ("## Verification", ""),
        ("## What changed\nAdds it.\n\n## Verification\n<!-- proof -->", "Adds it."),
    ],
    ids=["no-sections", "empty-verification", "only-a-comment"],
)
def test_a_build_without_proof_says_so_and_leaves_verification_empty(store, reply, tail):
    github = FakeGitHub()

    run(store, github=github, runner=FakeRunner(RunResult(reply, "none", "")))

    changed, _, verification = github.pulls[0][2].partition("## Verification")
    assert f"## What changed\n{TITLE}\n\n**The worker sent no proof that this works.**" in changed
    assert tail in changed and f"{FLASH} at head" in changed
    note = "<!-- The worker sent no proof. Put the command and its output here. -->"
    assert verification.strip() == note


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


def test_a_limit_stops_the_build_naming_the_limit_and_rests_until_it_resets(store):
    end = NOW + timedelta(minutes=8)
    current = [NOW]
    message = "Free usage limit reached (weekly, resets in 2d 12h)"
    github, workspace = FakeGitHub(), FakeWorkspace()

    def runner(argv, *, timeout_s, limit_patterns, **kwargs):
        current[0] = end
        return RunResult("", "limit", message)

    status = build_once(
        task(),
        store,
        workspace,
        github,
        config=CONFIG,
        engine=ArgvEngine(runner),
        now=NOW,
        clock=lambda: current[0],
    )

    reason = f"deepseek-v4.1-flash: {message}"
    assert status == f"failed: {reason}"
    assert "no worker ran" not in status
    assert store.count_events(REPO, 308, "builder_failed", reason) == 1
    assert store.resting_models(end) == {FLASH: end + timedelta(days=2, hours=12)}
    assert workspace.pushed == [] and github.pulls == []


def timed_out():
    return FakeRunner(RunResult("", "other", "timeout"))


def test_a_timed_out_build_is_carried_on_with_its_files(store, tmp_path):
    remote, _ = seed_bare_remote(tmp_path)
    clone_url = f"https://github.com/{REPO}.git"

    def git(argv):
        return _git([str(remote) if part == clone_url else part for part in argv])

    workspace = Workspace(tmp_path / "root", run=git)
    github = FakeGitHub()
    github.integration_branch = lambda repository: "main"
    folder = workspace.root / "SumukhaK__GitKeeper__build"

    def cut_off(argv, **kwargs):
        (folder / "half.txt").write_text("half", encoding="utf-8")
        return RunResult("", "other", "timeout")

    seen = []

    def second(argv, **kwargs):
        seen.append(((folder / "half.txt").read_text(encoding="utf-8"), argv[-1]))
        return RunResult("", "other", "timeout")

    assert run(store, workspace, github, cut_off) == "failed: timeout"
    lines = []
    run(store, workspace, github, second, progress=lines.append)

    ((text, message),) = seen
    assert text == "half" and "An earlier run was cut off" in message
    assert "#308: carrying on from the last build's files" in lines
    assert store.count_events(REPO, 308, "builder_resumed", BRANCH) == 1


def test_a_fresh_build_says_nothing_about_an_earlier_run(store):
    runner = FakeRunner(RunResult("Implemented.", "none", ""))

    run(store, runner=runner)

    assert "An earlier run" not in runner.calls[0][-1]
    assert store.count_events(REPO, 308, "builder_resumed", BRANCH) == 0


def test_the_start_after_two_resumes_is_fresh_and_the_count_begins_again(store):
    workspace = FakeWorkspace()
    workspace.unfinished = True

    for _ in range(4):
        run(store, workspace, runner=timed_out())

    assert workspace.resumes == [True, True, False, True]


def test_a_build_that_opens_a_pr_sets_the_resume_count_back(store):
    workspace = FakeWorkspace()
    workspace.unfinished = True
    run(store, workspace, runner=timed_out())

    assert run(store, workspace).startswith("opened ")
    for _ in range(3):
        run(store, workspace, runner=timed_out())

    assert workspace.resumes == [True, True, True, True, False]


CUT_OFF = "GitKeeper closed while this build was running"


def failures(store):
    db = sqlite3.connect(store.path)
    try:
        query = "SELECT number, detail FROM events WHERE kind = 'builder_failed'"
        return db.execute(query).fetchall()
    finally:
        db.close()


def leave_claim(store, **claimed):
    store.record_event(REPO, 308, "builder_start", BRANCH, at=NOW)
    store.set_setting(f"builder_claim/{REPO}", json.dumps({"number": 308, **claimed}))


def test_a_claim_left_at_startup_is_recorded_as_a_cut_off_build_once(store):
    leave_claim(store, started_at=NOW.isoformat())

    end_cut_off_build(store, REPO)
    end_cut_off_build(store, REPO)

    detail = f"{CUT_OFF} (started {NOW.astimezone():%Y-%m-%d %H:%M})."
    assert failures(store) == [(308, detail)]
    assert store.last_build_failure() == (REPO, 308, detail)
    assert claim(store, REPO) is None
    assert run(store).startswith("opened ")


@pytest.mark.parametrize("started_at", [{}, {"started_at": "yesterday"}, {"started_at": None}])
def test_a_cut_off_build_without_a_readable_start_time_is_still_recorded(store, started_at):
    leave_claim(store, **started_at)

    end_cut_off_build(store, REPO)

    assert failures(store) == [(308, f"{CUT_OFF}.")]


@pytest.mark.parametrize("raw", ["", "not json", "[]", "{}", '{"number": "308"}'])
def test_no_claim_or_an_unreadable_one_records_nothing(store, raw):
    store.set_setting(f"builder_claim/{REPO}", raw)

    end_cut_off_build(store, REPO)

    assert failures(store) == []
    assert claim(store, REPO) is None


def test_a_build_that_ended_by_itself_gets_no_second_event(store):
    run(store, runner=FakeRunner(RunResult("", "other", "timeout")))
    end_cut_off_build(store, REPO)

    assert failures(store) == [(308, "timeout")]


@pytest.mark.parametrize(
    "outcome", ["builder_failed", "builder_no_commit", "builder_pr", "builder_stopped"]
)
def test_an_outcome_recorded_just_before_the_app_closed_is_kept(store, outcome):
    leave_claim(store, started_at=NOW.isoformat())
    store.record_event(REPO, 308, outcome, "GitKeeper is closing.", at=NOW)

    end_cut_off_build(store, REPO)

    assert all(CUT_OFF not in detail for _, detail in failures(store))
    assert claim(store, REPO) is None


def test_an_older_outcome_does_not_hide_a_cut_off_build(store):
    run(store, runner=FakeRunner(RunResult("", "other", "timeout")))
    leave_claim(store)

    end_cut_off_build(store, REPO)

    assert failures(store) == [(308, "timeout"), (308, f"{CUT_OFF}.")]


def problems(store):
    db = sqlite3.connect(store.path)
    try:
        runs = [row[0] for row in db.execute("SELECT run_id FROM run_usage ORDER BY rowid")] or [""]
    finally:
        db.close()
    found = [p for p in store.problems() if p.resolved_at is None]
    return [(p.code, p.severity, p.number, p.run_id == runs[-1]) for p in found]


@pytest.mark.parametrize(
    ("result", "head", "code"),
    [
        (RunResult("", "other", "exit code 1"), "head", "builder.failed"),
        (RunResult("", "other", "timeout"), "head", "model.timeout"),
        (RunResult("", "limit", "429"), "head", "model.limit"),
        (RunResult("", "limit", "Model not found: go/gone."), "head", "builder.failed"),
        (RunResult("I looked around.", "none", ""), "base", "builder.failed"),
        (RunResult("I looked around.", "other", ""), "head", "builder.failed"),
    ],
)
def test_a_failed_build_is_one_problem_until_a_build_opens_a_pr(store, result, head, code):
    run(store, FakeWorkspace(head=head), runner=FakeRunner(result))
    assert problems(store) == [(code, "stopped", 308, True)]
    assert store.finished_steps() == {}
    assert "I looked around" not in store.problems()[0].detail  # Replies stay in the run's files.

    with sqlite3.connect(store.path) as db:
        db.execute("DELETE FROM model_rest")
    db.close()
    assert run(store).startswith("opened ")
    assert problems(store) == []


def test_a_build_that_opened_its_pr_closes_every_problem_of_its_issue_only(store):
    for code in CODES:
        for number in (308, 999):
            store.record_problem(
                "build", "stopped", code, "", "", repository=REPO, number=number, at=NOW
            )
    assert run(store).startswith("opened ")
    assert {p.number for p in store.problems()} == {999}


def test_a_git_failure_and_a_cut_off_build_are_problems(store):
    class Broken(FakeWorkspace):
        def prepare_new(self, repository, branch, base, **kwargs):
            raise WorkspaceError("disk full")

    with pytest.raises(WorkspaceError):
        run(store, Broken())
    assert problems(store) == [("workspace.error", "stopped", 308, True)]

    leave_claim(store)
    end_cut_off_build(store, REPO)
    assert ("builder.failed", "stopped", 308, True) in problems(store)
