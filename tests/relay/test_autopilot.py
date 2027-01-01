import shutil
import sqlite3
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gitkeeper.__main__ import _autopilot_factory
from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.autopilot import Autopilot, work_order
from gitkeeper.relay.autopilot_review import review_once
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.ladder import save_catalog, set_on, set_paused
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.workspace import WorkspaceError
from tests.relay.argv_engine import ArgvEngine
from tests.relay.test_autopilot_review import APPROVE, OPUS, FakeRunner, ok
from tests.relay.test_autopilot_review import FakeGitHub as ReviewGitHub
from tests.relay.test_workspace import forgotten_pr_folder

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
    def __init__(self):
        self.comments = []

    def post_pr_comment(self, repository, number, body):
        self.comments.append((number, body))
        return "url"


class FakeActions:
    def __init__(self):
        self.merged = []

    def merge(self, repository, number):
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


def waiting(number, phase=Phase.review_needed):
    return PrRecord(REPO, number, SHA, phase, 0, 0, None, None)


def pilot(
    store, cfg=None, *, github=None, actions=None, runtime=None, progress=None, fix=None, wake=None
):
    calls = []
    return Autopilot(
        actions or FakeActions(),
        store,
        workspace=SimpleNamespace(pull_requests=lambda: []),
        github=github or FakeGitHub(),
        config=cfg or config(),
        runtime=runtime,
        review=recorder("review", calls),
        fix=fix or recorder("fix", calls),
        progress=progress,
        wake=wake,
    ), calls


def test_workspace_error_is_reported_not_raised(store):
    put(store, 1, Phase.changes_requested)

    def broken(*args, **kwargs):
        raise WorkspaceError("fatal: branch is already used by worktree")

    autopilot, _ = pilot(store, fix=broken)
    assert autopilot.step(NOW) == "#1: fix failed: fatal: branch is already used by worktree"


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("opencode is not installed"),
        ValueError("template is required"),
        CredentialStoreUnavailable("cannot read the worker token"),
    ],
)
def test_an_error_in_a_run_is_reported_and_autopilot_keeps_going(store, error):
    put(store, 1, Phase.changes_requested)

    def broken(*args, **kwargs):
        raise error

    assert pilot(store, fix=broken)[0].step(NOW) == f"#1: fix failed: {error}"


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
        (config(enabled=False), None, Phase.review_needed, "#1 waits for review; autopilot is off"),
        (config(), True, Phase.review_needed, "#1 waits for review; autopilot is off"),
        (config(), True, Phase.done, "autopilot off"),
        (config(), False, Phase.done, "idle: nothing to do"),
    ],
)
def test_off_or_idle_does_nothing(store, cfg, paused, phase, status):
    put(store, 1, phase)
    if paused is not None:
        set_paused(store, paused)
    autopilot, calls = pilot(store, cfg)
    assert autopilot.step(NOW) == status
    assert calls == []


@pytest.mark.parametrize(
    ("phase", "status"),
    [
        (Phase.review_needed, "#1 waits for review; autopilot is off"),
        (Phase.awaiting_verdict, "#1 waits for review; autopilot is off"),
        (Phase.changes_requested, "#1 waits for a fix; autopilot is off"),
        (Phase.ci_failed, "#1 waits for a fix; autopilot is off"),
    ],
)
def test_off_names_the_pr_waiting_for_review_or_a_fix(store, phase, status):
    put(store, 1, phase)
    set_on(store, False)
    assert pilot(store)[0].step(NOW) == status


def test_ci_pending_reports_waiting_for_ci_instead_of_idle(store):
    put(store, 71, Phase.ci_pending)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "waiting for CI on #71"
    assert calls == []


def test_awaiting_verdict_with_no_review_in_progress_runs_a_review(store):
    put(store, 37, Phase.awaiting_verdict)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "#37: done"
    assert calls == [("review", 37)]


def test_awaiting_verdict_runs_the_production_review_callable(store, tmp_path):
    put(store, 37, Phase.awaiting_verdict)
    github = ReviewGitHub()
    actions = RelayActions(
        github,
        store,
        {
            REPO: {
                "review": "Review this.",
                "changes": "Fix: <WORKER PROMPT from the reviewer's verdict block>",
            }
        },
        {REPO: ("Android CI",)},
    )
    runner = FakeRunner(ok(APPROVE))
    autopilot = Autopilot(
        actions,
        store,
        workspace=SimpleNamespace(pull_requests=lambda: []),
        github=github,
        config=config(review_models=(OPUS,)),
        engine=ArgvEngine(runner),
        review=review_once,
        fix=recorder("fix", []),
        review_root=tmp_path / "review",
    )

    assert autopilot.step(NOW) == "#37: approved by claude-opus-5-5"
    assert len(runner.calls) == 1
    assert store.get(REPO, 37).phase is Phase.ready_to_merge


class ThreadLocalStore:
    """One SQLite connection per thread, like the application's worker threads."""

    def __init__(self, path):
        self.path = path
        self._main = RelayStore(path)
        self._local = threading.local()
        self._stores = [self._main]
        self._lock = threading.Lock()

    def __getattr__(self, name):
        store = getattr(self._local, "store", None)
        if store is None:
            if threading.current_thread() is threading.main_thread():
                store = self._main
            else:
                store = RelayStore(self.path)
                with self._lock:
                    self._stores.append(store)
            self._local.store = store
        return getattr(store, name)

    def close_current_thread(self):
        store = getattr(self._local, "store", None)
        if store is not None and store is not self._main:
            store.close()
            self._local.store = None
            with self._lock:
                self._stores.remove(store)

    def close(self):
        for store in self._stores:
            store.close()


def test_a_review_in_progress_in_another_thread_is_not_started_again(tmp_path):
    store = ThreadLocalStore(tmp_path / "data" / "relay.sqlite3")
    try:
        store.put(PrRecord(REPO, 37, SHA, Phase.awaiting_verdict, 0, 0, None, None))
        started, release = threading.Event(), threading.Event()
        calls = []

        def blocking_review(actions, _store, repository, number, **kwargs):
            calls.append((repository, number))
            if len(calls) == 1:
                started.set()
                assert release.wait(5)
            return "done"

        autopilot = Autopilot(
            FakeActions(),
            store,
            workspace=SimpleNamespace(pull_requests=lambda: []),
            github=FakeGitHub(),
            config=config(),
            review=blocking_review,
            fix=recorder("fix", []),
        )
        results = []

        def run_worker():
            try:
                results.append(autopilot.step(NOW))
            finally:
                store.close_current_thread()

        worker = threading.Thread(target=run_worker)
        worker.start()
        try:
            assert started.wait(5)
            second = autopilot.step(NOW)
        finally:
            release.set()
            worker.join(5)

        assert not worker.is_alive()
        assert calls == [(REPO, 37)]
        assert results == ["#37: done"]
        assert second != "#37: done"
    finally:
        store.close()


@pytest.mark.parametrize("phase", [Phase.review_needed, Phase.awaiting_verdict])
def test_a_review_in_progress_is_not_started_again(store, phase):
    put(store, 37, phase)
    calls, nested = [], []

    def reentrant_review(*args, **kwargs):
        calls.append(args[3])
        if len(calls) == 1:
            nested.append(autopilot.step(NOW))
        return "done"

    autopilot = Autopilot(
        FakeActions(),
        store,
        workspace=SimpleNamespace(pull_requests=lambda: []),
        github=FakeGitHub(),
        config=config(),
        review=reentrant_review,
        fix=recorder("fix", []),
    )
    assert autopilot.step(NOW) == "#37: done"
    assert nested != ["#37: done"]
    assert calls == [37]


def test_priority_review_then_changes_then_ci_one_action_per_step(store):
    put(store, 1, Phase.ci_failed)
    put(store, 2, Phase.changes_requested)
    put(store, 3, Phase.review_needed)
    autopilot, calls = pilot(store)

    assert autopilot.step(NOW) == "#3: done"
    store.put(replace(store.get(REPO, 3), phase=Phase.ci_pending))
    assert autopilot.step(NOW) == "#2: done"
    store.put(replace(store.get(REPO, 2), phase=Phase.ci_pending))
    assert autopilot.step(NOW) == "#1: done"
    assert calls == [("review", 3), ("fix", 2), ("fix", 1)]


def test_runtime_switch_stops_actions_and_the_store_turns_them_on(store):
    runtime = threading.Event()
    put(store, 1, Phase.review_needed)
    autopilot, calls = pilot(store, config(enabled=False), runtime=runtime)
    assert autopilot.step(NOW) == "#1 waits for review; autopilot is off"
    runtime.set()
    assert autopilot.step(NOW) == "#1 waits for review; autopilot is off"
    set_on(store, True)
    assert autopilot.step(NOW) == "#1: done"
    assert calls == [("review", 1)]


def test_off_is_one_state_not_a_pause_plus_a_config_flag(store):
    put(store, 1, Phase.review_needed)
    set_on(store, False)
    assert pilot(store, config(enabled=True))[0].step(NOW) == (
        "#1 waits for review; autopilot is off"
    )
    set_on(store, True)
    assert pilot(store, config(enabled=False))[0].step(NOW) == "#1: done"


def test_oldest_pr_first_within_a_phase(store):
    put(store, 9, Phase.review_needed)
    put(store, 5, Phase.review_needed)
    autopilot, calls = pilot(store)
    autopilot.step(NOW)
    assert calls == [("review", 5)]


def test_work_order_sorts_by_number_itself():
    records = [waiting(628), waiting(606)]
    assert [record.number for _, record in work_order(records, None)] == [606, 628]


def test_work_order_puts_a_waiting_review_before_a_waiting_fix():
    records = [waiting(500, Phase.changes_requested), waiting(606)]
    assert [(kind, record.number) for kind, record in work_order(records, None)] == [
        ("review", 606),
        ("fix", 500),
    ]


def test_work_order_puts_changes_requested_before_ci_failed():
    records = [waiting(500, Phase.ci_failed), waiting(606, Phase.changes_requested)]
    assert [(kind, record.number) for kind, record in work_order(records, None)] == [
        ("fix", 606),
        ("fix", 500),
    ]


def test_work_order_puts_the_pr_in_focus_first():
    records = [waiting(606), waiting(628, Phase.changes_requested)]
    ordered = work_order(records, (REPO, 628))
    assert [(kind, record.number) for kind, record in ordered] == [
        ("fix", 628),
        ("review", 606),
    ]


def test_work_order_lists_only_prs_waiting_for_a_review_or_a_fix():
    waiting_phases = (Phase.review_needed, Phase.awaiting_verdict)
    fix_phases = (Phase.changes_requested, Phase.ci_failed)
    records = [
        waiting(1, Phase.ci_pending),
        waiting(2, Phase.ready_to_merge),
        waiting(3, Phase.blocked),
        waiting(4, Phase.done),
        *[waiting(10 + n, phase) for n, phase in enumerate(waiting_phases)],
        *[waiting(20 + n, phase) for n, phase in enumerate(fix_phases)],
    ]
    assert [(kind, record.number) for kind, record in work_order(records, None)] == [
        ("review", 10),
        ("review", 11),
        ("fix", 20),
        ("fix", 21),
    ]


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


def test_never_merges_a_reviewed_pr_with_green_checks(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    github, actions = FakeGitHub(), FakeActions()
    autopilot, calls = pilot(store, github=github, actions=actions)

    assert autopilot.step(NOW) == "idle: nothing to do"
    assert actions.merged == [] and calls == [] and github.comments == []


def test_ready_to_merge_pr_does_not_hold_up_other_work(store):
    put(store, 4, Phase.ready_to_merge, reviewed=SHA)
    put(store, 3, Phase.review_needed)
    actions = FakeActions()
    autopilot, calls = pilot(store, actions=actions)

    assert autopilot.step(NOW) == "#3: done"
    assert actions.merged == [] and calls == [("review", 3)]


@pytest.mark.parametrize("method", ["is_paused_setting", "list_active"])
def test_storage_error_is_reported_not_raised(store, monkeypatch, method):
    def broken(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store, "get_setting" if method == "is_paused_setting" else method, broken)
    autopilot, calls = pilot(store)
    assert autopilot.step(NOW) == "autopilot error: database is locked"


def test_a_ladder_with_no_available_model_waits_for_settings(store):
    put(store, 1, Phase.review_needed)
    put(store, 2, Phase.changes_requested)
    cfg = config(review_models=("gone/reviewer",), worker_models=("signed/worker",))
    save_catalog(store, Catalog(("signed/worker",)))
    autopilot, calls = pilot(store, cfg)

    assert autopilot.step(NOW) == "#2: done"
    assert calls == [("fix", 2)]
    store.put(replace(store.get(REPO, 2), phase=Phase.ci_pending))
    assert autopilot.step(NOW) == "waiting: pick models in Settings"
    assert calls == [("fix", 2)]

    save_catalog(store, Catalog(("signed/worker", "gone/reviewer")))
    assert autopilot.step(NOW) == "#1: done"


BACK = NOW + timedelta(hours=1)


def rest(store, models):
    for model in models:
        store.rest_model(model, BACK)


def real_review_pilot(store):
    """An autopilot whose review is the real one, so a resting list gives its real status."""
    autopilot, calls = pilot(store)
    autopilot.review = review_once
    return autopilot, calls


@pytest.mark.parametrize("phase", [Phase.changes_requested, Phase.ci_failed])
@pytest.mark.parametrize("focused", [False, True])
def test_a_waiting_fix_starts_while_all_review_models_rest(store, phase, focused):
    put(store, 606, Phase.review_needed)
    put(store, 500, phase)
    if focused:
        store.set_focus_pr(REPO, 606)
    rest(store, config().autopilot.review_models)
    autopilot, calls = real_review_pilot(store)

    assert autopilot.step(NOW) == "#500: done"
    assert calls == [("fix", 500)]


@pytest.mark.parametrize("fix_waits", [False, True])
def test_the_resting_status_stays_when_nothing_else_can_run(store, fix_waits):
    put(store, 606, Phase.review_needed)
    rest(store, config().autopilot.review_models)
    if fix_waits:
        put(store, 500, Phase.changes_requested)
        rest(store, config().autopilot.worker_models)
    autopilot, calls = real_review_pilot(store)

    until = f"{BACK.astimezone():%H:%M}"
    assert autopilot.step(NOW) == f"#606: waiting: all review models resting until {until}"
    assert calls == []


def test_reviews_come_first_again_when_a_review_model_is_back(store):
    put(store, 606, Phase.review_needed)
    put(store, 500, Phase.changes_requested)
    rest(store, config().autopilot.review_models)
    autopilot, calls = pilot(store)

    autopilot.step(NOW)
    autopilot.step(BACK)

    assert calls == [("fix", 500), ("review", 606)]


@pytest.mark.parametrize("pushed", [True, False])
def test_a_pushed_fix_asks_for_a_poll_at_once(store, pushed):
    put(store, 18, Phase.changes_requested)
    wake = threading.Event()

    def fix(*args, on_push=None, **kwargs):
        if pushed and on_push is not None:
            on_push()
        return "done"

    driver, _ = pilot(store, fix=fix, wake=wake)
    driver.step(NOW)

    assert wake.is_set() is pushed


def test_the_production_factory_passes_the_wake_event_to_the_autopilot(store):
    wake = threading.Event()
    build = _autopilot_factory(config(), {}, {}, threading.Event(), lambda _: None, wake, str)

    autopilot = build(store)

    assert isinstance(autopilot, Autopilot)
    assert autopilot.wake is wake


class RerunActions(FakeActions):
    def __init__(self):
        super().__init__()
        self.reruns = []

        self.runs = (900,)

    def infra_rerun_runs(self, repository, number):
        return self.runs

    def rerun_runs(self, repository, runs):
        self.reruns.append(runs)


def put_infra(store, number, head=SHA):
    store.put(PrRecord(REPO, number, head, Phase.blocked, 0, 0, None, "ci_infrastructure"))


def test_an_infrastructure_failure_is_rerun_once_per_head(store):
    actions = RerunActions()
    put_infra(store, 7)
    autopilot, calls = pilot(store, actions=actions)

    assert autopilot.step(NOW) == "#7: re-ran the failed jobs of 1 CI run (infrastructure)"
    assert autopilot.step(NOW) == "idle: nothing to do"
    put_infra(store, 7, head="b" * 40)
    autopilot.step(NOW)

    assert actions.reruns == [(900,), (900,)]
    assert calls == []


def test_a_rerun_waits_for_the_ci_run_to_finish_without_using_its_try(store):
    actions = RerunActions()
    actions.runs = None
    put_infra(store, 7)
    autopilot, _ = pilot(store, actions=actions)

    autopilot.step(NOW)
    assert actions.reruns == []

    actions.runs = (900,)
    autopilot.step(NOW)
    assert actions.reruns == [(900,)]


def test_a_real_ci_failure_is_never_rerun(store):
    actions = RerunActions()
    put(store, 7, Phase.ci_failed)
    autopilot, _ = pilot(store, actions=actions)

    autopilot.step(NOW)

    assert actions.reruns == []


def test_paused_or_runtime_stopped_autopilot_does_not_rerun(store):
    actions = RerunActions()
    put_infra(store, 7)
    set_paused(store, True)
    assert pilot(store, actions=actions)[0].step(NOW) == "autopilot off"
    set_paused(store, False)
    stopped = threading.Event()
    autopilot = pilot(store, actions=actions, runtime=stopped)[0]
    assert autopilot.step(NOW) == "autopilot off"
    assert actions.reruns == []
    stopped.set()
    assert autopilot.step(NOW).startswith("#7: re-ran")
    assert actions.reruns == [(900,)]


class FakeWorkspace:
    def __init__(self, *pull_requests, error=None, errors=None):
        self.pulls, self.error, self.removed = list(pull_requests), error, []
        self.errors = None if errors is None else list(errors)

    def pull_requests(self):
        return self.pulls

    def remove(self, repository, number):
        self.removed.append((repository, number))
        if self.errors is not None:
            error = self.errors.pop(0) if self.errors else None
            if error is not None:
                raise error
        elif self.error:
            raise self.error
        if (repository, number) in self.pulls:
            self.pulls.remove((repository, number))


def test_the_worktree_of_a_finished_pr_is_removed(store):
    put(store, 1, Phase.ready_to_merge)
    put(store, 2, Phase.done)
    lines = []
    autopilot, _ = pilot(store, progress=lines.append)
    autopilot.workspace = FakeWorkspace((REPO, 1), (REPO, 2))

    assert autopilot.step(NOW) == "idle: nothing to do"
    assert autopilot.workspace.removed == [(REPO, 2)]
    assert lines == []


def test_a_forgotten_worktree_is_removed_without_logging_an_error(store, tmp_path):
    workspace, worktree = forgotten_pr_folder(tmp_path)
    lines = []
    autopilot, _ = pilot(store, progress=lines.append)
    autopilot.workspace = workspace

    lines.append(autopilot.step(NOW))

    assert not worktree.exists()
    assert lines == ["idle: nothing to do"]


def test_a_failed_worktree_removal_is_retried_later_in_the_session(store):
    put(store, 1, Phase.review_needed)
    autopilot, calls = pilot(store)
    autopilot.workspace = FakeWorkspace((REPO, 2), errors=[WorkspaceError("file in use"), None])

    assert autopilot.step(NOW) == "#1: done"
    assert autopilot.workspace.removed == [(REPO, 2)]
    assert autopilot.step(NOW + timedelta(seconds=10)) == "#1: done"
    assert autopilot.workspace.removed == [(REPO, 2)]
    assert autopilot.step(NOW + timedelta(seconds=30)) == "#1: done"
    assert autopilot.workspace.removed == [(REPO, 2), (REPO, 2)]
    assert autopilot.step(NOW + timedelta(minutes=5)) == "#1: done"
    assert autopilot.workspace.removed == [(REPO, 2), (REPO, 2)]
    assert len(calls) == 4


def test_a_worktree_that_stays_locked_is_logged_once_after_retries(store):
    put(store, 1, Phase.ci_pending)
    log = []
    autopilot, _ = pilot(store, progress=log.append)
    error = WorkspaceError("git failed with exit 255: remove\nInvalid argument")
    autopilot.workspace = FakeWorkspace((REPO, 2), error=error)

    def step(now):
        log.append(autopilot.step(now))

    step(NOW)
    step(NOW + timedelta(seconds=30))
    step(NOW + timedelta(seconds=30, minutes=2))
    step(NOW + timedelta(minutes=10))

    assert len(autopilot.workspace.removed) == 3
    assert [line for line in log if "could not remove the old worktree" in line] == [
        "#2: could not remove the old worktree: Invalid argument. waiting for CI on #1"
    ]
    assert [line for line in log if "waiting for CI on #1" in line] == [
        "waiting for CI on #1",
        "waiting for CI on #1",
        "#2: could not remove the old worktree: Invalid argument. waiting for CI on #1",
        "waiting for CI on #1",
    ]


def test_a_forgotten_folder_that_stays_locked_is_logged_once(store, tmp_path, monkeypatch):
    workspace, _ = forgotten_pr_folder(tmp_path)
    attempts = []

    def denied(path):
        attempts.append(path)
        raise PermissionError("file in use")

    monkeypatch.setattr(shutil, "rmtree", denied)
    log = []
    autopilot, _ = pilot(store, progress=log.append)
    autopilot.workspace = workspace

    def step(delay):
        log.append(autopilot.step(NOW + delay))

    step(timedelta())
    step(timedelta(seconds=30))
    step(timedelta(seconds=30, minutes=2))
    step(timedelta(minutes=10))

    assert len(attempts) == 3
    assert [line for line in log if "could not remove the old worktree" in line] == [
        "#7: could not remove the old worktree: file in use. idle: nothing to do"
    ]


def test_an_error_in_a_run_and_in_a_step_is_a_problem(store, monkeypatch):
    put(store, 1, Phase.changes_requested)

    def broken(*args, **kwargs):
        store.record_run_usage(NOW, REPO, 1, "fix", OPUS, None, "none", "run-1")
        raise WorkspaceError("fatal: branch is already used by worktree")

    pilot(store, fix=broken)[0].step(NOW)
    monkeypatch.setattr(store, "list_active", Mock(side_effect=GitHubUnavailable()))
    pilot(store)[0].step(NOW)

    found = {
        (p.code, p.source, p.severity, p.repository, p.number, p.run_id) for p in store.problems()
    }
    assert found == {
        ("workspace.error", "fix", "warning", REPO, 1, "run-1"),
        ("github.unavailable", "autopilot", "warning", "", 0, ""),
    }
