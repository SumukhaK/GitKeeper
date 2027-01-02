import json
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay import live_steps
from gitkeeper.relay.queue_order import QueueState
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import ModelTotals, RelayStore
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.usage import Meter, UsageSnapshot
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels import home_snapshot
from gitkeeper.ui.viewmodels.home import HomeViewModel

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
        title="Clearer headline on Home",
        blocked_reason=None,
    )


LADDERS = (("opencode-go/step-5",), ("opencode-go/hy4",))
BACK_AT = datetime(2026, 12, 7, 22, 40).astimezone()
M = Phase.ready_to_merge
F = Phase.changes_requested
B = Phase.blocked
R = Phase.review_needed
C = Phase.ci_pending
RESTING = {"opencode-go/step-5": BACK_AT}
OFF = {"autopilot_on": False}


class FakeStore:
    def __init__(self, active=(), fail=False, focus=None, resting=None, failure=None):
        self.settings, self.active, self.fail = {}, list(active), fail
        self.focus = focus
        self.resting = resting or {}
        self.failure, self.open_problems = failure, []
        self.merges, self.steps, self.queued = 0, {}, ()

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        if self.fail:
            raise sqlite3.OperationalError("read only")
        self.settings[key] = value

    def list_active(self):
        return self.active

    def get_prompt(self, repository, number):
        return self.settings.get(f"prompt {repository}#{number}")

    def last_model(self, repository, number):
        return "opencode-go/step-5"

    def asked_by(self, repository, number):
        return self.settings.get(f"asked by {repository}#{number}", "")

    def usage_since(self, since):
        return []

    def resting_models(self, now):
        return self.resting

    def focus_pr(self):
        return self.focus

    def last_build_failure(self):
        return self.failure

    def merge_count(self):
        return self.merges

    def load_queue(self):
        return QueueState(tuple((repository, 58) for repository in self.queued))

    def finished_steps(self):
        return self.steps

    def problems(self, *, repository, number):
        return self.open_problems


def make(auth="", store=None, times=None, **kwargs):
    times = times or [NOW]
    kwargs.setdefault("quota_async", False)
    return HomeViewModel(store, auth_check=lambda: auth, now=lambda: times[0], **kwargs)


def headline_home(
    active=(),
    *,
    autopilot_on=True,
    ladders=LADDERS,
    resting=None,
    catalog=None,
    times=None,
    **kwargs,
):
    store = FakeStore(active=active, resting=resting)
    if catalog is not None:
        store.settings["model_catalog"] = json.dumps(catalog)
    return make(
        store=store,
        autopilot_on=autopilot_on,
        ladders=lambda _store: ladders,
        times=times,
        utcnow=lambda: datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc),
        **kwargs,
    )


hh = headline_home


def building_home(times=None):
    home = headline_home(times=times)
    home._next_task_value = next_task(591)
    home._builder_line("#591: building with hy4")
    return home


def reviewing_home(times=None):
    home = headline_home([record(604, Phase.review_needed)], times=times)
    home.autopilotStatus("#604: reviewing with step-5")
    return home


def fixing_home(times=None):
    home = headline_home([record(604, Phase.changes_requested)], times=times)
    home.autopilotStatus("#604: fixing with hy4")
    return home


def signing_in_home():
    home = make()
    home._state = "authenticating"
    return home


def signed_out_home():
    home = make("gh: not logged in")
    home.start()
    return home


def failed_home():
    home = make(store=FakeStore(fail=True))
    home.start()
    return home


def unnamed_model_home(phase, status):
    home = headline_home([record(604, phase)])
    home.autopilotStatus(status)
    return home


def starting_build_home():
    home = headline_home()
    home._next_task_value, home._builder_state = next_task(591), "starting"
    return home


def stopped_home():
    home = make()
    home.start()
    home.autopilotStatus("Autopilot stopped: Something went wrong.")
    return home


every_situation = pytest.mark.parametrize(
    ("setup", "expected"),
    [
        (headline_home, "Idle · nothing to do"),
        (building_home, "Working · building #591 with hy4 · 0:00"),
        (reviewing_home, "Working · reviewing #604 with step-5 · 0:00"),
        (fixing_home, "Working · fixing #604 with hy4 · 0:00"),
        (lambda: hh([record(604, C)]), "Waiting · CI on #604"),
        (lambda: hh([record(604, R)], resting=RESTING), "Waiting · models back at 22:40"),
        (lambda: hh([record(604, M)]), "Your turn · #604 is ready to merge"),
        (lambda: headline_home([record(604, Phase.blocked)]), "Your turn · #604 is blocked"),
        (
            lambda: headline_home(
                [record(604, Phase.review_needed)], catalog=["opencode-go/other"]
            ),
            "Your turn · pick models in Settings",
        ),
        (lambda: hh([record(604, R)], **OFF), "Autopilot off · #604 waits for review"),
        (lambda: hh([record(604, F)], **OFF), "Autopilot off · #604 waits for a fix"),
        (lambda: hh([record(604, M)], **OFF), "Autopilot off · #604 is ready to merge"),
        (lambda: hh([record(604, B)], **OFF), "Autopilot off · #604 is blocked"),
        (lambda: headline_home(autopilot_on=False), "Autopilot off"),
        (signing_in_home, "Authenticating · Checking"),
        (signed_out_home, "Auth needed · Sign in"),
        (failed_home, "Error · read only"),
        (
            lambda: unnamed_model_home(R, "#604: review in progress"),
            "Working · reviewing #604 · 0:00",
        ),
        (lambda: unnamed_model_home(F, "#604: fix in progress"), "Working · fixing #604 · 0:00"),
        (starting_build_home, "Working · building #591"),
        (stopped_home, "Autopilot stopped · Something went wrong."),
    ],
)


@every_situation
def test_headline_matches_every_situation(setup, expected):
    assert setup().headline == expected


@pytest.mark.parametrize("code", ["es", "fr", "de", "zh"])
@every_situation
def test_the_headline_and_the_bottom_line_follow_the_language_at_once(setup, expected, code):
    home = setup()
    changes = []
    home.changed.connect(lambda: changes.append(home.headline))

    home._translator.set_language(code)

    kept = {"0:00", "read only", "Something went wrong."}  # A timer, or an error's own words.
    assert not set(home.headline.split(" · ")) & set(expected.split(" · ")) - kept
    assert changes == [home.headline] == [home.footer]


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        (Phase.ci_pending, "Waiting · CI on #604"),
        (Phase.blocked, "Your turn · #604 is blocked"),
        (Phase.ready_to_merge, "Your turn · #604 is ready to merge"),
    ],
)
def test_headline_names_the_lowest_pr_in_a_situation(phase, expected):
    assert headline_home([record(610, phase), record(604, phase)]).headline == expected


def test_off_headline_names_the_lowest_waiting_pr():
    home = headline_home([record(610), record(604)], autopilot_on=False)
    assert home.headline == "Autopilot off · #604 waits for review"


def test_off_headline_prefers_the_owner_turn_over_a_waiting_pr():
    home = headline_home([record(604), record(610, Phase.blocked)], autopilot_on=False)
    assert home.headline == "Autopilot off · #610 is blocked"


def test_waiting_for_ci_wins_over_resting_models():
    resting = {"opencode-go/step-5": BACK_AT}
    home = headline_home([record(604, Phase.ci_pending), record(591)], resting=resting)
    assert home.headline == "Waiting · CI on #604"


def test_headline_follows_the_winning_situation_in_order():
    home = headline_home([record(604, Phase.ready_to_merge), record(591, Phase.ci_pending)])
    store = home._store
    home._next_task_value = next_task(591)
    home._builder_line("#591: building with hy4")
    home.autopilotStatus("#604: reviewing with step-5")
    assert home.headline == "Working · reviewing #604 with step-5 · 0:00"
    home.autopilotStatus("idle: nothing to do")
    assert home.headline == "Working · building #591 with hy4 · 0:00"
    home._apply_builder("opened https://github.com/x/pull/1", "")
    home.tick()
    assert home.headline == "Your turn · #604 is ready to merge"
    store.active = [record(591, Phase.ci_pending)]
    home.refreshStore()
    assert home.headline == "Waiting · CI on #591"
    store.active = [record(591, Phase.review_needed)]
    store.resting = {"opencode-go/step-5": BACK_AT}
    home.refreshStore()
    assert home.headline == "Waiting · models back at 22:40"
    store.active, store.resting = [], {}
    home.refreshStore()
    assert home.headline == "Idle · nothing to do"


def test_merged_pr_changes_the_headline_at_the_next_read():
    home = headline_home([record(604, Phase.ready_to_merge)])
    assert home.headline == "Your turn · #604 is ready to merge"
    home._store.active = []
    home.refreshStore()
    assert home.headline == "Idle · nothing to do"


@pytest.mark.parametrize("setup", [reviewing_home, fixing_home])
def test_a_vanished_running_pr_falls_through_at_the_next_read(setup):
    home = setup()
    home._store.active = []
    home.refreshStore()
    assert home.headline == "Idle · nothing to do"


def test_a_second_ready_pr_wins_once_the_running_pr_disappears():
    home = headline_home([record(604, Phase.review_needed), record(610, Phase.ready_to_merge)])
    home.autopilotStatus("#604: reviewing with step-5")
    assert home.headline == "Working · reviewing #604 with step-5 · 0:00"
    home._store.active = [record(610, Phase.ready_to_merge)]
    home.refreshStore()
    assert home.headline == "Your turn · #610 is ready to merge"


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        (reviewing_home, "Working · reviewing #604 with step-5 · 1:05"),
        (fixing_home, "Working · fixing #604 with hy4 · 1:05"),
        (building_home, "Working · building #591 with hy4 · 1:05"),
    ],
)
def test_running_timer_stays_for_reviews_fixes_and_builds(setup, expected):
    times = [NOW]
    home = setup(times)
    times[0] = NOW + timedelta(seconds=65)
    home.tick()
    assert home.headline == expected


@pytest.mark.parametrize(
    ("active", "building"),
    [
        ([], True),
        ([record(604, Phase.ready_to_merge)], False),
        ([record(604, Phase.blocked)], False),
    ],
)
def test_idle_status_is_not_logged_while_a_build_runs_or_a_pr_needs_the_owner(active, building):
    home = headline_home(active)
    if building:
        home._builder_line("#591: building with hy4")
    before = len(home.activity)
    home.autopilotStatus("idle: nothing to do")
    assert len(home.activity) == before
    assert all(entry["message"] != "idle: nothing to do" for entry in home.activity)


def test_another_idle_diagnostic_is_logged_while_a_build_runs():
    home = building_home()
    before = len(home.activity)
    home.autopilotStatus("idle: waiting for CI")
    assert len(home.activity) == before + 1
    assert home.activity[-1]["message"] == "idle: waiting for CI"


@pytest.mark.parametrize("setup", [reviewing_home, fixing_home])
def test_idle_status_ends_a_run(setup):
    home = setup()
    home.autopilotStatus("idle: nothing to do")
    assert home.headline == "Idle · nothing to do"


@pytest.mark.parametrize(
    ("setup", "state"),
    [
        (building_home, "working"),
        (reviewing_home, "working"),
        (fixing_home, "working"),
        (lambda: headline_home([record(604, Phase.blocked)]), "working"),
        (lambda: headline_home([record(604, Phase.ready_to_merge)]), "working"),
        (lambda: headline_home(autopilot_on=False), "paused"),
        (headline_home, "working"),
    ],
)
def test_dot_state_follows_the_headline(setup, state):
    assert setup().state == state


@pytest.mark.parametrize(
    ("status", "headline"),
    [
        ("#604: reviewing with step-5", "Working · reviewing #604 with step-5 · 0:00"),
        ("#604: fixing with hy4", "Working · fixing #604 with hy4 · 0:00"),
    ],
)
def test_the_headline_stays_while_a_run_ends_after_stop(status, headline):
    home = headline_home([record(604, R)], autopilot_on=False)
    home.autopilotStatus(status)
    assert (home.headline, home.state) == (headline, "paused")


def test_the_headline_stays_while_a_build_ends_after_stop():
    home = headline_home(autopilot_on=False)
    home._builder_line("#591: building with hy4")
    assert home.headline == "Working · building #591 with hy4 · 0:00"
    assert home.state == "paused"


def test_models_are_back_when_the_first_of_them_is():
    ladders = (("opencode-go/step-5", "opencode-go/kimi"), ("opencode-go/hy4",))
    resting = {"opencode-go/step-5": BACK_AT + timedelta(minutes=15), "opencode-go/kimi": BACK_AT}
    home = headline_home([record(604, R)], ladders=ladders, resting=resting)
    assert home.headline == "Waiting · models back at 22:40"


def test_error_sign_in_and_stopped_headlines_stay():
    bad = make(store=FakeStore(fail=True))
    bad.start()
    assert (bad.state, bad.headline) == ("error", "Error · read only")
    auth = make("gh: not logged in")
    auth.start()
    assert (auth.state, auth.headline) == ("auth_needed", "Auth needed · Sign in")
    stopped = make()
    stopped.start()
    stopped.autopilotStatus("Autopilot stopped: Something went wrong.")
    assert (stopped.state, stopped.headline) == (
        "stopped",
        "Autopilot stopped · Something went wrong.",
    )


def test_refresh_connections_does_not_block_the_caller():
    started, release = threading.Event(), threading.Event()

    def check():
        started.set()
        release.wait(2)
        return {"github": "signed in", "account": "", "opencode": "signed in", "error": ""}

    home = make(connection_check=check, connections_async=True)

    home.refreshConnections()

    assert started.wait(2)
    thread = home._connections_thread
    release.set()
    if thread is not None:
        thread.join(2)
    QApplication.processEvents()


@pytest.mark.parametrize("slot", ["refreshConnections", "checkAuth", "start"])
def test_lists_saved_during_a_check_are_checked_once_more(slot):
    lists, checked = ["old"], []
    started, release = threading.Event(), threading.Event()

    def check():
        checked.append(lists[0])
        used = lists[0]
        started.set()
        release.wait(2)
        return {"github": "signed in", "account": used, "opencode": "signed in"}

    home = make(connection_check=check, connections_async=True)
    getattr(home, slot)()
    assert started.wait(2)
    for name in ("newer", "newest"):
        lists[0] = name
        home.refreshConnections()  # The app calls this when the lists are saved.
    release.set()

    deadline = time.monotonic() + 2
    while home.githubAccount != "newest" and time.monotonic() < deadline:
        QTest.qWait(10)
    QTest.qWait(50)
    assert (home.githubAccount, checked) == ("newest", ["old", "newest"])


@pytest.mark.parametrize("slot", ["checkAuth", "start"])
def test_auth_slots_return_before_the_check_finishes(slot):
    started, release = threading.Event(), threading.Event()

    def check():
        started.set()
        release.wait(2)
        return {"github": "signed in", "account": "", "opencode": "signed in", "error": ""}

    home = make(connection_check=check, connections_async=True)

    began = time.monotonic()
    getattr(home, slot)()
    elapsed = time.monotonic() - began

    assert started.wait(2)
    assert elapsed < 1.0
    thread = home._auth_thread
    release.set()
    if thread is not None:
        thread.join(2)
    QApplication.processEvents()


def test_start_checks_auth_then_resumes_and_stop_pauses():
    store, runtime = FakeStore(), []
    home = make(
        store=store,
        start_runtime=lambda: runtime.append("start"),
        stop_runtime=lambda: runtime.append("stop"),
    )
    seen = []
    home.autopilot_changed.connect(seen.append)
    home.start()
    assert (home.state, store.settings["autopilot_paused"]) == ("working", "false")
    assert runtime == ["start"]
    assert seen == [True]
    home.stop()
    assert (home.state, store.settings["autopilot_paused"]) == ("paused", "true")
    assert (home.status, home.stage) == ("Autopilot off", "")
    assert runtime == ["start", "stop"]
    assert seen == [True, False]


def test_stop_names_the_pr_waiting_because_autopilot_is_off():
    store = FakeStore(active=[record(56, Phase.review_needed)])
    home = make(store=store)

    home.start()
    home.stop()

    assert (home.state, home.status) == ("paused", "Autopilot off")
    assert home.stage == "#56 waits for review; autopilot is off"


def test_stopping_clears_progress_so_a_paused_tick_keeps_the_off_message():
    store = FakeStore(active=[record(56, Phase.review_needed)])
    home = make(store=store)
    home.start()
    home.autopilotStatus("#56: reviewing with deepseek-v4-pro")
    assert home.stage.startswith("#56: reviewing with deepseek-v4-pro")

    home.stop()
    home.tick()

    assert (home.state, home.status) == ("paused", "Autopilot off")
    assert home.stage == "#56 waits for review; autopilot is off"


def test_a_persisted_off_state_starts_home_off_with_the_waiting_pr():
    store = FakeStore(active=[record(56, Phase.changes_requested)])

    home = make(store=store, autopilot_on=False)

    assert (home.state, home.status) == ("paused", "Autopilot off")
    assert home.stage == "#56 waits for a fix; autopilot is off"


@pytest.mark.parametrize(
    "line",
    [
        "Autopilot stopped: Something went wrong.",
        "Watching GitHub stopped: Something went wrong.",
    ],
)
def test_a_crashed_loop_says_stopped_until_start_brings_it_back(line):
    home = make()
    home.start()
    assert home.state == "working"

    home.autopilotStatus(line)

    assert home.state == "stopped"
    assert home.status == "Autopilot stopped"
    assert home.stage == "Something went wrong."

    home.start()
    assert home.state == "working"


def test_a_crashed_loop_stays_stopped_on_an_unrelated_status_line():
    home = make()
    home.start()
    assert home.state == "working"

    home.autopilotStatus("Autopilot stopped: Something went wrong.")
    assert (home.state, home.status) == ("stopped", "Autopilot stopped")

    home.autopilotStatus("Watching GitHub: connected")
    assert (home.state, home.status) == ("stopped", "Autopilot stopped")

    home.start()
    assert home.state == "working"


def test_a_status_line_that_mentions_stopped_is_not_a_crash():
    home = make()
    home.start()

    home.autopilotStatus("#18: worker stopped: retrying")

    assert (home.state, home.status) == ("working", "Working")
    assert home.stage == "#18: worker stopped: retrying"


def test_resume_clears_the_pause_and_starts_the_runtime():
    store, runtime = FakeStore(), []
    home = make(
        store=store,
        start_runtime=lambda: runtime.append("start"),
        stop_runtime=lambda: runtime.append("stop"),
    )
    home.stop()

    home.resume()

    assert (home.state, store.settings["autopilot_paused"]) == ("working", "false")
    assert runtime == ["stop", "start"]


def test_a_good_check_names_no_provider():
    home = make("")
    home.checkAuth()
    assert home.activity[-1]["message"] == "GitHub and OpenCode are signed in."


@pytest.mark.parametrize("slot", ["checkAuth", "start"])
def test_a_good_check_says_which_ladder_models_cannot_run(slot):
    store = FakeStore()
    store.settings["model_catalog"] = json.dumps(["anthropic/claude-sonnet-4-5"])
    ladders = (("opencode-go/kimi",), ("anthropic/claude-sonnet-4-5", "ollama/qwen"))
    home = make("", store=store, ladders=lambda _store: ladders)

    getattr(home, slot)()

    messages = [(entry["level"], entry["message"]) for entry in home.activity]
    assert (
        "WARN",
        "None of your review models are available. Pick models in Settings.",
    ) in messages
    assert ("INFO", "Skipped, not signed in: ollama/qwen") in messages


def test_no_saved_catalog_means_no_model_notice():
    store = FakeStore()
    home = make("", store=store, ladders=lambda _store: (("a/x",), ("b/y",)))
    home.checkAuth()
    assert home.activity[-1]["message"] == "GitHub and OpenCode are signed in."


def test_two_failures_show_commands_and_open_the_terminal():
    opened = []
    home = make("gh: not logged in", open_terminal=lambda text: opened.append(text) or "Opened.")
    home.checkAuth()
    assert home.authFallback is False
    home.checkAuth()
    assert home.authFallback is True
    for command in ("gh auth login", "gh auth setup-git", "cmd /c opencode auth login"):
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


def test_auth_action_and_start_report_inline():
    home = make("gh: not logged in")
    home.checkAuth()
    assert (home.authStatus, home.activity[-1]["level"]) == ("signed_out", "ERROR")
    home.start()
    assert home.state == "auth_needed"

    failed = make(store=FakeStore(fail=True))
    failed.start()
    assert (failed.state, failed.activity[-1]["level"]) == ("error", "ERROR")


def test_autopilot_status_feeds_stage_queue_and_level():
    home = make(store=FakeStore(active=[record(56), record(57)]))
    assert home.queue == 2
    home.autopilotStatus("#57: approved by kimi-k3.1-pro")
    assert home.stage == "#57: approved by kimi-k3.1-pro"
    assert (home.queue, home.activity[-1]["level"]) == (2, "OK")
    home.autopilotStatus("autopilot error: boom")
    assert home.activity[-1]["level"] == "ERROR"


def test_in_progress_status_shows_elapsed_time():
    current = [NOW]
    home = HomeViewModel(None, auth_check=lambda: "", now=lambda: current[0])

    home.autopilotStatus("#18: reviewing with deepseek-v4-pro")
    assert home.stage == "#18: reviewing with deepseek-v4-pro · 0:00"

    current[0] = NOW + timedelta(seconds=65)
    home.tick()
    assert home.stage == "#18: reviewing with deepseek-v4-pro · 1:05"

    home.autopilotStatus("#18: approved by deepseek-v4-pro")
    assert home.stage == "#18: approved by deepseek-v4-pro"


def test_repeated_autopilot_status_is_logged_once():
    home = make()
    home.autopilotStatus("idle: nothing to do")
    logged = len(home.activity)

    home.autopilotStatus("idle: nothing to do")

    assert len(home.activity) == logged
    home.autopilotStatus("#18: CI green")
    assert home.activity[-1]["message"] == "#18: CI green"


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
    assert home_module.default_auth_check() == (
        "No models are available. Sign in to a provider with cmd /c opencode auth login."
    )

    def failing():
        raise OSError("gh missing")

    monkeypatch.setattr(home_module, "gh_token_provider", lambda: failing)
    view_model = HomeViewModel()
    view_model.start()
    assert (view_model.state, view_model.activity[-1]["level"]) == ("auth_needed", "ERROR")


class FakeQuota:
    def __init__(self, *snapshots):
        self.snapshots, self.calls, self.keys = list(snapshots), [], []

    def snapshot(self, refresh=False, key=None):
        self.calls.append(refresh)
        self.keys.append(key)
        return self.snapshots.pop(0) if self.snapshots else UsageSnapshot()


def quota_home(provider, ladders=(("opencode-go/kimi-k3.1-pro",), ()), quota_key=None, store=None):
    return HomeViewModel(
        store,
        auth_check=lambda: "",
        now=lambda: NOW,
        quota_provider=provider,
        quota_key=quota_key,
        ladders=lambda _store: ladders,
        quota_async=False,
        utcnow=lambda: datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc),
    )


def quota_snapshot(**overrides):
    values = dict(
        meters=(
            Meter("rolling", 32, False, "2026-12-08T12:14:00Z"),
            Meter("weekly", 48, False, "2026-12-14T00:00:00Z"),
            Meter("monthly", 61, True, "2027-01-01T00:00:00Z"),
        ),
        source="official",
    )
    values.update(overrides)
    return UsageSnapshot(**values)


def test_quota_refresh_maps_the_meters():
    home = quota_home(FakeQuota(quota_snapshot()))
    home.refreshQuota()
    assert (home.quotaSource, home.quotaUpdated) == ("official", "10:00:00")
    assert [(m["percent"], m["reset"], m["bar"]) for m in home.quotaMeters] == [
        ("32% used", "resets 2h14m", 32),
        ("48% used", "resets Mon 00:00 UTC", 48),
        ("61% used", "resets 1 Jan", 61),
    ]


def test_quota_refresh_and_poll_use_the_provider_cache_contract():
    provider = FakeQuota(quota_snapshot(), quota_snapshot(meters=(Meter("rolling", 5, False),)))
    home = quota_home(provider)
    home.refreshQuota()
    home.pollQuota()
    assert provider.calls == [True, False] and home.quotaMeters[0]["percent"] == "5% used"


def test_quota_errors_are_inline_and_keep_the_last_reading():
    home = quota_home(FakeQuota(quota_snapshot(), UsageSnapshot(error="unauthorized")))
    home.refreshQuota()
    home.refreshQuota()
    assert home.quotaError == "OpenCode Go rejected the key. Update it in Settings."
    assert home.quotaStale is True and home.quotaMeters[0]["percent"] == "32% used"


def test_an_unknown_quota_percentage_is_explicit():
    snapshot = UsageSnapshot(meters=(Meter("rolling", None, False),), source="official")
    home = quota_home(FakeQuota(snapshot))
    home.refreshQuota()
    assert home.quotaMeters[0]["percent"] == "limit unknown"


def test_log_cap_and_auto_follow():
    times = [NOW]
    home = make(times=times)
    home.start()
    times[0] = NOW + timedelta(seconds=65)
    home.tick()
    home.append("INFO", "after a minute")
    assert home.activity[-1]["time"] == "10:01:05"

    home.setAutoFollow(False)
    for number in range(205):
        home.append("INFO", f"line {number}")
    assert home.autoFollow is False
    assert len(home.activity) == 200
    assert home.activity[-1]["message"] == "line 204"


def test_quota_key_is_read_on_the_calling_thread_and_passed_to_the_provider():
    provider = FakeQuota(quota_snapshot())
    home = quota_home(provider, quota_key=lambda: "secret")
    home.refreshQuota()
    assert provider.keys == ["secret"]


def next_task(number=306, state="ready", blocked_by=()):
    return NextTask(
        "repo",
        number,
        "Home next task",
        "Body",
        f"https://github.com/repo/issues/{number}",
        state,
        blocked_by,
        "feature/home-next-task",
        f"# {number}",
        True,
    )


def test_next_task_refresh_publishes_the_contract():
    home = make(next_task=next_task, next_task_async=False)

    home.refreshNextTask()

    assert (home.nextTaskRepository, home.nextTaskNumber, home.nextTaskTitle) == (
        "repo",
        306,
        "Home next task",
    )
    assert (home.nextTaskState, list(home.nextTaskBlockedBy)) == ("ready", [])
    assert home.nextTaskBranch == "feature/home-next-task"
    home.tick()
    assert (home.builderCard["state"], home.builderCard["queue"]) == (
        "ready",
        "Queue",
    )
    assert (home.nextTaskLoading, home.nextTaskError) == (False, "")

    blocked = make(
        next_task=lambda: next_task(state="blocked", blocked_by=(300, 305)),
        next_task_async=False,
    )
    blocked.refreshNextTask()
    assert (blocked.nextTaskState, list(blocked.nextTaskBlockedBy)) == ("blocked", [300, 305])

    empty = make(next_task=lambda: None, next_task_async=False)
    empty.refreshNextTask()
    empty.tick()
    assert (empty.nextTaskState, empty.builderCard["state"], empty.nextTaskNumber) == (
        "none",
        "empty",
        0,
    )


@pytest.mark.parametrize(
    "name", ("nextTaskUrl", "nextTaskPrompt", "nextTaskPromptAvailable", "hasNextTask")
)
def test_an_unread_next_task_property_is_not_published(name):
    home = make()
    meta = home.metaObject()
    published = {meta.property(i).name() for i in range(meta.propertyCount())}
    assert name not in published


def test_next_task_error_is_inline_and_keeps_the_last_task():
    results = iter([next_task(), GitHubUnavailable()])

    def load():
        result = next(results)
        if isinstance(result, Exception):
            raise result
        return result

    home = make(next_task=load, next_task_async=False, next_task_interval=0)
    home.refreshNextTask()
    home.refreshNextTask()

    assert (home.nextTaskError, home.nextTaskState) == ("GitHub is unavailable.", "error")
    assert home.nextTaskTitle == "Home next task"


def test_next_task_model_handles_short_ladders():
    assert make(ladders=lambda _store: ()).nextTaskModels == ""
    assert make(ladders=lambda _store: (("review",),)).nextTaskModels == ""


@pytest.mark.parametrize(
    ("ladder", "text"),
    [
        ((), ""),
        (("opencode-go/hy4",), "hy4"),
        (("opencode-go/hy4", "opencode-go/qwen3.7-plus", "x/y"), "hy4, then qwen3.7-plus"),
    ],
)
def test_the_dialog_names_the_first_two_build_models(ladder, text):
    assert make(ladders=lambda _store: (("review",), ladder)).nextTaskModels == text


def test_start_builder_reports_progress_and_done():
    calls = []

    def start(task, progress):
        calls.append(task.number)
        progress("building with worker-x")
        return "opened https://github.com/x/pull/1"

    home = make(start_builder=start, builder_async=False)
    home._next_task_value = next_task()

    home.startBuilder("repo", 306)

    assert calls == [306]
    assert home.builderState == "done"
    assert "opened" in home.builderMessage
    assert any(entry["message"].startswith("opened") for entry in home.activity)


def test_start_builder_surfaces_a_failure():
    def start(task, progress):
        raise ValueError("no branch")

    home = make(start_builder=start, builder_async=False)
    home._next_task_value = next_task()

    home.startBuilder("repo", 306)

    assert (home.builderState, home.builderMessage) == ("failed", "no branch")


def test_start_builder_surfaces_a_storage_failure():
    def start(task, progress):
        raise sqlite3.ProgrammingError("cross-thread store")

    home = make(start_builder=start, builder_async=False)
    home._next_task_value = next_task()

    home.startBuilder("repo", 306)

    assert (home.builderState, home.builderMessage) == ("failed", "cross-thread store")


@pytest.mark.parametrize(
    ("status", "message"),
    [
        ("stopped", "Stopped by you"),
        ("stopped: hy4: timeout", "Stopped by you · hy4: timeout"),
    ],
)
def test_a_build_ended_by_stop_says_so_and_is_no_failure(status, message):
    home = make(start_builder=lambda task, progress: status, builder_async=False)
    home._next_task_value = next_task()

    home.startBuilder("repo", 306)

    assert (home.builderState, home.builderMessage) == ("stopped", message)
    assert home.activity[-1]["message"] == message
    assert home.activity[-1]["level"] == "INFO"


STOPPED = "Stopped. Nothing is running."


@pytest.fixture
def stopping_home():
    """A working Home with a list of what it says once nothing runs any more."""
    home = headline_home([record(628, F)])
    said = []
    home.nothing_runs.connect(said.append)
    yield home, said
    live_steps.end("reviewer")
    live_steps.end("builder")


@pytest.mark.parametrize(
    ("role", "kind", "model", "headline"),
    [
        ("reviewer", "fix", "hy4", "Stopping… ending the hy4 fix of #628"),
        ("reviewer", "fix_ci", "hy4", "Stopping… ending the hy4 fix of #628"),
        ("reviewer", "review", "step-5", "Stopping… ending the step-5 review of #628"),
        ("builder", "build", "hy4", "Stopping… ending the hy4 build of #628"),
    ],
)
def test_home_says_stopping_until_the_run_has_gone(stopping_home, role, kind, model, headline):
    home, said = stopping_home
    live_steps.begin_run(role, kind, f"opencode-go/{model}", "repo", 628, "Title")

    home.stop()
    home.tick()
    assert (home.headline, said) == (headline, [])

    live_steps.end(role)
    home.tick()
    home.tick()
    assert home.headline == "Autopilot off · #628 waits for a fix"
    assert said == [STOPPED]


def test_stop_with_nothing_running_says_so_at_once(stopping_home):
    home, said = stopping_home
    home.stop()
    assert said == [STOPPED]


def test_the_ended_steps_own_line_does_not_stay_on_the_status_line(stopping_home):
    home, said = stopping_home
    home.stop()
    home.autopilotStatus("#628: pushed by hy4")
    assert said == [STOPPED, STOPPED]

    home.autopilotStatus("GitHub is unavailable.")
    home.autopilotStatus(STOPPED)
    assert said == [STOPPED, STOPPED]
    assert home.activity[-1]["message"] == "GitHub is unavailable."


def test_reading_many_pull_requests_does_not_repeat_that_nothing_runs(stopping_home):
    home, said = stopping_home
    home._state = "paused"  # as at a start with autopilot off
    for number in range(701, 719):
        home.autopilotStatus(f"#{number}: CI green")
    assert said == []

    home.stop()
    for number in range(701, 719):
        home.autopilotStatus(f"#{number}: CI failed")
    assert said == [STOPPED, STOPPED]


def test_a_build_without_a_model_yet_still_counts_as_running(stopping_home):
    home, said = stopping_home
    home._next_task_value = next_task()
    home._builder_state = "running"
    home.stop()
    assert said == []

    home._apply_builder("stopped", "")
    assert said == [STOPPED]


def test_start_while_still_stopping_goes_back_to_work(stopping_home):
    home, said = stopping_home
    live_steps.begin_run("reviewer", "fix", "opencode-go/hy4", "repo", 628, "Title")
    home.stop()

    home.start()
    assert home.state == "working" and "Stopping" not in home.headline

    live_steps.end("reviewer")
    home.tick()
    assert said == [] and "Stopping" not in home.headline


def builder_home(status="opened https://github.com/x/pull/1", **kwargs):
    """A Home with a ready task, and the numbers its builder was started with."""
    calls = []

    def start(task, progress):
        calls.append(task.number)
        return status

    home = make(start_builder=start, builder_async=False, **kwargs)
    home._next_task_value = next_task()
    return home, calls


@pytest.mark.parametrize(
    ("message", "who"),
    [
        ("Builder: opened PR 606", "builder"),
        ("Builder failed: no model", "builder"),
        ("Builder stopped by you.", "builder"),
        ("#606: fix in progress", "builder"),
        ("#606: fixing with hy4", "builder"),
        ("#606: fix failed: no reply", "builder"),
        ("#606: fix stopped", "builder"),
        ("#606: pushed by hy4", "builder"),
        ("#606: not pushed by hy4: GitHub refused it", "builder"),
        ("#606: no push by hy4", "builder"),
        ("#606: description updated by hy4", "builder"),
        ("#606: blocked: worker_no_progress", "builder"),
        ("#606: blocked: size_cap 612/400", "builder"),
        ("#606: waiting: all worker models resting until 22:40", "builder"),
        ("#606: review in progress", "reviewer"),
        ("#606: hy4 ran out of time after 30 min", "builder"),
        ("#606: glm-5.3 (Sarvam Code) is at its limit or can't be used", "builder"),
        ("#606: glm-5.3 (Sarvam Code) ended without a result", "builder"),
        ("#606: reviewing with step-5", "reviewer"),
        ("#606: approved by step-5", "reviewer"),
        ("#606: changes requested by step-5", "reviewer"),
        ("#606: review failed on step-5: no reply", "reviewer"),
        ("#606: blocked: review_failing", "reviewer"),
        ("#606: waiting: all review models resting until 22:40", "reviewer"),
        ("#606: CI green", "ci"),
        ("waiting for CI on #606", "ci"),
        ("idle: waiting for CI", "ci"),
        ("Autopilot off.", ""),
    ],
)
def test_an_activity_line_names_its_actor(message, who):
    home = make()
    home.append("INFO", message)
    entry = home.activity[-1]
    assert (entry["who"], entry["message"]) == (who, message.removeprefix("Builder: "))


def test_the_main_action_follows_what_runs_and_the_sign_in():
    errors = [""]
    home = make(autopilot_on=True)
    home._auth_check = lambda: errors[0]
    assert home.mainAction == "stop"
    home.stop()
    assert home.mainAction == "start"

    errors[0] = "gh is signed out"
    home.start()
    assert (home.state, home.mainAction) == ("auth_needed", "checkAuth")
    errors[0] = ""
    home.checkAuth()
    assert home.mainAction == "start"

    home._state, home._auth, home._builder_state = "stopped", "signed_out", "running"
    assert home.mainAction == "stop"  # A build still runs, so it can be stopped.
    home._state, home._builder_state = "paused", "idle"
    assert home.mainAction == "checkAuth"


def test_start_builder_waits_for_the_sign_in_check_to_end():
    started, release = threading.Event(), threading.Event()

    def check():
        started.set()
        assert release.wait(5)
        return {"github": "signed in", "account": "", "opencode": "signed in"}

    home, calls = builder_home(autopilot_on=False, connection_check=check, connections_async=True)
    home.start()
    assert started.wait(2)

    home.startBuilder("repo", 306)
    assert (home.state, calls) == ("authenticating", [])
    assert (home.builderState, home.builderMessage) == ("idle", "")

    release.set()
    home._auth_thread.join(5)
    QApplication.processEvents()
    home.startBuilder("repo", 306)
    assert (home.state, calls, home.builderState) == ("working", [306], "done")


def test_start_builder_needs_a_sign_in():
    home, calls = builder_home(auth="gh is signed out")
    home.start()

    home.startBuilder("repo", 306)

    assert (home.state, calls, home.builderState) == ("auth_needed", [], "idle")


def test_start_builder_needs_autopilot():
    home, calls = builder_home(autopilot_on=False)

    home.startBuilder("repo", 306)

    assert (home.state, calls, home.builderState) == ("paused", [], "idle")


def test_a_build_refused_as_paused_says_autopilot_is_off():
    home, _ = builder_home(status="paused", autopilot_on=True)

    home.startBuilder("repo", 306)

    assert home.builderMessage == "Autopilot is off. Turn it on to build."
    assert home.activity[-1]["message"] == home.builderMessage


def test_start_builder_refuses_a_stale_task():
    home = make(start_builder=lambda task, progress: "opened", builder_async=False)

    home.startBuilder("repo", 999)

    assert home.builderState == "failed"
    assert "no longer available" in home.builderMessage


def test_next_task_refreshes_are_throttled_until_forced():
    now, calls = [100.0], []

    def load():
        calls.append(1)
        return next_task()

    home = make(
        next_task=load,
        next_task_async=False,
        next_task_interval=60,
        next_task_clock=lambda: now[0],
    )
    home.refreshNextTask()
    home.refreshNextTask()
    assert calls == [1]

    now[0] = 161.0
    home.refreshNextTask()
    home.reloadNextTask()
    assert calls == [1, 1, 1]


def polled_home(load, now, **kwargs):
    return make(next_task=load, next_task_clock=lambda: now[0], **kwargs)


def test_a_waiting_task_becomes_ready_by_itself_once_its_blocker_closes():
    now, blocked_by, loading = [0.0], [632], []

    def load():
        loading.append(home.nextTaskLoading)
        return next_task(633, "blocked" if blocked_by else "ready", tuple(blocked_by))

    home = polled_home(load, now, next_task_async=False)
    home.refreshNextTask()
    assert (home.nextTaskState, list(home.nextTaskBlockedBy)) == ("blocked", [632])

    blocked_by.clear()
    now[0] = 59.0
    home.refreshNextTask()
    assert home.nextTaskState == "blocked"

    now[0] = 60.0
    home.refreshNextTask()
    assert home.nextTaskState == "ready"
    assert loading == [True, False], "a repeat lookup must not hide the card"


def test_no_next_task_lookup_while_a_build_starts_or_runs():
    calls = []
    home = polled_home(lambda: calls.append(1), [0.0], next_task_async=False)
    for builder_state in ("starting", "running"):
        home._builder_state = builder_state
        home.refreshNextTask()
    assert calls == []

    home._builder_state = "failed"
    home.refreshNextTask()
    assert calls == [1]


def test_a_lookup_that_ends_during_a_build_does_not_replace_its_task():
    home = make()
    home._next_task_value, home._builder_state = next_task(633), "running"
    home._apply_next_task(None, "")
    assert home.nextTaskNumber == 633


def test_a_reload_during_a_lookup_looks_again_afterwards():
    found = [306, 307]
    home = make(next_task=lambda: next_task(found.pop(0)), next_task_async=False)
    lookup = home._next_task

    def reordered_meanwhile():
        home._next_task = lookup
        task = lookup()
        home.reloadNextTask()
        return task

    home._next_task = reordered_meanwhile
    home.refreshNextTask()
    assert (home.nextTaskNumber, found) == (307, [])


def test_a_new_order_made_during_a_build_shows_right_after_it():
    found = [306, 307, 308]
    home = make(
        next_task=lambda: next_task(found.pop(0)),
        next_task_async=False,
        next_task_clock=lambda: 0.0,
    )
    home.refreshNextTask()
    home._builder_state = "running"
    home.reloadNextTask()
    assert home.nextTaskNumber == 306
    home._builder_state = "stopped"
    home.refreshNextTask()
    assert (home.nextTaskNumber, found) == (308, [])


def test_only_one_next_task_lookup_runs_at_a_time():
    now, calls, release = [0.0], [], threading.Event()

    def load():
        calls.append(1)
        release.wait(5)

    home = polled_home(load, now)
    home.refreshNextTask()
    lookup = home._next_task_thread
    now[0] = 120.0
    home.refreshNextTask()
    release.set()
    lookup.join(5)
    assert calls == [1]


def test_start_reports_the_signed_in_account():
    status = {"github": "signed in", "account": "Rakeshcool", "opencode": "signed in"}
    home = make(connection_check=lambda: status)
    accounts = []
    home.account_seen.connect(accounts.append)

    home.start()

    assert accounts == ["Rakeshcool"]


def test_a_check_without_an_account_reports_none():
    status = {"github": "not signed in", "account": "", "opencode": "signed in"}
    home = make(connection_check=lambda: status)
    accounts = []
    home.account_seen.connect(accounts.append)

    home.checkAuth()

    assert accounts == []


class UsageStore(FakeStore):
    def __init__(self):
        super().__init__()
        self.since = []
        self.resting = {}

    def usage_since(self, since):
        self.since.append(since)
        week = since <= datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        return [
            ModelTotals("anthropic/claude", 9 if week else 2, 1, 41_000, 2_500, 0, 900, 0, 0.0412),
            ModelTotals("ollama/qwen", 1, 0, 300, 20, 0, 0, 0, None),
        ]

    def resting_models(self, now):
        return self.resting


NON_GO = (("anthropic/claude",), ("ollama/qwen", "anthropic/claude"))


def test_only_non_go_models_show_gitkeeper_usage_and_never_ask_opencode_go():
    provider, store = FakeQuota(quota_snapshot()), UsageStore()
    store.resting = {"anthropic/claude": datetime(2026, 12, 8, 11, 30, tzinfo=timezone.utc)}
    home = quota_home(provider, NON_GO, store=store)

    home.refreshQuota()
    home.pollQuota()

    assert (home.tracksGo, provider.calls) == (False, [])
    assert home.usagePeriod == "today"
    assert home.usageRows == [
        {
            "model": "anthropic/claude",
            "runs": "2 runs",
            "limited": "1 limited",
            "tokens": "43.5k tokens",
            "cached": "Cached: 900 read, 0 written",
            "cost": "$0.04",
            "resting": "resting until "
            + datetime(2026, 12, 8, 11, 30, tzinfo=timezone.utc).astimezone().strftime("%H:%M"),
        },
        {
            "model": "ollama/qwen",
            "runs": "1 run",
            "limited": "",
            "tokens": "320 tokens",
            "cached": "Cached: 0 read, 0 written",
            "cost": "n/a",
            "resting": "",
        },
    ]


@pytest.mark.parametrize(
    ("language", "expected"),
    list(enumerate(["1 run", "1 ejecución", "1 exécution", "1 Lauf", "1 次运行"])),
)
def test_a_model_that_ran_once_says_one_run_in_every_language(language, expected):
    home = quota_home(FakeQuota(), NON_GO, store=UsageStore())
    home._translator.select_language(language)
    home.setUsagePeriod("week")

    assert home.usageRows[1]["runs"] == expected


def test_the_week_toggle_reads_seven_days_and_today_reads_since_midnight():
    store = UsageStore()
    home = quota_home(FakeQuota(), NON_GO, store=store)

    home.setUsagePeriod("week")

    assert home.usagePeriod == "week"
    assert store.since[-1] == datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    assert home.usageRows[0]["runs"] == "9 runs"
    home.setUsagePeriod("today")
    midnight = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc).astimezone()
    assert store.since[-1] == midnight.replace(hour=0, minute=0, second=0, microsecond=0)
    home.setUsagePeriod("year")
    assert home.usagePeriod == "today"


def test_only_models_that_ran_have_a_usage_row():
    home = quota_home(FakeQuota(), (("openai/gpt",), ("ollama/qwen",)), store=UsageStore())

    home.refreshQuota()

    # openai/gpt is in a list but didn't run; anthropic/claude ran but is in no list any more.
    assert [row["model"] for row in home.usageRows] == ["ollama/qwen", "anthropic/claude"]


def test_mixed_ladders_show_the_go_plan_and_the_models_that_ran():
    provider = FakeQuota(quota_snapshot())
    ladders = (("opencode-go/kimi-k3.1-pro", "anthropic/claude"), ("ollama/qwen",))
    home = quota_home(provider, ladders, store=UsageStore())

    home.refreshQuota()

    assert (home.tracksGo, provider.calls) == (True, [True])
    assert [row["model"] for row in home.usageRows] == ["anthropic/claude", "ollama/qwen"]


def test_a_saved_go_key_keeps_the_go_card_for_non_go_ladders():
    provider = FakeQuota(quota_snapshot())
    home = quota_home(provider, NON_GO, quota_key=lambda: "key", store=UsageStore())
    home.refreshQuota()
    assert (home.tracksGo, provider.keys) == (True, ["key"])


def test_tick_never_reads_the_store():
    catalog = [*LADDERS[0], *LADDERS[1]]
    home = headline_home([record(604, R)], resting=RESTING, catalog=catalog)
    for name in (name for name in dir(FakeStore) if not name.startswith("_")):
        setattr(home._store, name, lambda *_: pytest.fail("the store was read on the UI thread"))
    home._ladders = lambda _store: pytest.fail("the ladders were read on the UI thread")
    home.tick()
    assert (home.headline, home.queue) == ("Waiting · models back at 22:40", 1)
    assert home.nextTaskModels == "hy4"


@pytest.fixture
def real_store(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    yield store
    store.close()


def test_the_store_is_read_again_off_the_ui_thread_after_thirty_seconds(real_store, monkeypatch):
    times, threads = [NOW], []
    home = make(store=real_store, times=times, quota_async=True)
    read = home_module.home_snapshot.read_snapshot_from
    monkeypatch.setattr(
        home_module.home_snapshot,
        "read_snapshot_from",
        lambda *args: threads.append(threading.current_thread()) or read(*args),
    )
    real_store.record_event("repo", 58, "builder_failed", "Out of time", at=BACK_AT)
    times[0] = NOW + timedelta(seconds=29)
    home.tick()
    assert (threads, home.builderCard["state"]) == ([], "empty")
    times[0] = NOW + timedelta(seconds=30)
    home.tick()
    home._quota_thread.join(5)
    QApplication.processEvents()
    assert threads and threads[0] is not threading.main_thread()
    assert home.builderCard["state"] == "stopped"


def test_a_read_asked_for_during_a_read_runs_after_it(real_store):
    home = make(store=real_store, quota_async=True)
    home.refreshStore()
    first = home._quota_thread
    home.refreshStore()
    assert home._quota_thread is first
    first.join(5)
    QApplication.processEvents()
    second = home._quota_thread
    assert second is not first
    second.join(5)
    QApplication.processEvents()
    assert home._refresh_running is False


def test_a_failed_read_keeps_the_last_answer():
    home = headline_home([record(604, M)])

    def locked():
        raise sqlite3.OperationalError("database is locked")

    home._store.list_active = locked
    home.refreshStore()
    assert home.headline == "Your turn · #604 is ready to merge"


def test_new_resting_data_changes_the_builder_card():
    home = headline_home()
    assert home.builderCard["state"] == "empty"
    home._store.resting = {"opencode-go/hy4": BACK_AT}
    home.refreshStore()
    assert home.builderCard["headline"] == "Models back at 22:40"


def test_a_finished_build_leaves_the_card_before_the_next_read():
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "repo", 58, "Title")
    home = headline_home()
    assert home.builderCard["state"] == "building"
    live_steps.end("builder")
    home.tick()
    assert home.builderCard["state"] == "empty"


def logged(caplog) -> list[tuple[str, str]]:
    return [(r.levelname, r.message) for r in caplog.records if r.name.endswith(".home")]


def test_every_activity_entry_is_logged_at_its_level(caplog):
    caplog.set_level("INFO", "gitkeeper")
    home = HomeViewModel()
    for level in ("INFO", "OK", "WARN", "ERROR"):
        home.append(level, "100% of it")
    assert logged(caplog) == [
        (level, "100% of it") for level in ("INFO", "INFO", "WARNING", "ERROR")
    ]


def test_every_status_line_is_logged_once_even_when_home_does_not_list_it(caplog):
    caplog.set_level("INFO", "gitkeeper")
    home = HomeViewModel()
    crash = "Autopilot stopped: Something went wrong."
    lines = ["#18: merged", "idle: nothing to do", "Stopped. Nothing is running.", crash]
    for line in (*lines, lines[0], lines[0], ""):
        home.autopilotStatus(line)
    assert [text for _, text in logged(caplog)] == [*lines, lines[0], lines[0]]
    assert [text for level, text in logged(caplog) if level == "ERROR"] == [crash]
    assert len(home.activity) < len(logged(caplog))


@pytest.fixture
def run_steps():
    yield _run_steps
    live_steps.end("builder")
    live_steps.end("reviewer")


def _run_steps(build, kind):
    if build:
        live_steps.begin_run("builder", "build", "opencode-go/hy4", "repo", 58, "Title")
    if kind:
        live_steps.begin_run("reviewer", kind, "opencode-go/step-5", "repo", 606, "Title")


FOOTERS = {
    "both": (True, "review", "Building #58 with hy4 · reviewing #606 with step-5"),
    "both, fix": (True, "fix", "Building #58 with hy4 · fixing #606 with step-5"),
    "both, CI fix": (True, "fix_ci", "Building #58 with hy4 · fixing CI on #606 with step-5"),
    "build": (True, "", "Building #58 with hy4"),
    "review": (False, "review", "Reviewing #606 with step-5"),
    "fix": (False, "fix", "Fixing #606 with step-5"),
    "CI fix": (False, "fix_ci", "Fixing CI on #606 with step-5"),
    "nothing": (False, "", "Idle · nothing to do"),
}


@pytest.mark.parametrize("case", FOOTERS)
def test_the_footer_says_what_runs(run_steps, case):
    build, kind, expected = FOOTERS[case]
    run_steps(build, kind)
    home = headline_home()
    home.tick()
    assert home.footer == expected


def test_the_footer_and_home_agree_while_a_stop_ends_the_run(run_steps):
    run_steps(False, "review")
    home = headline_home(autopilot_on=False)
    home.tick()
    assert home.footer == home.headline == "Stopping… ending the step-5 review of #606"


def test_the_footer_speaks_the_chosen_language(run_steps):
    run_steps(True, "fix_ci")
    german = Translator()
    german.set_language("de")
    assert headline_home(translator=german).footer == (
        "Baut #58 mit hy4 · behebt die CI von #606 mit step-5"
    )


def test_the_footer_changes_only_while_something_runs(run_steps):
    run_steps(True, "")
    home = headline_home()
    changes = []
    home.changed.connect(lambda: changes.append(home.footer))
    home.followRun()
    home.followRun()
    live_steps.end("builder")
    home.followRun()
    home.followRun()
    assert changes == ["Building #58 with hy4"] * 2 + ["Idle · nothing to do"]


def test_open_reviews_for_names_the_pull_request():
    home, asked = make(), []
    home.openReviews.connect(lambda *pr: asked.append(pr))
    home.openReviewsFor("SumukhaK/GitKeeper", 606)
    assert asked == [("SumukhaK/GitKeeper", 606)]


def test_only_the_status_line_about_a_problem_carries_its_id():
    home = make(store=FakeStore())
    home.autopilotStatus("Reviewing with step-5")
    home.showProblem(0)
    home.autopilotStatus("Autopilot stopped: Something went wrong.")
    home.showProblem(7)
    home.append("INFO", "later")
    home.showProblem(8)
    home.autopilotStatus("idle: nothing to do")
    home.showProblem(9)  # Its line isn't in the list.
    assert [(row["message"], row["problem"]) for row in home.activity] == [
        ("Reviewing with step-5", 0),
        ("Autopilot stopped: Something went wrong.", 8),
        ("later", 0),
    ]


def build_problem(problem_id, at, source="build"):
    return SimpleNamespace(id=problem_id, source=source, code="", last_at=at.isoformat())


@pytest.mark.parametrize(
    ("status", "linked"),
    [
        ("failed: exit code 1", True),
        ("no commit: The SDK field is missing.", True),
        ("disk full", True),
        ("paused", False),
        ("already building", False),
        ("waiting: all worker models resting", False),
    ],
)
def test_only_the_line_of_a_failed_build_carries_a_problem_and_only_its_own(status, linked):
    start = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
    store = FakeStore(failure=("repo", 300, "an older build"))
    store.open_problems = [build_problem(5, start - timedelta(hours=1))]

    def run(task, progress):
        if status == "disk full":
            raise OSError(status)
        return status

    home = make(store=store, start_builder=run, builder_async=False, utcnow=lambda: start)
    home._next_task_value = next_task()
    home.startBuilder("repo", 306)
    line = home.activity[-1]
    assert line["problem"] == 0

    store.open_problems = [
        build_problem(7, start + timedelta(minutes=9), source="review"),
        build_problem(6, start + timedelta(minutes=9)),
    ]
    home.append("INFO", "later")
    home.refreshStore()
    assert [row["problem"] for row in home.activity[-2:]] == [6 if linked else 0, 0]


def used_engine(name, state="ready"):
    label, hint = {
        "opencode": ("OpenCode", "opencode auth login"),
        "sarvam-code": ("Sarvam Code", "sarvam-code login"),
    }[name]
    installed = state != "missing"
    return dict(name=name, label=label, installed=installed, state=state, login_hint=hint)


def engines_status(*used, opencode="", github="signed in", **errors):
    return {"github": github, "account": "", "opencode": opencode, "engines": list(used), **errors}


SARVAM, OPENCODE = used_engine("sarvam-code"), used_engine("opencode")
NO_OPENCODE = used_engine("opencode", "missing")


@pytest.mark.parametrize(
    ("status", "level", "message"),
    [
        (engines_status(SARVAM), "OK", "GitHub and your engines are ready: Sarvam Code."),
        (
            engines_status(SARVAM, OPENCODE, opencode="signed in"),
            "OK",
            "GitHub and your engines are ready: Sarvam Code, OpenCode.",
        ),
        (
            engines_status(used_engine("sarvam-code", "repair")),
            "OK",
            "GitHub and your engines are ready: Sarvam Code.",
        ),
        (
            engines_status(SARVAM, NO_OPENCODE, opencode="not signed in"),
            "ERROR",
            "Auth failed: OpenCode: Not installed",
        ),
        (
            engines_status(SARVAM, OPENCODE, opencode="not signed in"),
            "ERROR",
            "Auth failed: OpenCode: No models. Sign in with: opencode auth login",
        ),
        (
            engines_status(used_engine("sarvam-code", "missing"), NO_OPENCODE),
            "ERROR",
            "Auth failed: Sarvam Code: Not installed · OpenCode: Not installed",
        ),
        (
            engines_status(SARVAM, github="not signed in", github_error="No token."),
            "ERROR",
            "Auth failed: No token.",
        ),
    ],
)
@pytest.mark.parametrize("slot", ["checkAuth", "start"])
def test_the_sign_in_names_the_used_engines(slot, status, level, message):
    home = make(connection_check=lambda: status)
    getattr(home, slot)()
    assert home.authStatus == ("signed_in" if level == "OK" else "signed_out")
    line = next(e for e in reversed(home.activity) if e["level"] in ("OK", "ERROR"))
    if slot == "checkAuth" or level == "ERROR":
        assert (line["level"], line["message"]) == (level, message)
    assert slot == "checkAuth" or home.state == ("working" if level == "OK" else "auth_needed")


GITHUB_COMMANDS = ["gh auth login", "gh auth setup-git"]
SARVAM_ONLY = ["sarvam-code login"]


@pytest.mark.parametrize(
    ("status", "commands"),
    [
        (None, [*GITHUB_COMMANDS, "cmd /c opencode auth login"]),
        ({"github": "signed in", "opencode": "not signed in"}, ["cmd /c opencode auth login"]),
        (engines_status(SARVAM), SARVAM_ONLY),
        (engines_status(SARVAM, NO_OPENCODE), [*SARVAM_ONLY, "opencode auth login"]),
        (engines_status(SARVAM, github="not signed in"), [*GITHUB_COMMANDS, *SARVAM_ONLY]),
        (engines_status(SARVAM, github="unknown"), [*GITHUB_COMMANDS, *SARVAM_ONLY]),
    ],
)
def test_the_sign_in_commands_are_only_those_that_are_needed(status, commands):
    opened = []
    home = make(
        connection_check=lambda: status, open_terminal=lambda text: opened.append(text) or "Opened."
    )
    if status:
        home.refreshConnections()
    home.openTerminal()
    assert opened == [home.authCommands]
    assert home.authCommands.split("\n") == commands


def test_a_sign_in_to_github_runs_its_commands_also_when_it_is_signed_in():
    opened = []
    home = make(
        connection_check=lambda: engines_status(SARVAM),
        open_terminal=lambda text: opened.append(text) or "Opened.",
    )
    home.refreshConnections()
    home.signInToGithub()
    assert opened[0].split("\n") == [*GITHUB_COMMANDS, *SARVAM_ONLY]


@pytest.mark.parametrize("catalog", [None, ["go/x"]])
def test_an_engine_that_cannot_run_is_in_the_model_notices(catalog):
    store = FakeStore()
    if catalog:
        store.settings["model_catalog"] = json.dumps(catalog)
    ladders = (("sarvam-code:a",), ("go/x", "sarvam-code:a"))
    status = engines_status(used_engine("sarvam-code", "repair"), OPENCODE, opencode="signed in")
    home = make(store=store, ladders=lambda _store: ladders, connection_check=lambda: status)
    home.checkAuth()
    assert [entry["message"] for entry in home.activity[-2:]] == [
        "None of your review models are available. Pick models in Settings.",
        "Skipped, not available: sarvam-code:a",
    ]


def test_a_database_that_cannot_be_read_ends_the_check():
    def broken():
        raise sqlite3.OperationalError("database is locked")

    home = make(connection_check=broken)
    home.checkAuth()
    assert home.activity[-1]["message"] == "Auth failed: database is locked"


def test_home_counts_only_the_merges_after_it_opened():
    store = FakeStore()
    store.merges = 4
    home = make(store=store)
    assert home.property("merges") == 0
    store.merges = 5
    home.refreshStore()
    home.refreshStore()
    assert home.property("merges") == 1


def test_the_snapshot_knows_who_asked_for_each_waiting_fix(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        for number, phase in ((606, F), (607, F), (608, R)):
            store.put(PrRecord("GitKeeper", number, "a" * 40, phase, 1, 0, None, None))
        store.set_asked_by("GitKeeper", 606, "opencode-go/step-5")
        store.set_asked_by("GitKeeper", 608, "opencode-go/step-5")
        at = datetime(2026, 12, 7, tzinfo=timezone.utc)
        asked_by = home_snapshot.read_snapshot(store, None, at, at).asked_by
        # 607 was reviewed before GitKeeper kept the name.
        assert asked_by == {("GitKeeper", 606): "opencode-go/step-5", ("GitKeeper", 607): ""}
    finally:
        store.close()


def test_the_builds_timer_starts_again_with_the_next_model():
    home = building_home()
    start = datetime(2026, 12, 9, 10, 0)
    home._now = lambda: start
    home._builder_line("#591: hy4 ran out of time after 30 min")
    home._builder_line("#591: building with qwen3.7-plus")
    home._now = lambda: start + timedelta(seconds=5)
    assert home.headline == "Working · building #591 with qwen3.7-plus · 0:05"
