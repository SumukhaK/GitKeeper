import sqlite3
import subprocess
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.home import HomeViewModel, mascot_pose

NOW = datetime(2026, 12, 7, 10, 0, 0)


def record(
    number=56,
    phase=Phase.review_needed,
    review_rounds=0,
    ci_attempts=0,
    repository="repo",
):
    return SimpleNamespace(
        repository=repository,
        number=number,
        phase=phase,
        review_rounds=review_rounds,
        ci_attempts=ci_attempts,
    )


@pytest.mark.parametrize(
    ("state", "stage", "queue", "pose"),
    [
        ("idle", "", 0, "sleep"),
        ("idle", "", 2, "sit"),
        ("authenticating", "", 0, "tilt"),
        ("working", "Autopilot resumed", 0, "stretch"),
        ("working", "#57: reviewing", 0, "scroll"),
        ("working", "#57: fix run", 0, "wrench"),
        ("working", "#57: CI failed", 0, "gear"),
        ("working", "review models resting", 0, "clock"),
        ("working", "#57: merged at abc", 0, "leap"),
        ("error", "database is locked", 0, "droop"),
        ("working", "#57: blocked: ci_infrastructure", 0, "droop"),
        ("paused", "", 0, "sleepy"),
        ("paused", "#57: merged", 0, "sleepy"),
        ("paused", "#57: done", 0, "sleepy"),
        ("paused", "review models resting", 0, "sleepy"),
        ("working", "#57: done", 0, "sleep"),
    ],
)
def test_mascot_pose_maps_every_state(state, stage, queue, pose):
    assert mascot_pose(state, stage, queue) == pose


class FakeStore:
    def __init__(self, active=(), fail=False, focus=None):
        self.settings, self.active, self.fail = {}, list(active), fail
        self.focus = focus

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        if self.fail:
            raise sqlite3.OperationalError("read only")
        self.settings[key] = value

    def list_active(self):
        return self.active

    def focus_pr(self):
        return self.focus


def make(auth="", store=None, times=None, **kwargs):
    times = times or [NOW]
    return HomeViewModel(store, auth_check=lambda: auth, now=lambda: times[0], **kwargs)


def test_start_checks_auth_then_resumes_and_stop_pauses():
    store, runtime = FakeStore(), []
    home = make(
        store=store,
        start_runtime=lambda: runtime.append("start"),
        stop_runtime=lambda: runtime.append("stop"),
    )
    home.start()
    assert (home.state, store.settings["autopilot_paused"]) == ("working", "false")
    assert runtime == ["start"]
    home.stop()
    assert (home.state, store.settings["autopilot_paused"]) == ("paused", "true")
    assert runtime == ["start", "stop"]


def test_two_failures_show_commands_and_open_the_terminal():
    opened = []
    home = make("gh: not logged in", open_terminal=opened.append)
    home.checkAuth()
    assert home.authFallback is False
    home.checkAuth()
    assert home.authFallback is True
    for command in ("gh auth login", "gh auth setup-git", "opencode auth login"):
        assert command in home.authCommands
    home.openTerminal()
    assert opened == [home.authCommands]


def test_third_retry_runs_the_command_logs_output_and_rechecks_auth():
    results, calls = iter(["missing", "missing", ""]), []

    def run(command, timeout):
        calls.append((command, timeout))
        return SimpleNamespace(returncode=0, stdout="signed in now", stderr="")

    home = HomeViewModel(auth_check=lambda: next(results), run_command=run, now=lambda: NOW)
    home.checkAuth()
    home.checkAuth()
    home.retryAuth("gh auth login")
    assert calls == [("gh auth login", 120)]
    assert home.authStatus == "signed_in"
    assert home.authFallback is False
    assert "signed in now" in [entry["message"] for entry in home.activity]


def test_third_retry_reports_timeout_and_missing_cli():
    def timeout(command, timeout):
        raise subprocess.TimeoutExpired(command, timeout)

    home = make("missing", run_command=timeout)
    home.retryAuth("gh auth login")
    assert any("timed out" in entry["message"] for entry in home.activity)

    def missing(command, timeout):
        raise FileNotFoundError("gh")

    home = make("missing", run_command=missing)
    home.retryAuth("gh auth login")
    assert any("could not run" in entry["message"] for entry in home.activity)


def test_a_failed_restart_stops_the_previous_runtime():
    runtime, results = [], iter(["", "missing"])
    home = HomeViewModel(
        auth_check=lambda: next(results),
        start_runtime=lambda: runtime.append("start"),
        stop_runtime=lambda: runtime.append("stop"),
        now=lambda: NOW,
    )
    home.start()
    assert runtime == ["start"]
    home.start()
    assert home.state == "auth_needed"
    assert runtime == ["start", "stop"]


def test_elapsed_freezes_on_stop():
    times = [NOW]
    home = make(times=times)
    home.start()
    times[0] = NOW + timedelta(seconds=10)
    home.tick()
    home.stop()
    times[0] = NOW + timedelta(seconds=40)
    home.tick()
    assert home.elapsed == "00:10"


def test_elapsed_freezes_while_auth_is_needed():
    times, results = [NOW], iter(["", "missing"])
    home = HomeViewModel(auth_check=lambda: next(results), now=lambda: times[0])
    home.start()
    times[0] = NOW + timedelta(seconds=10)
    home.tick()
    home.start()
    times[0] = NOW + timedelta(seconds=40)
    home.tick()
    assert home.state == "auth_needed"
    assert home.elapsed == "00:10"


def test_auth_action_and_start_report_inline():
    home = make("gh: not logged in")
    home.checkAuth()
    assert (home.authStatus, home.activity[-1]["level"]) == ("signed_out", "ERROR")
    home.start()
    assert home.state == "auth_needed"

    failed = make(store=FakeStore(fail=True))
    failed.start()
    assert (failed.state, failed.activity[-1]["level"]) == ("error", "ERROR")


def test_autopilot_status_feeds_stage_current_pr_queue_and_level():
    home = make(store=FakeStore(active=[record(56), record(57)]))
    assert home.queue == 2
    home.autopilotStatus("#57: approved by kimi-k3.1-pro")
    assert home.stage == "#57: approved by kimi-k3.1-pro"
    assert (home.currentPr, home.queue, home.activity[-1]["level"]) == ("#57", 2, "OK")
    assert home.currentPrNumber == 57
    home.autopilotStatus("autopilot error: boom")
    assert home.activity[-1]["level"] == "ERROR"


def test_current_review_metrics_follow_the_active_store_record():
    store = FakeStore(active=[record(56, Phase.changes_requested, 1, 2)])
    home = make(store=store)

    assert home.hasCurrentReview is True
    assert (home.currentPrNumber, home.currentPhase) == (56, "changes_requested")
    assert (home.currentReviewRounds, home.currentCiAttempts) == (1, 2)

    store.active = [record(56, Phase.review_needed, 2, 3)]
    home.tick()
    assert (home.currentReviewRounds, home.currentCiAttempts) == (2, 3)


def test_current_review_metrics_are_empty_without_an_active_pr():
    home = make(store=FakeStore())

    assert home.hasCurrentReview is False
    assert (home.currentPrNumber, home.currentReviewRounds, home.currentCiAttempts) == (0, 0, 0)
    assert home.currentPhase == ""


def test_the_focused_pr_is_the_current_review_before_the_first_active_pr():
    store = FakeStore(active=[record(56), record(57, review_rounds=1)], focus=("repo", 57))
    home = make(store=store)

    assert (home.currentPrNumber, home.currentReviewRounds) == (57, 1)


def test_the_current_autopilot_pr_wins_when_it_is_active():
    store = FakeStore(active=[record(56), record(57, review_rounds=1)], focus=("repo", 57))
    home = make(store=store)
    home.autopilotStatus("#56: reviewing")

    assert (home.currentPrNumber, home.currentReviewRounds) == (56, 0)


def test_default_auth_check_runs_the_token_provider(monkeypatch):
    calls = []
    monkeypatch.setattr(home_module, "gh_token_provider", lambda: lambda: calls.append(1))
    monkeypatch.setattr(
        home_module.model_catalog,
        "list_models",
        lambda: SimpleNamespace(error="", models=("opencode-go/x",)),
    )
    assert home_module.default_auth_check() == ""
    assert calls == [1]

    monkeypatch.setattr(
        home_module.model_catalog, "list_models", lambda: SimpleNamespace(error="", models=())
    )
    assert home_module.default_auth_check() == "No OpenCode Go models are available."

    def failing():
        raise OSError("gh missing")

    monkeypatch.setattr(home_module, "gh_token_provider", lambda: failing)
    view_model = HomeViewModel()
    view_model.start()
    assert (view_model.state, view_model.activity[-1]["level"]) == ("auth_needed", "ERROR")


def test_elapsed_log_cap_and_auto_follow():
    times = [NOW]
    home = make(times=times)
    home.start()
    times[0] = NOW + timedelta(seconds=65)
    home.tick()
    home.append("INFO", "after a minute")
    assert (home.elapsed, home.activity[-1]["time"]) == ("01:05", "10:01:05")

    home.setAutoFollow(False)
    for number in range(205):
        home.append("INFO", f"line {number}")
    assert home.autoFollow is False
    assert len(home.activity) == 200
    assert home.activity[-1]["message"] == "line 204"
