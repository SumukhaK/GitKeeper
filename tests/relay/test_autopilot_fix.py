import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState
from gitkeeper.relay import live_steps, poller
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.autopilot import Autopilot
from gitkeeper.relay.autopilot_fix import fix_once
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.explain import CODES
from gitkeeper.relay.github_reads import PrDetails
from gitkeeper.relay.ladder import save_ladders
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import RunResult, allow_runs, interrupt_runs, run_opencode
from gitkeeper.relay.prompts import PROVE_IT, autopilot_push_addendum
from gitkeeper.relay.state import Phase, PrFacts, PrRecord, advance, verdict_recorded
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.workspace import Workspace
from gitkeeper.relay.workspace import _git as git
from tests.relay.argv_engine import ArgvEngine
from tests.relay.test_opencode import in_thread

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
NEW_HEAD = "b" * 40
BRANCH = "feature/at-06"
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
FLASH, PRO = "opencode-go/deepseek-v4.1-flash", "opencode-go/deepseek-v4-pro"


class FakeGitHub:
    def __init__(self):
        self.head = HEAD
        self.body = "Body"
        self.comments = []
        self.checks = (CheckConclusion.failure,)
        self.check_calls = []

    def get_pr_details(self, repository, number):
        return PrDetails(
            number,
            "AT-06 hosting screen",
            self.body,
            f"https://x/{number}",
            self.head,
            BRANCH,
            repository,
            "SumukhaK",
            False,
            True,
            False,
            None,
        )

    def get_check_state(self, repository, number, head_sha, required):
        self.check_calls.append(head_sha)
        results = tuple(
            CheckResult(c, str(index + 1), head_sha, conclusion)
            for index, (c, conclusion) in enumerate(zip(required, self.checks, strict=False))
        )
        return CheckState(head_sha, tuple(required), results)

    def get_check_annotations(self, repository, check_run_id):
        return ("host_test[debug] failed: screen cleared",)

    def get_job_log(self, repository, job_id):
        return "2026-12-11T05:54:21.6053732Z HostTest > screenCleared FAILED\n"

    def post_pr_comment(self, repository, number, body):
        self.comments.append(body)
        return "url"


class FakeWorkspace:
    def __init__(self):
        self.calls = []
        self.head_sha = HEAD

    def prepare(self, repository, number, branch, head_sha):
        self.calls.append((repository, number, branch, head_sha))
        self.head_sha = head_sha
        return Path("worktree")

    def head(self, worktree):
        return self.head_sha

    def push(self, worktree, branch):
        raise AssertionError("no local push expected")

    def pull_requests(self):
        return []


class FakeRunner:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []
        self.timeouts = []

    def __call__(self, argv, *, timeout_s, limit_patterns, **kwargs):
        self.calls.append(argv)
        self.timeouts.append(timeout_s)
        result = self.results.pop(0)
        return result() if callable(result) else result


def ok(text):
    return RunResult(text, "none", "")


LIMIT = RunResult("", "limit", "429 rate limit")


def pushed(env, text="Fixed and pushed."):
    def apply():
        env.github.head = NEW_HEAD
        return ok(text)

    return apply


@pytest.fixture
def env(tmp_path):
    store = RelayStore(tmp_path / "data" / "relay.sqlite3")
    store.put(
        PrRecord(REPO, 18, HEAD, Phase.changes_requested, 1, 0, None, None),
        worker_prompt="1. Fix the host.",
    )
    github = FakeGitHub()
    actions = RelayActions(github, store, {REPO: {}}, {REPO: ("Android CI",)})
    workspace = FakeWorkspace()
    return SimpleNamespace(store=store, github=github, actions=actions, workspace=workspace)


CONFIG = Config(
    owner="SumukhaK",
    repositories=(REPO,),
    required_checks={REPO: ("Android CI",)},
    autopilot=AutopilotConfig(enabled=True, worker_models=(FLASH, PRO)),
)


def run(env, runner, config=CONFIG, on_push=None, now=NOW, clock=None):
    return fix_once(
        env.actions,
        env.store,
        env.workspace,
        env.github,
        REPO,
        18,
        config=config,
        engine=ArgvEngine(runner or run_opencode),
        now=now,
        **({} if on_push is None else {"on_push": on_push}),
        **({} if clock is None else {"clock": clock}),
    )


def pilot(env, runner):
    reviews = []

    def review(*args, **kwargs):
        reviews.append(args[3])
        return "done"

    autopilot = Autopilot(
        env.actions,
        env.store,
        env.workspace,
        env.github,
        CONFIG,
        engine=ArgvEngine(runner),
        review=review,
        fix=fix_once,
        wake=threading.Event(),
    )
    return autopilot, reviews


def events(env):
    """What the fixes left behind, without the marks of where each one began."""
    db = sqlite3.connect(env.store.path)
    try:
        rows = db.execute(
            "SELECT at, kind, detail FROM events WHERE kind != 'fix_start'"
        ).fetchall()
    finally:
        db.close()
    return rows


def test_pushed_run_comments_the_new_head_and_leaves_the_record_alone(env):
    runner = FakeRunner(pushed(env))
    status = run(env, runner)

    assert status == "pushed by deepseek-v4.1-flash"
    assert env.github.comments == [f"GitKeeper autopilot fix · {FLASH} · pushed · {NEW_HEAD}"]
    argv = runner.calls[0]
    assert argv[argv.index("-m") + 1] == FLASH
    assert argv[argv.index("--dir") + 1] == "worktree"
    assert "--auto" in argv
    assert "--agent" not in argv
    assert "-f" not in argv
    assert runner.timeouts == [1800]
    assert env.workspace.calls == [(REPO, 18, BRANCH, HEAD)]
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert events(env) == []


def test_a_fix_waits_for_the_poll_after_its_own_push(env):
    runner = FakeRunner(pushed(env), ok("Fixed the CI failure."))
    run(env, runner)

    status = run(env, runner)

    assert status == "waiting for GitKeeper to read the new commit"
    assert len(runner.calls) == 1
    assert len(env.workspace.calls) == 1
    assert len(env.github.comments) == 1
    assert events(env) == []
    assert env.store.get(REPO, 18).phase is Phase.changes_requested


def test_a_fix_runs_again_once_the_new_commit_is_stored(env):
    runner = FakeRunner(pushed(env), ok("Nothing left to fix."))
    run(env, runner)
    record = env.store.get(REPO, 18)
    env.store.put(replace(record, head_sha=NEW_HEAD), worker_prompt="2. Fix the port.")

    run(env, runner)

    assert len(runner.calls) == 2
    assert env.workspace.calls[1] == (REPO, 18, BRANCH, NEW_HEAD)


@pytest.mark.parametrize(
    ("phase", "resumed", "fix_runs", "reviews_seen"),
    [
        (Phase.review_needed, "#18: done", 1, [18]),
        (Phase.ci_pending, "waiting for CI on #18", 1, []),
        (Phase.ci_failed, "#18: no push by deepseek-v4.1-flash", 2, []),
    ],
)
def test_two_steps_wait_for_the_poll_after_a_push(env, phase, resumed, fix_runs, reviews_seen):
    runner = FakeRunner(pushed(env), ok("Fixed the CI failure."), ok("Nothing left to fix."))
    autopilot, reviews = pilot(env, runner)

    assert autopilot.step(NOW) == "#18: pushed by deepseek-v4.1-flash"
    assert autopilot.wake.is_set()
    assert autopilot.step(NOW) == "#18: waiting for GitKeeper to read the new commit"
    assert len(runner.calls) == 1
    assert env.workspace.calls == [(REPO, 18, BRANCH, HEAD)]
    assert env.github.comments == [f"GitKeeper autopilot fix · {FLASH} · pushed · {NEW_HEAD}"]
    assert events(env) == []
    assert env.store.get(REPO, 18).phase is Phase.changes_requested

    env.store.put(replace(env.store.get(REPO, 18), head_sha=NEW_HEAD, phase=phase))
    assert autopilot.step(NOW) == resumed
    assert len(runner.calls) == fix_runs
    assert reviews == reviews_seen
    if phase is Phase.ci_failed:
        assert env.workspace.calls[-1] == (REPO, 18, BRANCH, NEW_HEAD)


@pytest.mark.parametrize("did_push", [True, False])
def test_the_push_callback_fires_only_when_a_fix_pushed(env, did_push):
    calls = []
    runner = FakeRunner(pushed(env) if did_push else ok("Nothing pushed."))

    run(env, runner, on_push=lambda: calls.append("push"))

    assert calls == (["push"] if did_push else [])
    assert env.store.finished_steps() == ({REPO: 1} if did_push else {})


def test_no_push_rotates_once_then_blocks_for_worker_no_progress(env):
    status = run(env, FakeRunner(ok("Nothing pushed.")))

    assert status == "no push by deepseek-v4.1-flash"
    assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert any(
        kind == "fix_output" and "Nothing pushed." in detail for _, kind, detail in events(env)
    )

    second = FakeRunner(ok("Still nothing."))
    status = run(env, second)

    assert status == "blocked: worker_no_progress"
    assert second.calls[0][second.calls[0].index("-m") + 1] == PRO
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.blocked
    assert record.blocked_reason == "worker_no_progress"
    assert env.github.comments[-1].startswith(
        f"GitKeeper autopilot fix · {PRO} · blocked · no push"
    )
    assert sum(1 for _, kind, _ in events(env) if kind == "fix_no_push") == 2


def test_reset_after_two_no_push_fixes_runs_a_fix_and_never_a_second_review(env):
    """PR #628 on 21 Dec 2026: each Reset sent the same head back to a review."""
    env.store.put(PrRecord(REPO, 18, HEAD, Phase.review_needed, 0, 0, None, None))
    runner = FakeRunner(*[ok("Too big, pushed nothing.")] * 4)
    autopilot, reviews = pilot(env, runner)

    def review(*args, **kwargs):
        reviews.append(args[3])
        record = replace(env.store.get(REPO, 18), phase=Phase.changes_requested, review_rounds=1)
        env.store.put(record, worker_prompt="1. Fix the host.")
        return "changes requested"

    autopilot.review = review
    later = [NOW + timedelta(hours=n) for n in range(5)]
    for at in later[:3]:
        autopilot.step(at)
    assert env.store.get(REPO, 18).blocked_reason == "worker_no_progress"

    env.actions.reset(REPO, 18)
    polled = advance(env.store.get(REPO, 18), PrFacts(HEAD, True, False, False, "passed"))
    env.store.put(polled)

    assert "no push by" in autopilot.step(later[3])
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert autopilot.step(later[4]) == "#18: blocked: worker_no_progress"
    assert reviews == [18]
    assert len(runner.calls) == 4


def test_a_fix_that_cannot_fit_the_size_limit_blocks_after_one_run(env):
    reply = "The full change is too big.\n\nBLOCKED: size_cap 624/400\n"
    runner = FakeRunner(ok(reply))

    assert run(env, runner) == "blocked: size_cap 624/400"

    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "size_cap: 624/400")
    assert len(runner.calls) == 1
    assert env.store.resting_models(NOW) == {}
    assert env.github.comments == [
        f"GitKeeper autopilot fix · {FLASH} · blocked · size_cap 624/400\n\n{reply.strip()}"
    ]


@pytest.mark.parametrize(
    "reply",
    [
        "BLOCKED: size_cap about 624/400",
        "BLOCKED: size_cap 624",
        "`BLOCKED: size_cap 624/400`",
        "BLOCKED: size_cap 624/400\nI pushed nothing.",
    ],
)
def test_a_malformed_size_cap_line_is_an_ordinary_run_without_a_push(env, reply):
    assert run(env, FakeRunner(ok(reply))) == "no push by deepseek-v4.1-flash"
    assert env.store.get(REPO, 18).phase is Phase.changes_requested


def test_a_run_that_pushed_is_not_blocked_by_a_size_cap_line(env):
    runner = FakeRunner(pushed(env, "BLOCKED: size_cap 624/400"))
    assert run(env, runner) == "pushed by deepseek-v4.1-flash"
    assert env.store.get(REPO, 18).phase is Phase.changes_requested


def test_first_model_limit_rests_it_and_the_second_pushes(env):
    runner = FakeRunner(LIMIT, pushed(env))
    status = run(env, runner)

    assert [c[c.index("-m") + 1] for c in runner.calls] == [FLASH, PRO]
    assert status == "pushed by deepseek-v4-pro"
    assert env.github.comments == [f"GitKeeper autopilot fix · {PRO} · pushed · {NEW_HEAD}"]
    assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=60)}


def test_a_fix_run_records_the_model_that_ran(env):
    status = run(env, FakeRunner(pushed(env)))

    assert status == "pushed by deepseek-v4.1-flash"
    assert env.store.last_model(REPO, 18) == FLASH


def test_the_model_that_pushes_is_the_last_model(env):
    status = run(env, FakeRunner(LIMIT, pushed(env)))

    assert status == "pushed by deepseek-v4-pro"
    assert env.store.last_model(REPO, 18) == PRO


def test_a_no_push_run_still_records_the_model_that_ran(env):
    status = run(env, FakeRunner(ok("Nothing pushed.")))

    assert status == "no push by deepseek-v4.1-flash"
    assert env.store.last_model(REPO, 18) == FLASH


def test_all_models_resting_waits_without_side_effects(env):
    until = NOW + timedelta(minutes=30)
    env.store.rest_model(FLASH, until)
    env.store.rest_model(PRO, until)
    runner = FakeRunner()

    status = run(env, runner)

    assert runner.calls == []
    assert status == f"waiting: all worker models resting until {until.astimezone():%H:%M}"
    assert env.workspace.calls == []
    assert env.github.comments == []
    assert env.store.get(REPO, 18).phase is Phase.changes_requested


def test_waiting_reports_the_worker_models_resume_time_not_other_models(env):
    env.store.rest_model("opencode-go/kimi-k3.1-pro", NOW + timedelta(minutes=5))
    env.store.rest_model(FLASH, NOW + timedelta(minutes=30))
    env.store.rest_model(PRO, NOW + timedelta(minutes=60))

    status = run(env, FakeRunner())
    until = NOW + timedelta(minutes=30)

    assert status == f"waiting: all worker models resting until {until.astimezone():%H:%M}"


def test_every_model_limited_fails_with_the_limit_and_rests_from_the_end_time(env):
    end = NOW + timedelta(minutes=8)
    current = [NOW]
    message = "Free usage limit reached (monthly, resets in 3d)"

    def runner(argv, *, timeout_s, limit_patterns, **kwargs):
        current[0] = end
        return RunResult("", "limit", message)

    status = fix_once(
        env.actions,
        env.store,
        env.workspace,
        env.github,
        REPO,
        18,
        config=CONFIG,
        engine=ArgvEngine(runner),
        now=NOW,
        clock=lambda: current[0],
    )

    assert status == f"fix failed: deepseek-v4-pro: {message}"
    assert env.github.comments == []
    assert env.store.resting_models(end) == {
        FLASH: end + timedelta(days=3),
        PRO: end + timedelta(days=3),
    }
    db = sqlite3.connect(env.store.path)
    try:
        rows = db.execute(
            "SELECT at, kind, model, outcome FROM run_usage ORDER BY rowid"
        ).fetchall()
    finally:
        db.close()
    assert rows == [
        (end.isoformat(), "fix", FLASH, "limit"),
        (end.isoformat(), "fix", PRO, "limit"),
    ]
    assert any(kind == "fix_failed" and message in detail for _, kind, detail in events(env))


def test_a_limit_is_reported_even_after_an_earlier_no_push(env):
    no_push_detail = f"{HEAD} changes_requested"
    env.store.record_event(REPO, 18, "fix_no_push", no_push_detail, at=NOW)
    message = "Free usage limit reached (monthly, resets in 3d)"

    status = run(env, FakeRunner(RunResult("", "limit", message), RunResult("", "limit", message)))

    assert status == f"fix failed: deepseek-v4-pro: {message}"
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    assert any(kind == "fix_failed" and message in detail for _, kind, detail in events(env))
    assert sum(1 for _, kind, _ in events(env) if kind == "fix_no_push") == 1


def test_worker_errors_rotate_models_and_retain_output(env):
    runner = FakeRunner(
        RunResult("", "other", "timeout"),
        RunResult("", "other", "bad model"),
    )
    status = run(env, runner)

    assert status == "fix failed: bad model"
    assert [c[c.index("-m") + 1] for c in runner.calls] == [FLASH, PRO]
    assert env.store.get(REPO, 18).phase is Phase.changes_requested
    details = [detail for _, kind, detail in events(env) if kind == "fix_output"]
    assert any("timeout" in detail for detail in details)
    assert any("bad model" in detail for detail in details)
    assert sum(1 for _, kind, _ in events(env) if kind == "fix_no_push") == 0


def test_changes_phase_sends_the_stored_worker_prompt(env):
    runner = FakeRunner(ok("Fixed."))
    run(env, runner)

    message = runner.calls[0][-1]
    assert "1. Fix the host." in message
    assert "CI-fix" not in message
    assert autopilot_push_addendum(BRANCH) in message
    assert message.count(PROVE_IT) == 1
    assert message.index("1. Fix the host.") < message.index("git push origin HEAD:")


def test_ci_failed_phase_sends_the_ci_fix_prompt(env):
    env.store.put(PrRecord(REPO, 18, HEAD, Phase.ci_failed, 0, 1, None, None))
    runner = FakeRunner(ok("Fixed."))
    run(env, runner)

    message = runner.calls[0][-1]
    assert "CI-fix attempt 1 of 3" in message
    assert "Android CI" in message
    assert "host_test[debug] failed: screen cleared" in message
    assert "HostTest > screenCleared FAILED" in message
    assert "1. Fix the host." not in message
    assert autopilot_push_addendum(BRANCH) in message
    assert message.count(PROVE_IT) == 1


def test_wrong_phase_is_refused_without_a_run(env):
    env.store.put(PrRecord(REPO, 18, HEAD, Phase.review_needed, 0, 0, None, None))
    runner = FakeRunner()

    with pytest.raises(ValueError, match="review_needed"):
        run(env, runner)

    assert runner.calls == []
    assert env.workspace.calls == []
    assert env.github.comments == []


def test_a_saved_worker_ladder_is_used_on_the_next_run(env):
    save_ladders(env.store, (PRO, FLASH), (PRO,), Catalog(models=(PRO, FLASH)))
    runner = FakeRunner(pushed(env))
    status = run(env, runner)

    assert status == "pushed by deepseek-v4-pro"
    argv = runner.calls[0]
    assert argv[argv.index("-m") + 1] == PRO


def test_every_fix_call_records_its_usage(env):
    runner = FakeRunner(LIMIT, RunResult("", "other", "bad model"))

    run(env, runner)

    db = sqlite3.connect(env.store.path)
    try:
        rows = db.execute("SELECT number, kind, model, outcome FROM run_usage").fetchall()
    finally:
        db.close()
    assert rows == [(18, "fix", FLASH, "limit"), (18, "fix", PRO, "other")]


def event_kinds(store):
    db = sqlite3.connect(store.path)
    try:
        rows = db.execute("SELECT kind FROM events WHERE kind != 'fix_start'")
        return [kind for (kind,) in rows]
    finally:
        db.close()


@pytest.mark.parametrize("phase", [Phase.changes_requested, Phase.ci_failed])
def test_stop_during_a_fix_costs_nothing_and_the_same_fix_runs_again(env, phase):
    before = PrRecord(REPO, 18, HEAD, phase, 1, 1, None, None)
    env.store.put(before, worker_prompt="1. Fix the host.")

    for _ in range(3):
        assert run(env, FakeRunner(RunResult("", "interrupted", ""))) == "fix stopped"

    assert env.store.get(REPO, 18) == before
    assert event_kinds(env.store) == [] and env.github.comments == []
    assert env.store.resting_models(NOW) == {}

    assert run(env, FakeRunner(pushed(env))).startswith("pushed by")


def test_start_pressed_before_the_old_process_has_gone_still_costs_nothing(env, held_model):
    before = env.store.get(REPO, 18)
    held_model.exits.clear()
    path = env.store.path

    def fix():
        store = RelayStore(path)  # sqlite connections stay on their own thread
        try:
            actions = RelayActions(env.github, store, {REPO: {}}, {REPO: ("Android CI",)})
            return run(SimpleNamespace(**{**vars(env), "store": store, "actions": actions}), None)
        finally:
            store.close()

    thread, outcome = in_thread(fix)
    assert held_model.started.wait(5)
    interrupt_runs()
    allow_runs()
    held_model.exits.set()
    thread.join(5)

    assert outcome == ["fix stopped"]
    assert env.store.get(REPO, 18) == before
    assert event_kinds(env.store) == [] and env.github.comments == []


@pytest.mark.parametrize(
    ("phase", "kind"), [(Phase.ci_failed, "fix_ci"), (Phase.changes_requested, "fix")]
)
def test_the_live_step_says_what_the_fix_is_for(env, phase, kind):
    env.store.put(replace(env.store.get(REPO, 18), phase=phase, ci_attempts=1))
    seen = []

    def note():
        seen.append(live_steps.current("reviewer").kind)
        env.github.head = NEW_HEAD
        return ok("done")

    run(env, FakeRunner(note))
    assert seen == [kind]
    assert live_steps.current("reviewer") is None


def problems(env):
    with closing(sqlite3.connect(env.store.path)) as db:
        runs = [row[0] for row in db.execute("SELECT run_id FROM run_usage ORDER BY rowid")]
    found = [p for p in env.store.problems() if p.resolved_at is None]
    return [(p.code, p.severity, p.number, p.run_id == runs[-1]) for p in found]


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (RunResult("", "other", "exit code 1"), "worker.failed"),
        (RunResult("", "other", "timeout"), "model.timeout"),
        (LIMIT, "model.limit"),
        (RunResult("", "limit", "Model not found: go/gone."), "worker.failed"),
    ],
)
def test_a_fix_that_every_model_failed_is_one_problem(env, result, code):
    run(env, FakeRunner(result, result))
    assert problems(env) == [(code, "warning", 18, True)]


def test_a_problem_names_only_the_models_of_its_own_fix(env):
    failed = RunResult("", "other", "exit code 1")
    run(env, FakeRunner(LIMIT, failed))
    run(env, FakeRunner(failed), now=NOW + timedelta(minutes=5))

    assert env.store.models_of(env.store.problems()[0]) == [PRO]


def test_a_fix_that_the_next_model_finishes_is_no_problem(env):
    run(env, FakeRunner(RunResult("", "other", "exit code 1"), pushed(env)))
    assert problems(env) == []


def test_a_pushed_fix_closes_every_problem_of_its_pr_only(env):
    for code in CODES:
        for number in (18, 999):
            env.store.record_problem(
                "fix", "stopped", code, "", "", repository=REPO, number=number, at=NOW
            )
    assert run(env, FakeRunner(pushed(env))).startswith("pushed by")
    assert {p.number for p in env.store.problems()} == {999}


def test_a_failed_fix_keeps_the_models_reply_out_of_its_status_line(env):
    status = run(env, FakeRunner(*[RunResult("A reply", "other", "")] * 2))
    assert status == "fix failed: no error message"


@pytest.mark.parametrize("last", ["Nothing to change.", "BLOCKED: size_cap 412/400"])
def test_a_pr_blocked_after_a_fix_without_a_push_is_a_problem(env, last):
    env.store.record_event(REPO, 18, "fix_no_push", f"{HEAD} changes_requested", at=NOW)
    run(env, FakeRunner(ok(last)))
    assert env.store.get(REPO, 18).phase is Phase.blocked
    assert problems(env) == [("worker.no_push", "stopped", 18, True)]


def ci_failed(env):
    env.store.put(PrRecord(REPO, 18, HEAD, Phase.ci_failed, 0, 1, None, None))


def no_push_events(env):
    return [detail for _, kind, detail in events(env) if kind == "fix_no_push"]


def test_checks_that_passed_without_a_push_are_not_a_failed_fix(env):
    ci_failed(env)
    calls = []

    def repaired():
        env.github.checks = (CheckConclusion.success,)
        return ok("Repaired the PR description.")

    status = run(env, FakeRunner(repaired), on_push=lambda: calls.append("wake"))

    assert status == "waiting for GitKeeper to read the passing checks"
    assert calls == ["wake"]
    assert env.github.comments == []
    assert env.store.resting_models(NOW) == {}
    assert no_push_events(env) == []
    assert env.store.get(REPO, 18).phase is Phase.ci_failed
    assert env.github.check_calls.count(HEAD) >= 2
    assert env.github.check_calls[-1] == HEAD


@pytest.mark.parametrize(
    ("checks", "status"),
    [
        ((CheckConclusion.success,), "waiting for GitKeeper to read the passing checks"),
        ((CheckConclusion.action_required,), "waiting for the checks to finish"),
    ],
    ids=["checks-passed", "checks-running"],
)
def test_no_fix_starts_while_the_record_still_says_the_checks_failed(env, checks, status):
    ci_failed(env)
    env.github.checks = checks
    runner = FakeRunner()

    assert run(env, runner) == status

    assert runner.calls == []
    assert env.workspace.calls == []
    assert env.github.comments == []
    assert no_push_events(env) == []
    assert env.store.resting_models(NOW) == {}


def test_checks_still_running_after_a_no_push_run_wait_for_them(env):
    ci_failed(env)

    def still_running():
        env.github.checks = (CheckConclusion.action_required,)
        return ok("Repaired the PR description.")

    runner = FakeRunner(still_running, ok("Should not run."))

    assert run(env, runner) == "waiting for the checks to finish"

    assert len(runner.calls) == 1
    assert env.github.comments == []
    assert env.store.resting_models(NOW) == {}
    assert no_push_events(env) == []


@pytest.mark.parametrize("phase", [Phase.ci_failed, Phase.changes_requested])
def test_a_no_push_run_with_checks_still_failing_keeps_todays_behaviour(env, phase):
    env.store.put(PrRecord(REPO, 18, HEAD, phase, 1, 1, None, None))

    assert run(env, FakeRunner(ok("Nothing pushed."))) == "no push by deepseek-v4.1-flash"
    assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
    assert env.github.comments == [
        f"GitKeeper autopilot fix · {FLASH} · failed · no push\n\nNothing pushed."
    ]
    assert no_push_events(env) == [f"{HEAD} {phase.value}"]
    assert env.store.get(REPO, 18).phase is phase

    assert run(env, FakeRunner(ok("Still nothing."))) == "blocked: worker_no_progress"
    assert env.store.get(REPO, 18).blocked_reason == "worker_no_progress"
    assert len(no_push_events(env)) == 2


C = CheckConclusion
ONE = ("Android CI",)
TWO = ("Android CI", "PR rules")
PASSED_LINE = "waiting for GitKeeper to read the passing checks"
RUNNING_LINE = "waiting for the checks to finish"
NO_PUSH_LINE = "no push by deepseek-v4.1-flash"

CHECK_CASES = [
    (ONE, (C.success,), "passed", PASSED_LINE),
    (ONE, (C.failure,), "failed", ""),
    (ONE, (C.cancelled,), "infra", ""),
    (ONE, (C.timed_out,), "infra", ""),
    (ONE, (C.startup_failure,), "infra", ""),
    (ONE, (C.neutral,), "pending", RUNNING_LINE),
    (ONE, (C.skipped,), "pending", RUNNING_LINE),
    (ONE, (C.action_required,), "pending", RUNNING_LINE),
    (ONE, (C.stale,), "pending", RUNNING_LINE),
    (TWO, (C.success, C.failure), "failed", ""),
    (TWO, (C.failure, C.success), "failed", ""),
    (TWO, (C.success, C.cancelled), "infra", ""),
    (TWO, (C.success, C.action_required), "pending", RUNNING_LINE),
    (TWO, (C.neutral, C.skipped), "pending", RUNNING_LINE),
    (TWO, (C.success,), "pending", RUNNING_LINE),
]


def poller_outcome(env, required):
    state = env.github.get_check_state(REPO, 18, HEAD, required)
    return poller._check_outcome(state)


@pytest.mark.parametrize(("required", "checks", "outcome", "waiting"), CHECK_CASES)
def test_the_fix_gate_agrees_with_the_poller_for_every_conclusion(
    env, required, checks, outcome, waiting
):
    ci_failed(env)
    env.actions.required_checks[REPO] = required
    env.github.checks = checks

    assert poller_outcome(env, required) == outcome
    assert run(env, FakeRunner(ok("Nothing pushed."))) == (waiting or NO_PUSH_LINE)

    if waiting:
        assert env.github.comments == []
        assert env.store.resting_models(NOW) == {}
        assert no_push_events(env) == []
        assert env.workspace.calls == []
    else:
        assert env.github.comments == [
            f"GitKeeper autopilot fix · {FLASH} · failed · no push\n\nNothing pushed."
        ]
        assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
        assert no_push_events(env) == [f"{HEAD} ci_failed"]
    assert env.store.get(REPO, 18).phase is Phase.ci_failed


@pytest.mark.parametrize(("required", "checks", "outcome", "waiting"), CHECK_CASES)
def test_the_no_push_gate_agrees_with_the_poller_for_every_conclusion(
    env, required, checks, outcome, waiting
):
    ci_failed(env)
    env.actions.required_checks[REPO] = required
    assert poller_outcome(env, required) == "failed"
    woken = []

    def repaired():
        env.github.checks = checks
        return ok("Repaired the PR description.")

    runner = FakeRunner(repaired)
    assert run(env, runner, on_push=lambda: woken.append("wake")) == (waiting or NO_PUSH_LINE)
    assert len(runner.calls) == 1

    if waiting:
        assert woken == ["wake"]
        assert env.github.comments == []
        assert env.store.resting_models(NOW) == {}
        assert no_push_events(env) == []
    else:
        assert woken == []
        assert env.github.comments == [
            f"GitKeeper autopilot fix · {FLASH} · failed · no push\n\nRepaired the PR description."
        ]
        assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
        assert no_push_events(env) == [f"{HEAD} ci_failed"]

    second = FakeRunner(ok("Still nothing."))
    assert run(env, second) == (waiting or "blocked: worker_no_progress")
    assert len(second.calls) == (0 if waiting else 1)
    assert env.store.get(REPO, 18).blocked_reason == (None if waiting else "worker_no_progress")


@pytest.mark.parametrize(
    ("checks", "status"),
    [
        ((C.success,), PASSED_LINE),
        ((C.action_required,), RUNNING_LINE),
        ((C.failure,), None),
    ],
    ids=["checks-passed", "checks-running", "checks-still-failing"],
)
def test_a_no_model_run_rereads_the_checks_before_finalizing(env, checks, status):
    ci_failed(env)
    env.store.rest_model(FLASH, NOW)
    env.store.rest_model(PRO, NOW)
    woken = []

    def clock():
        env.github.checks = checks
        return NOW - timedelta(minutes=1)

    result = run(env, FakeRunner(), on_push=lambda: woken.append("wake"), clock=clock)

    assert env.github.check_calls == [HEAD, HEAD, HEAD]
    if status is None:
        assert result.startswith("waiting: all worker models resting")
        assert no_push_events(env) == [f"{HEAD} ci_failed"]
        assert woken == []
    else:
        assert result == status
        assert no_push_events(env) == []
        assert woken == ["wake"]
    assert env.github.comments == []
    assert env.store.get(REPO, 18).phase is Phase.ci_failed


def improved_description(env):
    def improved():
        env.github.body = "Body with the missing verification."
        return ok("Improved the description.")

    return improved


def test_a_description_only_fix_gets_the_next_review(env):
    runner = FakeRunner(improved_description(env))
    autopilot, reviews = pilot(env, runner)

    assert autopilot.step(NOW) == "#18: description updated by deepseek-v4.1-flash"
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.review_needed
    assert record.head_sha == HEAD
    assert record.review_rounds == 1
    assert record.reviewed_sha is None
    assert autopilot.wake.is_set()
    assert env.github.comments == []
    assert env.store.resting_models(NOW) == {}
    assert no_push_events(env) == []

    assert autopilot.step(NOW) == "#18: done"
    assert reviews == [18]
    assert len(runner.calls) == 1


def test_a_comment_alone_keeps_todays_no_push_behaviour(env):
    def commented():
        env.github.post_pr_comment(REPO, 18, "A reply, but no new description.")
        return ok("Replied on the PR.")

    woken = []
    status = run(env, FakeRunner(commented), on_push=lambda: woken.append("wake"))

    assert status == NO_PUSH_LINE
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.changes_requested
    assert record.review_rounds == 1
    assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
    assert env.github.comments[0] == "A reply, but no new description."
    assert "failed · no push" in env.github.comments[-1]
    assert no_push_events(env) == [f"{HEAD} changes_requested"]
    assert woken == []


def test_a_description_change_on_a_failed_checks_fix_keeps_todays_behaviour(env):
    ci_failed(env)
    woken = []

    status = run(env, FakeRunner(improved_description(env)), on_push=lambda: woken.append("wake"))

    assert status == NO_PUSH_LINE
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.ci_failed
    assert record.review_rounds == 0
    assert env.store.resting_models(NOW) == {FLASH: NOW + timedelta(minutes=10)}
    assert env.github.comments == [
        f"GitKeeper autopilot fix · {FLASH} · failed · no push\n\nImproved the description."
    ]
    assert no_push_events(env) == [f"{HEAD} ci_failed"]
    assert woken == []


def test_a_description_only_fix_keeps_the_review_round_limit(env):
    env.store.put(replace(env.store.get(REPO, 18), review_rounds=2))
    autopilot, _ = pilot(env, FakeRunner(improved_description(env)))

    def review(*args, **kwargs):
        awaiting = replace(env.store.get(REPO, 18), phase=Phase.awaiting_verdict)
        env.store.put(verdict_recorded(awaiting, approved=False))
        return "changes requested"

    autopilot.review = review

    assert autopilot.step(NOW) == "#18: description updated by deepseek-v4.1-flash"
    assert autopilot.step(NOW) == "#18: changes requested"
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.blocked
    assert record.blocked_reason == "review_rounds_exhausted"


def test_a_description_only_fix_drops_the_verdict_of_the_reviewed_head(env):
    awaiting = replace(env.store.get(REPO, 18), phase=Phase.awaiting_verdict)
    reviewed = replace(verdict_recorded(awaiting, approved=False), reviewed_sha=HEAD)
    env.store.put(reviewed)
    autopilot, reviews = pilot(env, FakeRunner(improved_description(env)))

    assert autopilot.step(NOW) == "#18: description updated by deepseek-v4.1-flash"
    record = env.store.get(REPO, 18)
    assert record.phase is Phase.review_needed
    assert record.head_sha == HEAD
    assert record.reviewed_sha is None
    assert record.review_rounds == reviewed.review_rounds

    env.store.put(advance(record, PrFacts(HEAD, True, False, False, "passed")))

    assert autopilot.step(NOW) == "#18: done"
    assert reviews == [18]
    assert env.store.get(REPO, 18).review_rounds == reviewed.review_rounds


def local_remote(tmp_path):
    seed = tmp_path / "seed"
    git(["git", "init", "-q", "-b", "main", str(seed)])
    (seed / "hello.txt").write_text("hi", encoding="utf-8")
    git(["git", "-C", str(seed), "add", "hello.txt"])
    owner = ("-C", str(seed), "-c", "user.name=T", "-c", "user.email=t@e")
    git(["git", *owner, "commit", "-q", "-m", "seed"])
    git(["git", "-C", str(seed), "checkout", "-q", "-b", BRANCH])
    (seed / "fix.txt").write_text("fixed", encoding="utf-8")
    git(["git", "-C", str(seed), "add", "fix.txt"])
    git(["git", *owner, "commit", "-q", "-m", "fix"])
    head = git(["git", "-C", str(seed), "rev-parse", "HEAD"]).stdout.strip()
    git(["git", "-C", str(seed), "checkout", "-q", "main"])
    remote = tmp_path / "remote.git"
    git(["git", "clone", "--bare", "-q", str(seed), str(remote)])
    return remote, seed, head


def local_workspace(tmp_path, remote):
    def run(argv):
        argv = list(argv)
        if argv[:2] == ["git", "clone"] and argv[2].startswith("https://github.com/"):
            argv = ["git", "clone", str(remote), argv[3]]
        return git(argv)

    return Workspace(tmp_path / "work", run=run)


def local_env(tmp_path, head):
    store = RelayStore(tmp_path / "data" / "relay.sqlite3")
    store.put(
        PrRecord(REPO, 18, head, Phase.changes_requested, 1, 0, None, None),
        worker_prompt="1. Fix the host.",
    )
    github = FakeGitHub()
    github.head = head
    actions = RelayActions(github, store, {REPO: {}}, {REPO: ("Android CI",)})
    return SimpleNamespace(store=store, github=github, actions=actions)


def local_commit(folder, name="changed.txt"):
    (folder / name).write_text("fixed\n", encoding="utf-8")
    owner = ("-C", str(folder), "-c", "user.name=Sarvam", "-c", "user.email=s@e")
    git(["git", "-C", str(folder), "add", "--all"])
    git(["git", *owner, "commit", "-q", "-m", "Changes by Sarvam Code"])


def test_a_fix_with_local_commits_is_pushed_to_the_pull_request(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    woken = []

    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"

    def commit():
        local_commit(worktree)
        return ok("Fixed and committed.")

    status = run(env, FakeRunner(commit), on_push=lambda: woken.append("wake"))

    pushed = git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip()
    local = env.workspace.head(worktree)
    assert status == "pushed by deepseek-v4.1-flash"
    assert pushed == local and pushed != head
    assert woken == ["wake"]
    assert env.github.comments == [f"GitKeeper autopilot fix · {FLASH} · pushed · {pushed}"]
    assert env.store.finished_steps() == {REPO: 1}
    assert events(env) == []


def test_a_fix_is_not_pushed_when_the_branch_moved_on(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    moved = []
    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"

    def commit():
        local_commit(worktree)
        git(["git", "-C", str(seed), "checkout", "-q", BRANCH])
        (seed / "theirs.txt").write_text("theirs\n", encoding="utf-8")
        git(["git", "-C", str(seed), "add", "theirs.txt"])
        owner = ("-C", str(seed), "-c", "user.name=T", "-c", "user.email=t@e")
        git(["git", *owner, "commit", "-q", "-m", "theirs"])
        git(["git", "-C", str(seed), "push", "-q", str(remote), BRANCH])
        moved.append(git(["git", "-C", str(seed), "rev-parse", "HEAD"]).stdout.strip())
        env.github.head = moved[0]
        return ok("Fixed and committed.")

    status = run(env, FakeRunner(commit))

    remote_head = git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip()
    assert remote_head == moved[0]
    assert status == "not pushed by deepseek-v4.1-flash: the branch moved on"
    assert env.github.comments == []
    assert env.store.resting_models(NOW) == {}


def test_a_size_cap_reply_blocks_without_pushing_the_local_commit(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"

    def commit():
        local_commit(worktree)
        return ok("Too big.\n\nBLOCKED: size_cap 520/400")

    status = run(env, FakeRunner(commit))

    assert git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip() == head
    assert status == "blocked: size_cap 520/400"
    record = env.store.get(REPO, 18)
    assert (record.phase, record.blocked_reason) == (Phase.blocked, "size_cap: 520/400")


def test_a_remote_that_refuses_push_is_a_problem_and_then_no_progress(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"

    def commit():
        local_commit(worktree)
        return ok("Fixed and committed.")

    assert run(env, FakeRunner(commit)) == "no push by deepseek-v4.1-flash"
    assert [
        (problem.code, problem.severity, problem.number)
        for problem in env.store.problems()
        if problem.resolved_at is None
    ] == [("workspace.error", "warning", 18)]
    assert env.github.comments == [
        f"GitKeeper autopilot fix · {FLASH} · failed · no push\n\n"
        "GitKeeper could not push the commit."
    ]
    assert str(tmp_path) not in env.github.comments[-1]

    assert run(env, FakeRunner(commit)) == "blocked: worker_no_progress"
    assert env.store.get(REPO, 18).phase is Phase.blocked
    assert git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip() == head


def test_a_refused_workflow_change_is_named_on_the_pull_request(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    hook = remote / "hooks" / "pre-receive"
    hook.write_text(
        "#!/bin/sh\necho 'refusing to allow it to update workflow x' >&2\nexit 1\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)

    def commit():
        local_commit(env.workspace.root / "SumukhaK__Setu-mobile__pr18")
        return ok("Fixed and committed.")

    run(env, FakeRunner(commit))

    (comment,) = env.github.comments
    assert "GitHub refused the push: it changes a workflow" in comment
    assert str(tmp_path) not in comment


def test_a_model_push_and_a_remaining_local_commit_are_both_on_the_remote(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"
    pushed = []

    def model():
        local_commit(worktree, "first.txt")
        git(["git", "-C", str(worktree), "push", "origin", f"HEAD:{BRANCH}"])
        pushed.append(git(["git", "-C", str(worktree), "rev-parse", "HEAD"]).stdout.strip())
        env.github.head = pushed[0]
        local_commit(worktree, "second.txt")
        return ok("Pushed one commit and left one.")

    status = run(env, FakeRunner(model))

    local = env.workspace.head(worktree)
    remote_head = git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip()
    ancestor = git(
        ["git", "-C", str(remote), "merge-base", "--is-ancestor", pushed[0], BRANCH]
    ).returncode
    assert status == "pushed by deepseek-v4.1-flash"
    assert local != pushed[0]
    assert remote_head == local
    assert ancestor == 0
    assert env.github.comments == [f"GitKeeper autopilot fix · {FLASH} · pushed · {local}"]


def test_a_model_push_is_not_overwritten_when_another_clone_pushes_on_top(tmp_path):
    remote, seed, head = local_remote(tmp_path)
    env = local_env(tmp_path, head)
    env.workspace = local_workspace(tmp_path, remote)
    worktree = env.workspace.root / "SumukhaK__Setu-mobile__pr18"
    theirs = []

    def model():
        local_commit(worktree, "model.txt")
        git(["git", "-C", str(worktree), "push", "origin", f"HEAD:{BRANCH}"])
        git(["git", "-C", str(seed), "checkout", "-q", BRANCH])
        git(["git", "-C", str(seed), "fetch", "-q", str(remote), BRANCH])
        git(["git", "-C", str(seed), "reset", "-q", "--hard", "FETCH_HEAD"])
        (seed / "theirs.txt").write_text("theirs\n", encoding="utf-8")
        git(["git", "-C", str(seed), "add", "theirs.txt"])
        owner = ("-C", str(seed), "-c", "user.name=T", "-c", "user.email=t@e")
        git(["git", *owner, "commit", "-q", "-m", "theirs"])
        git(["git", "-C", str(seed), "push", "-q", str(remote), BRANCH])
        theirs.append(git(["git", "-C", str(seed), "rev-parse", "HEAD"]).stdout.strip())
        env.github.head = theirs[0]
        return ok("Pushed, then another clone pushed.")

    status = run(env, FakeRunner(model))

    remote_head = git(["git", "-C", str(remote), "rev-parse", BRANCH]).stdout.strip()
    assert status == "pushed by deepseek-v4.1-flash"
    assert remote_head == theirs[0]
    assert env.github.comments == [f"GitKeeper autopilot fix · {FLASH} · pushed · {theirs[0]}"]
