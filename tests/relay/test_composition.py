import base64
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import ANY, Mock, call

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from gitkeeper.__main__ import (
    _next_task_finder,
    bundled_templates,
    compose,
    load_templates,
    main,
)
from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState, PullRequestSnapshot
from gitkeeper.queue.errors import GitHubUnavailable, QueueError, SchemaMismatch, StorageUnavailable
from gitkeeper.relay.autopilot import Autopilot
from gitkeeper.relay.builder import claim
from gitkeeper.relay.config import EXAMPLE, Config, ConfigError, load_config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.queue_order import QueueState
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.home_snapshot import HomeSnapshot
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

REPO = "SumukhaK/Setu-mobile"
OWNER = "SumukhaK"
SHA = "a" * 40
API = "https://api.github.com"


@pytest.fixture(autouse=True, scope="module")
def _application():
    """Signals from a worker thread arrive only while an application exists."""
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _no_real_data(monkeypatch, tmp_path):
    """main() never touches the developer's own log or lock."""
    monkeypatch.setattr("gitkeeper.__main__._start_log", lambda: None)
    monkeypatch.setattr("gitkeeper.__main__.data_dir", lambda: tmp_path)


@pytest.fixture
def relay(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(EXAMPLE.replace("enabled = true", "enabled = false"), encoding="utf-8")
    store = RelayStore(tmp_path / "relay.sqlite3")
    yield load_config(config_path), store
    store.close()


def github_client():
    client = Mock(_api_url=API)
    client._get.side_effect = [
        ({"default_branch": "main"}, {}),
        ({"object": {"type": "commit", "sha": SHA}}, {}),
        *((content("prompt"), {}) for _ in range(3)),
    ]
    pull = PullRequestSnapshot(REPO, 19, OWNER, REPO, SHA, True, False, datetime.now(timezone.utc))
    client.list_open_pull_requests.return_value = [pull]
    client.get_check_state.side_effect = lambda repo, number, sha, required: CheckState(
        sha,
        required,
        tuple(
            CheckResult(name, str(index), SHA, CheckConclusion.success)
            for index, name in enumerate(required, 1)
        ),
    )
    client.get_pr_details.return_value = Mock(
        title="Setu-mobile pilot", is_open=True, is_merged=False
    )
    client.get_pr_comments.return_value = ()
    client.task_candidates.return_value = []
    client.parked_issues.return_value = []
    client.blocked_by_issue_numbers.return_value = ()
    client.integration_branch.return_value = "develop"
    return client


def poll_result(*, changed=(), merged=(), error=None, delay=300):
    return SimpleNamespace(
        delay=delay, changed=tuple(changed), error=error, ignored={}, merged=tuple(merged)
    )


def relay_thread_poller(*results):
    """A RelayPoller stand-in: each poll hands its result to the loop's change callback."""
    queue = list(results)

    class StubPoller:
        polls = []
        on_change = None

        def __init__(self, *args, **kwargs):
            self._on_change = args[-1]
            StubPoller.on_change = args[-1]

        def set_owner(self, owner):
            pass

        def poll_once(self):
            result = queue.pop(0) if len(queue) > 1 else queue[0]
            StubPoller.polls.append(result)
            if result.changed:
                self._on_change(result)
            return result

        def hurry(self):
            pass

    return StubPoller


def relay_clock():
    return SimpleNamespace(monotonic=lambda: 0.0, wait=threading.Event.wait)


def wait_for_polls(app, poller, count):
    deadline = time.monotonic() + 5
    while len(poller.polls) < count and time.monotonic() < deadline:
        app.wake.set()
        QApplication.processEvents()
    assert len(poller.polls) >= count


def count_refreshes(monkeypatch, app):
    counts = []
    original = app.refresh

    def counted(*args):
        counts.append(1)
        return original(*args)

    monkeypatch.setattr(app, "refresh", counted)
    return counted, counts


def test_composition_composes_every_configured_repository(tmp_path):
    config = Config(
        OWNER,
        (REPO, "SumukhaK/GitKeeper"),
        {REPO: ("build",), "SumukhaK/GitKeeper": ("test",)},
    )
    store = RelayStore(tmp_path / "relay.sqlite3")
    github = Mock(_api_url=API)
    github._get.side_effect = [
        ({"default_branch": "main"}, {}),
        ({"object": {"type": "commit", "sha": SHA}}, {}),
        *((content("prompt"), {}) for _ in range(3)),
    ]
    github.list_open_pull_requests.return_value = []
    try:
        with closing(
            compose(
                config,
                github=github,
                store=store,
                clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
                database=tmp_path / "relay.sqlite3",
            )
        ) as app:
            assert app.github is github
            assert isinstance(app.reviews, ReviewsViewModel)
            assert store.list_active() == []
    finally:
        store.close()


def test_what_home_reads_reaches_the_notifications_but_not_what_was_true_at_the_start(relay):
    config, store = relay
    store.put(PrRecord(REPO, 7, SHA, Phase.ready_to_merge, 0, 0, SHA, None, "Old"))
    with closing(
        compose(config, github=github_client(), store=store, reviews_async=False)
    ) as composed:
        told = []
        composed.notifier.wanted.connect(lambda text, *_: told.append(text))
        old = PrRecord(REPO, 7, SHA, Phase.ready_to_merge, 0, 0, SHA, None, "Old")
        new = PrRecord(REPO, 8, SHA, Phase.ready_to_merge, 0, 0, SHA, None, "New")
        composed.home.snapshot_read.emit(HomeSnapshot(active=(old, new), notify_windows=True))

    assert [text.split()[0] for text in told] == ["#8"]


def test_composition_polls_once_and_exposes_live_reviews(relay):
    config, store = relay
    github = github_client()
    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
            database=relay[1].path,
            reviews_async=False,
        )
    ) as app:
        assert app.github is github
        assert isinstance(app.reviews, ReviewsViewModel)
        assert store.get(REPO, 19).phase is Phase.review_needed
        assert app.reviews.refresh()
        assert app.reviews.items[0]["title"] == "Setu-mobile pilot"


def test_owner_switch_reaches_a_poller_restarted_on_the_relay_thread(relay, monkeypatch):
    config, store = relay
    restarted = threading.Event()
    owners = []

    class FakePoller:
        def __init__(self, *args, **kwargs):
            self._owner = ""

        def set_owner(self, owner):
            self._owner = owner
            owners.append(owner)
            restarted.set()

        def poll_once(self):
            return SimpleNamespace(delay=1, changed=(), error=None, ignored={})

        def hurry(self):
            pass

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=SimpleNamespace(monotonic=lambda: 0.0, wait=lambda event, seconds: event.wait()),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        app.settings.owner_changed.emit("Rakeshcool")
        assert app.poller._owner == "Rakeshcool"

        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", FakePoller)
        app.start()

        assert restarted.wait(2), "relay poller did not restart"
        assert app.poller._owner == "Rakeshcool"


def test_builder_worker_opens_its_own_store(relay, monkeypatch):
    config, store = relay
    store.set_setting("marker", "value")
    seen = []

    def fake_build_once(
        task,
        worker_store,
        workspace,
        github,
        *,
        config,
        now,
        progress=None,
        paused=None,
        engine=None,
        clock=None,
        problems=None,
    ):
        seen.append((worker_store is not store, now.tzinfo is not None))
        problems.record("build", severity="stopped", code="builder.failed")
        return f"opened {worker_store.get_setting('marker', '')}"

    monkeypatch.setattr("gitkeeper.__main__.build_once", fake_build_once)
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        thread = threading.Thread(
            target=app.home._start_builder, args=(object(), lambda line: None)
        )
        thread.start()
        thread.join(2)

        assert not thread.is_alive()
        assert [problem.summary for problem in store.problems()] == ["The build of a task failed"]
    assert seen == [(True, True)]


def test_a_finished_builder_wakes_the_poller(relay, monkeypatch):
    config, store = relay
    monkeypatch.setattr("gitkeeper.__main__.build_once", lambda *args, **kwargs: "opened")
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.wake.clear()
        app.home._start_builder(object(), lambda line: None)
        assert app.wake.is_set()


def test_a_wake_makes_the_poller_hurry(relay, monkeypatch):
    config, store = relay
    polled, hurried = threading.Event(), threading.Event()

    class FakePoller:
        def __init__(self, *args, **kwargs):
            pass

        def set_owner(self, owner):
            pass

        def poll_once(self):
            polled.set()
            return SimpleNamespace(delay=300, changed=(), error=None, ignored={})

        def hurry(self):
            hurried.set()

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=SimpleNamespace(monotonic=lambda: 0.0, wait=lambda event, seconds: event.wait()),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", FakePoller)
        app.start()
        # The loop clears an earlier wake just before it polls.
        assert polled.wait(5)
        assert not hurried.wait(0.1)
        app.wake.set()
        assert hurried.wait(2), "a wake did not reset the poll interval"


def test_closing_just_before_the_loop_clears_its_wake_still_ends_it(relay):
    config, store = relay

    class ClosedFirst(threading.Event):
        def clear(self):
            app._stop.set()  # What close() does, at the worst moment.
            self.set()
            super().clear()

    forever = SimpleNamespace(monotonic=lambda: 0.0, wait=lambda event, seconds: event.wait())
    app = compose(config, github=github_client(), store=store, clock=forever, database=store.path)
    app.wake = ClosedFirst()
    app.start()
    app._thread.join(5)
    ended = not app._thread.is_alive()
    app.wake.set()
    app._step_wanted.set()
    app._thread.join(5)
    assert ended, "the relay loop went on after close"


def test_composition_daemon_uses_the_default_clock_adapter(relay, monkeypatch):
    config, store = relay
    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(args.exc_value))
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.start()
        thread = app._thread
        thread.join(0.25)
        assert errors == []
        assert thread.is_alive()
    assert not thread.is_alive()


def test_autopilot_off_runs_the_poller_loop_unchanged(relay, monkeypatch):
    config, store = relay
    made = []
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: made.append(worker_store),
        )
    ) as app:
        app.start()
        app._thread.join(0.25)
    assert made == []
    assert app.autopilot_status == "autopilot off"


def test_old_model_runs_are_deleted_once_the_app_starts(relay):
    config, store = relay
    runs = store.path.parent / "runs"
    old, new = "20200101T000000-review-pr1-0a1b2c", "29990101T000000-review-pr1-0a1b2c"
    for name in (old, new):
        (runs / name).mkdir(parents=True)
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.start()
        deadline = time.monotonic() + 5
        while (runs / old).exists() and time.monotonic() < deadline:
            QApplication.processEvents()
    assert [folder.name for folder in runs.iterdir()] == [new]


def test_autopilot_on_steps_after_each_poll_on_its_own_thread(relay):
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    steps = []
    stepped = threading.Event()

    class FakeAutopilot:
        def step(self, now):
            steps.append((threading.current_thread().name, now.tzinfo))
            stepped.set()
            return "idle: nothing to do"

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: FakeAutopilot(),
        )
    ) as app:
        app.start()
        assert stepped.wait(2)
        assert app.autopilot_status == "idle: nothing to do"
    assert not app._thread.is_alive()
    assert steps[0] == ("gitkeeper-autopilot", timezone.utc)


def test_a_status_queued_before_close_does_not_crash_the_next_window(relay):
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    stepped = threading.Event()

    class IdleAutopilot:
        def step(self, now):
            stepped.set()
            return "idle: nothing to do"

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: IdleAutopilot(),
            reviews_async=False,
        )
    ) as app:
        app.start()
        assert stepped.wait(2)
    application = QApplication.instance() or QApplication([])
    application.processEvents()


def test_runtime_start_runs_autopilot_with_config_off_and_finishes_in_flight(relay):
    config, store = relay
    in_flight, release, finished, steps = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
        [],
    )

    class FakeAutopilot:
        def step(self, now):
            steps.append("start")
            in_flight.set()
            release.wait(2)
            steps.append("finish")
            finished.set()
            return "idle: nothing to do"

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: FakeAutopilot(),
        )
    ) as app:
        app.start()
        app.runtime.set()
        app.wake.set()
        assert in_flight.wait(2)
        app.runtime.clear()
        release.set()
        assert finished.wait(2)
        assert steps == ["start", "finish"]


def test_stop_ends_the_running_model_and_start_allows_runs_again(relay, monkeypatch):
    config, store = relay
    from gitkeeper import __main__ as entrypoint

    order = Mock()
    monkeypatch.setattr(entrypoint, "interrupt_runs", order.interrupt)
    monkeypatch.setattr(entrypoint, "allow_runs", order.allow)
    monkeypatch.setattr(entrypoint.Composition, "start", lambda self: None)
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.home.stop()
        assert order.mock_calls == [call.interrupt()] and not app.runtime.is_set()
        assert app.reviews.autopilotStatus == "Stopped. Nothing is running."
        app.translator.set_language("de")
        assert app.reviews.autopilotStatus == "Gestoppt. Es läuft nichts mehr."
        app.home.resume()
        assert order.mock_calls == [call.interrupt(), call.allow()] and app.runtime.is_set()


def test_home_and_header_share_one_state_and_restart_keeps_it_on(relay, monkeypatch):
    config, store = relay
    path = store.path
    clock = SimpleNamespace(monotonic=lambda: 0.0, wait=lambda event, seconds: event.wait())

    class QuietPoller:
        def __init__(self, *args, **kwargs):
            pass

        def set_owner(self, owner):
            pass

        def poll_once(self):
            return SimpleNamespace(delay=300, changed=(), error=None, ignored={})

        def hurry(self):
            pass

    class IdleAutopilot:
        def step(self, now):
            return "idle: nothing to do"

    def factory(worker_store):
        return IdleAutopilot()

    monkeypatch.setattr("gitkeeper.__main__.RelayPoller", QuietPoller)
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=path,
            clock=clock,
            autopilot_factory=factory,
        )
    ) as app:
        app.store.put(PrRecord(REPO, 56, SHA, Phase.review_needed, 0, 0, None, None))
        app.home._auth_check = lambda: ""
        app.home._connection_check = lambda: {}
        app.home._connections_async = False
        app.home._quota_async = False

        app.home.start()
        assert app.home.state == "working"
        assert app.settings.autopilotEnabled is True
        assert app.runtime.is_set()

        app.settings.setAutopilotEnabled(False)
        assert app.home.state == "paused"
        assert app.home.status == "Autopilot off"
        assert app.home.stage == "#56 waits for review; autopilot is off"
        assert app.settings.autopilotEnabled is False
        assert not app.runtime.is_set()

        app.home.start()
        assert app.home.state == "working"
        assert app.settings.autopilotEnabled is True
        assert app.runtime.is_set()

        app.home.stop()
        assert app.home.state == "paused"
        assert app.home.stage == "#56 waits for review; autopilot is off"
        assert app.settings.autopilotEnabled is False
        assert not app.runtime.is_set()

        app.settings.setAutopilotEnabled(True)
        assert app.home.state == "working"
        assert app.settings.autopilotEnabled is True
        assert app.runtime.is_set()

    reopened = RelayStore(path)
    with closing(
        compose(
            config,
            github=github_client(),
            store=reopened,
            database=path,
            clock=clock,
            autopilot_factory=factory,
        )
    ) as restarted:
        assert restarted.settings.autopilotEnabled is True
        assert restarted.runtime.is_set()
        assert restarted.home.state == "working"
        restarted.settings.setAutopilotEnabled(False)

    reopened_off = RelayStore(path)
    with closing(
        compose(
            config,
            github=github_client(),
            store=reopened_off,
            database=path,
            clock=clock,
            autopilot_factory=factory,
        )
    ) as restarted_off:
        assert restarted_off.home.state == "paused"
        assert restarted_off.settings.autopilotEnabled is False


def test_a_running_model_step_does_not_block_polling(relay, monkeypatch):
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    polls, running, most = [], [], []
    in_flight, release = threading.Event(), threading.Event()
    lock = threading.Lock()

    class FakePoller:
        def __init__(self, *args, **kwargs):
            pass

        def set_owner(self, owner):
            pass

        def poll_once(self):
            polls.append(threading.current_thread().name)
            return SimpleNamespace(delay=0, changed=(), error=None, ignored={})

        def hurry(self):
            pass

    class FakeAutopilot:
        def step(self, now):
            with lock:
                running.append(1)
                most.append(len(running))
            in_flight.set()
            release.wait(5)
            with lock:
                running.pop()
            return "idle: nothing to do"

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=SimpleNamespace(
                monotonic=lambda: 0.0, wait=lambda event, seconds: event.wait(0.01)
            ),
            database=store.path,
            autopilot_factory=lambda worker_store: FakeAutopilot(),
        )
    ) as app:
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", FakePoller)
        app.start()
        assert in_flight.wait(2)
        seen = len(polls)
        for _ in range(200):
            if len(polls) >= seen + 3:
                break
            release.wait(0.01)
        assert len(polls) >= seen + 3, "polling stopped while a model step ran"
        assert set(polls) == {"gitkeeper-relay"}
        release.set()
    assert max(most) == 1, "two autopilot steps ran at once"


def test_a_start_after_a_loop_died_restarts_it_and_runs_the_next_step(relay, monkeypatch):
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    calls, polls = [], []
    died, revived = threading.Event(), threading.Event()
    relay_died, relay_revived = threading.Event(), threading.Event()

    class CrashOnce:
        def step(self, now):
            calls.append(threading.current_thread().name)
            if len(calls) == 1:
                died.set()
                raise RuntimeError("boom")
            revived.set()
            return "idle: nothing to do"

    class CrashOncePoller:
        def __init__(self, *args, **kwargs):
            pass

        def set_owner(self, owner):
            pass

        def poll_once(self):
            polls.append(threading.current_thread().name)
            if len(polls) == 1:
                return SimpleNamespace(delay=0, changed=(), error=None, ignored={})
            if len(polls) == 2:
                relay_died.set()
                raise RuntimeError("relay boom")
            relay_revived.set()
            return SimpleNamespace(delay=300, changed=(), error=None, ignored={})

        def hurry(self):
            pass

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: CrashOnce(),
        )
    ) as app:
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", CrashOncePoller)
        app.start()
        assert relay_died.wait(2)
        assert died.wait(2)
        app._thread.join(5)
        app._stepper.join(5)
        assert not app._thread.is_alive()
        assert not app._stepper.is_alive()

        app.home._connection_check = lambda: {}
        app.home._connections_async = False
        app.home.start()

        assert relay_revived.wait(2), "a new relay loop did not step after Start"
        assert revived.wait(2), "a new autopilot loop did not step after Start"
        assert set(polls) == {"gitkeeper-relay"}
        assert set(calls) == {"gitkeeper-autopilot"}
        assert app._thread.is_alive()
    assert app.home.state == "working"


def test_a_crash_in_a_background_thread_is_shown_in_the_activity_log(relay, monkeypatch):
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    lines = []

    class Broken:
        def step(self, now):
            raise RuntimeError("boom")

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=lambda worker_store: Broken(),
        )
    ) as app:
        app.reviews.autopilot_status_posted.connect(
            lines.append, Qt.ConnectionType.DirectConnection
        )
        app.start()
        app._stepper.join(5)
        assert not app._stepper.is_alive()

        QApplication.processEvents()
        [problem_id] = [row["problem"] for row in app.home.activity if row["problem"]]

        assert "Autopilot stopped: Something went wrong." in lines
        problem = store.problem(problem_id)
        assert (problem.code, problem.source, problem.severity) == (
            "crash.thread",
            "Autopilot",
            "stopped",
        )
        assert problem.summary == "GitKeeper's background work stopped"
        assert problem.detail.startswith("Traceback")
        assert "RuntimeError: boom" in problem.detail


def test_a_github_error_is_one_problem_until_a_poll_succeeds(relay, monkeypatch):
    config, store = relay
    outcomes = [GitHubUnavailable(), GitHubUnavailable(), None]
    seen, lines, done = [], [], threading.Event()

    class FakePoller:
        def __init__(self, *args, **kwargs):
            pass

        def set_owner(self, owner):
            pass

        def poll_once(self):
            with closing(RelayStore(store.path)) as reader:
                seen.append([(p.code, p.severity, p.count) for p in reader.problems()])
            if not outcomes:
                done.set()
            error = outcomes.pop(0) if outcomes else None
            return SimpleNamespace(delay=300, changed=(), error=error, ignored={})

        def hurry(self):
            pass

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=SimpleNamespace(monotonic=lambda: 0.0, wait=lambda event, _: done.wait(0.01)),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        app.reviews.autopilot_status_posted.connect(
            lines.append, Qt.ConnectionType.DirectConnection
        )
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", FakePoller)
        app.start()
        assert done.wait(5)

    code = "github.unavailable"
    assert seen[:4] == [[], [(code, "warning", 1)], [(code, "warning", 2)], []]
    assert [line for line in lines if "poll" in line] == [
        "poll failed: GitHub could not be reached"
    ]


def test_a_merge_seen_by_the_poller_is_logged_in_the_activity_log(relay):
    config, store = relay
    store.put(PrRecord(REPO, 42, SHA, Phase.ready_to_merge, 0, 0, None, None))
    github = github_client()
    github.list_open_pull_requests.return_value = []
    github.get_pr_details.return_value = Mock(
        title="Merged PR", is_open=False, is_merged=True, is_draft=False, closed_at=""
    )

    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        messages = [entry["message"] for entry in app.home.activity]
        assert store.get(REPO, 42).phase is Phase.done

    assert messages == ["#42 was merged on GitHub"]


def test_a_merge_by_gitkeeper_is_logged_in_the_activity_log(relay):
    config, store = relay
    store.put(PrRecord(REPO, 56, SHA, Phase.ready_to_merge, 0, 0, SHA, None))
    github = github_client()
    github.list_open_pull_requests.return_value = []
    github.get_pr_details.return_value = Mock(
        title="Ready PR",
        head_sha=SHA,
        base_ref="develop",
        is_open=True,
        is_merged=False,
        is_draft=False,
    )
    github.merge_pull_request.return_value = "d" * 40

    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        assert app.reviews.merge(REPO, 56) is True
        messages = [entry["message"] for entry in app.home.activity]

    assert "Merged #56 into develop (ddddddd)" in messages


def test_a_merge_clicked_during_a_poll_is_logged_once_and_stays_done(relay):
    config, store = relay
    store.put(PrRecord(REPO, 1, SHA, Phase.ready_to_merge, 0, 0, SHA, None))
    store.put(PrRecord(REPO, 2, SHA, Phase.ci_pending, 0, 0, None, None))
    github = github_client()
    now = datetime.now(timezone.utc)
    pulls = {
        number: PullRequestSnapshot(REPO, number, OWNER, REPO, SHA, True, False, now)
        for number in (1, 2)
    }
    github.list_open_pull_requests.return_value = [pulls[1], pulls[2]]
    github.get_pr_details.return_value = Mock(
        title="Ready PR",
        head_sha=SHA,
        base_ref="develop",
        is_open=True,
        is_merged=False,
        is_draft=False,
    )
    github.merge_pull_request.return_value = "d" * 40
    armed = False

    def check_state(repo, number, sha, required):
        if armed and number == 2:
            assert app.reviews.merge(REPO, 1) is True
        return CheckState(
            sha,
            required,
            tuple(
                CheckResult(name, str(index), SHA, CheckConclusion.success)
                for index, name in enumerate(required, 1)
            ),
        )

    github.get_check_state.side_effect = check_state

    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        armed = True
        app.poller.poll_once()
        github.list_open_pull_requests.return_value = [pulls[2]]
        armed = False
        app.poller.poll_once()
        messages = [entry["message"] for entry in app.home.activity]
        first = store.get(REPO, 1)

    assert messages.count("Merged #1 into develop (ddddddd)") == 1
    assert "#1 was merged on GitHub" not in messages
    assert first.phase is Phase.done


def test_a_merge_noticed_by_the_relay_loop_is_written_once(relay, monkeypatch):
    config, store = relay
    done = PrRecord(REPO, 42, SHA, Phase.done, 0, 0, None, None)
    poller = relay_thread_poller(poll_result(changed=(done,), merged=((REPO, 42),)), poll_result())
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        wait_for_polls(app, poller, 3)
        messages = [entry["message"] for entry in app.home.activity]

    assert messages.count("#42 was merged on GitHub") == 1


def test_a_merge_noticed_by_the_relay_loop_looks_up_the_next_task(relay, monkeypatch):
    config, store = relay
    looked = threading.Event()
    done = PrRecord(REPO, 42, SHA, Phase.done, 0, 0, None, None)
    poller = relay_thread_poller(poll_result(changed=(done,), merged=((REPO, 42),)), poll_result())
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        monkeypatch.setattr(app.home, "_next_task", lambda: looked.set())
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        deadline = time.monotonic() + 5
        while not looked.is_set() and time.monotonic() < deadline:
            QApplication.processEvents()

    assert looked.is_set(), "Home did not look up the next task after the merge"


def test_merges_found_at_the_start_are_written_once_each(relay, monkeypatch):
    config, store = relay
    for number in (41, 42):
        store.put(PrRecord(REPO, number, SHA, Phase.ready_to_merge, 0, 0, None, None))
    github = github_client()
    github.list_open_pull_requests.return_value = []
    github.get_pr_details.return_value = Mock(
        title="Merged PR", is_open=False, is_merged=True, is_draft=False, closed_at=""
    )
    poller = relay_thread_poller(poll_result())
    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        wait_for_polls(app, poller, 2)
        messages = [entry["message"] for entry in app.home.activity]

    assert messages.count("#41 was merged on GitHub") == 1
    assert messages.count("#42 was merged on GitHub") == 1
    assert len(messages) == 2


def test_other_phase_changes_noticed_by_the_relay_loop_add_no_line(relay, monkeypatch):
    config, store = relay
    ci = PrRecord(REPO, 19, SHA, Phase.ci_pending, 0, 0, None, None)
    green = PrRecord(REPO, 19, SHA, Phase.review_needed, 0, 0, None, None)
    done = PrRecord(REPO, 42, SHA, Phase.done, 0, 0, None, None)
    poller = relay_thread_poller(
        poll_result(changed=(ci, done), merged=((REPO, 42),)),
        poll_result(changed=(green,)),
        poll_result(),
    )
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        before = [entry["message"] for entry in app.home.activity]
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        wait_for_polls(app, poller, 3)
        messages = [entry["message"] for entry in app.home.activity]

    assert messages == [*before, "#42 was merged on GitHub"]


def test_a_non_merge_relay_change_refreshes_and_adds_no_line(relay, monkeypatch):
    config, store = relay
    green = PrRecord(REPO, 19, SHA, Phase.review_needed, 0, 0, None, None)
    poller = relay_thread_poller(poll_result(changed=(green,)), poll_result())
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        callback, refreshes = count_refreshes(monkeypatch, app)
        before = [entry["message"] for entry in app.home.activity]
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        wait_for_polls(app, poller, 3)
        messages = [entry["message"] for entry in app.home.activity]

    assert poller.on_change == callback
    assert len(refreshes) == len(poller.polls) + 1
    assert messages == before


def test_a_merge_relay_change_refreshes_reports_once_and_looks_up_once(relay, monkeypatch):
    config, store = relay
    done = PrRecord(REPO, 42, SHA, Phase.done, 0, 0, None, None)
    poller = relay_thread_poller(poll_result(changed=(done,), merged=((REPO, 42),)), poll_result())
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            clock=relay_clock(),
            database=store.path,
            reviews_async=False,
        )
    ) as app:
        callback, refreshes = count_refreshes(monkeypatch, app)
        lookups = []
        monkeypatch.setattr(app.home, "_next_task", lambda: lookups.append(1))
        before = [entry["message"] for entry in app.home.activity]
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller", poller)
        app.start()
        wait_for_polls(app, poller, 3)
        deadline = time.monotonic() + 5
        while not lookups and time.monotonic() < deadline:
            QApplication.processEvents()
        messages = [entry["message"] for entry in app.home.activity]

    assert poller.on_change == callback
    assert len(refreshes) == len(poller.polls) + 1
    assert messages == [*before, "#42 was merged on GitHub"]
    assert len(lookups) == 1


def test_default_autopilot_factory_builds_the_driver(relay, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        autopilot = app.autopilot_factory(store)
    assert isinstance(autopilot, Autopilot)
    assert autopilot.actions.store is store
    assert autopilot.config is config


def content(text):
    encoded = base64.b64encode(text.encode()).decode()
    return {"type": "file", "encoding": "base64", "content": encoded}


def contents(*responses):
    github = Mock(_api_url=API)
    github._get.side_effect = [(response, {}) for response in responses]
    return github


def test_prompt_templates_are_built_per_repository():
    github = Mock()
    github.get_prompt_templates.side_effect = lambda repo: (
        {"review": "remote review"} if repo == REPO else {}
    )
    templates = load_templates(github, [REPO, "SumukhaK/GitKeeper"])
    assert templates[REPO]["review"] == "remote review"
    assert templates["SumukhaK/GitKeeper"]["review"] == bundled_templates()["review"]
    assert github.get_prompt_templates.call_count == 2


@pytest.mark.parametrize("payload", [None])
def test_malformed_remote_prompt_falls_back_instead_of_trusting_it(payload):
    github = Mock()
    github.get_prompt_templates.return_value = {}
    assert load_templates(github, [REPO]) == {REPO: bundled_templates()}


def test_bundled_prompt_copies_are_available():
    templates = bundled_templates()
    assert set(templates) == {"review", "changes", "task"}
    assert "<REVIEW PACKET>" in templates["review"]
    assert "<WORKER PROMPT from the reviewer's verdict block>" in templates["changes"]
    assert "<ISSUE_BODY" in templates["task"]


def test_entry_point_starts_composition_exposes_reviews_and_always_closes(monkeypatch, tmp_path):
    import gitkeeper.__main__ as entrypoint

    path = tmp_path / "config.toml"
    path.write_text("", encoding="utf-8")
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    composition = Mock(reviews=object())
    app_main = Mock(return_value=17)
    order = Mock()
    order.attach_mock(composition.close, "close")
    monkeypatch.setattr(entrypoint, "stop_all", order.stop_all)
    monkeypatch.setattr(entrypoint, "load_config", Mock(return_value=object()))
    monkeypatch.setattr(entrypoint, "compose", Mock(return_value=composition))
    monkeypatch.setattr(ui_app, "main", app_main)

    assert main([]) == 17
    composition.start.assert_called_once_with()
    composition.settings.refreshCatalog.assert_called_once_with()
    app_main.assert_called_once_with(
        argv=[],
        reviews_view_model=composition.reviews,
        settings_view_model=composition.settings,
        home_view_model=composition.home,
        problems_view_model=composition.problems,
        queue_view_model=composition.queue,
        store=composition.store,
        translator=composition.translator,
        instance=ANY,
        notifier=composition.notifier,
    )
    assert order.mock_calls == [call.stop_all(), call.close()]


def test_entry_point_shows_setup_only_when_the_config_is_missing(monkeypatch, tmp_path):
    import gitkeeper.__main__ as entrypoint

    path = tmp_path / "config.toml"
    app_main = Mock(return_value=17)
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "tell_no_answer", Mock())
    monkeypatch.setattr(ui_app, "main", app_main)
    setup = Mock()
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    monkeypatch.setattr(entrypoint, "SetupViewModel", Mock(return_value=setup))

    assert main([]) == 17
    assert app_main.call_args.kwargs == {
        "argv": [],
        "setup_view_model": setup,
        "store": ANY,
        "translator": ANY,
        "instance": ANY,
    }

    path.write_text("not = [valid", encoding="utf-8")
    assert main([]) == 2


def test_a_broken_config_is_explained_and_left_unchanged(monkeypatch, tmp_path):
    import gitkeeper.__main__ as entrypoint

    path = tmp_path / "config.toml"
    path.write_text(
        'owner = "SumukhaK\nrepositories = ["SumukhaK/Setu-mobile"]\n', encoding="utf-8"
    )
    before = path.read_bytes()
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    told = []
    monkeypatch.setattr(entrypoint, "tell_no_answer", told.append)
    monkeypatch.setattr(ui_app, "main", Mock())

    assert entrypoint.main([]) == 2

    assert len(told) == 1
    assert "Invalid TOML" in told[0]
    assert str(path) in told[0]
    assert path.read_bytes() == before
    assert ui_app.main.call_count == 0


def test_a_damaged_database_is_explained_and_left_unchanged(monkeypatch, tmp_path):
    import gitkeeper.__main__ as entrypoint

    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    database = tmp_path / "relay.sqlite3"
    database.write_bytes(b"not a database")
    before = database.read_bytes()
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: database)
    monkeypatch.setattr(entrypoint, "gh_token_provider", lambda: lambda: "")
    told = []
    monkeypatch.setattr(entrypoint, "tell_no_answer", told.append)
    monkeypatch.setattr(ui_app, "main", Mock())

    assert entrypoint.main([]) == 2

    assert len(told) == 1
    assert "file is not a database" in told[0]
    assert str(database) in told[0]
    assert database.read_bytes() == before
    assert ui_app.main.call_count == 0


@pytest.mark.parametrize(
    "error",
    [
        SchemaMismatch(),
        OSError("disk full"),
        ValueError("Relay database must be outside a git checkout."),
        ConfigError("bad config value"),
    ],
)
def test_a_start_failure_shows_its_reason_and_file(monkeypatch, tmp_path, error):
    import gitkeeper.__main__ as entrypoint

    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    told = []
    monkeypatch.setattr(entrypoint, "tell_no_answer", told.append)
    monkeypatch.setattr(entrypoint, "compose", Mock(side_effect=error))
    monkeypatch.setattr(ui_app, "main", Mock())

    assert entrypoint.main([]) == 2

    assert len(told) == 1
    assert str(error) in told[0]
    about = path if isinstance(error, ConfigError) else tmp_path / "relay.sqlite3"
    assert str(about) in told[0]
    assert ui_app.main.call_count == 0


def test_a_start_failure_is_written_to_the_log_without_tokens(monkeypatch, tmp_path):
    import logging
    import sys
    import threading
    from logging.handlers import RotatingFileHandler

    import gitkeeper.__main__ as entrypoint
    from gitkeeper.relay.diagnostics import setup_logging

    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    token = "ghp_" + "a1B2" * 9
    told = []
    monkeypatch.setattr(entrypoint, "tell_no_answer", told.append)
    monkeypatch.setattr(
        entrypoint, "compose", Mock(side_effect=ValueError(f"unknown value {token}"))
    )
    app_hook, thread_hook = sys.excepthook, threading.excepthook
    monkeypatch.setattr(
        entrypoint, "_start_log", lambda: setup_logging(tmp_path / "logs", secrets=())
    )
    logger = logging.getLogger("gitkeeper")
    try:
        assert entrypoint.main([]) == 2
        text = (tmp_path / "logs" / "gitkeeper.log").read_text(encoding="utf-8")
    finally:
        for handler in list(logger.handlers):
            if isinstance(handler, RotatingFileHandler):
                logger.removeHandler(handler)
                handler.close()
        sys.excepthook, threading.excepthook = app_hook, thread_hook

    assert "unknown value" in text
    assert str(tmp_path / "relay.sqlite3") in text
    assert token not in text
    assert token not in told[0]
    assert "[redacted]" in told[0]


def test_the_start_failure_message_exists_in_all_five_languages():
    english = Translator().text("start.failed")
    assert english.strip()
    for code in ("es", "fr", "de", "zh"):
        translator = Translator()
        translator.set_language(code)
        assert translator.text("start.failed").strip()
        assert translator.text("start.failed") != english


@pytest.mark.parametrize("code", ["en", "es", "fr", "de", "zh"])
def test_the_start_failure_uses_the_saved_language(monkeypatch, tmp_path, code):
    import gitkeeper.__main__ as entrypoint

    store = RelayStore(tmp_path / "relay.sqlite3")
    store.set_setting("language", code)
    store.close()
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    monkeypatch.setattr(entrypoint, "config_path", lambda: path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    told = []
    monkeypatch.setattr(entrypoint, "tell_no_answer", told.append)
    monkeypatch.setattr(entrypoint, "compose", Mock(side_effect=SchemaMismatch()))

    assert entrypoint.main([]) == 2

    translator = Translator()
    translator.set_language(code)
    assert told == [
        translator.message(
            "start.failed",
            {"reason": str(SchemaMismatch()), "file": tmp_path / "relay.sqlite3"},
        )
    ]


def test_a_saved_language_reaches_the_first_run_setup(monkeypatch, tmp_path):
    import gitkeeper.__main__ as entrypoint

    database = tmp_path / "relay.sqlite3"
    saved = RelayStore(database)
    saved.set_setting("language", "de")
    saved.close()
    monkeypatch.setattr(entrypoint, "config_path", lambda: tmp_path / "config.toml")
    monkeypatch.setattr(entrypoint, "store_path", lambda: database)
    languages, stores = [], []

    def app_main(**kwargs):
        stores.append(kwargs["store"])
        languages.append(Translator(store=kwargs["store"]).language)
        return 0

    monkeypatch.setattr(ui_app, "main", app_main)
    monkeypatch.setattr(entrypoint, "SetupViewModel", Mock(return_value=Mock()))

    assert main([]) == 0
    assert languages == ["de"]
    with pytest.raises(sqlite3.ProgrammingError):
        stores[0].get_setting("language", "")


@pytest.mark.parametrize(
    "failure", [sqlite3.OperationalError("database is locked"), SchemaMismatch()]
)
def test_first_run_survives_a_store_that_cannot_open(monkeypatch, tmp_path, failure):
    import gitkeeper.__main__ as entrypoint

    monkeypatch.setattr(entrypoint, "config_path", lambda: tmp_path / "config.toml")
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    monkeypatch.setattr(entrypoint, "RelayStore", Mock(side_effect=failure))
    app_main = Mock(return_value=17)
    monkeypatch.setattr(ui_app, "main", app_main)
    setup = Mock()
    monkeypatch.setattr(entrypoint, "SetupViewModel", Mock(return_value=setup))

    assert main([]) == 17
    assert app_main.call_args.kwargs == {
        "argv": [],
        "setup_view_model": setup,
        "store": None,
        "translator": ANY,
        "instance": ANY,
    }


def test_app_exposes_reviews_without_a_legacy_queue_service(monkeypatch):
    reviews = object()
    settings = object()
    engine = Mock()
    engine.rootObjects.return_value = [object()]
    application = Mock()
    application.exec.return_value = 23
    for name, value in {
        "QApplication": application,
        "QQmlApplicationEngine": engine,
    }.items():
        monkeypatch.setattr(ui_app, name, Mock(return_value=value))
    icon = Mock()
    monkeypatch.setattr(ui_app, "window_icon", icon)
    monkeypatch.setattr(ui_app, "TrayIcon", Mock())
    monkeypatch.setattr(ui_app, "taskbar", Mock())
    monkeypatch.setattr(ui_app.QQuickStyle, "setStyle", Mock())

    assert ui_app.main(argv=[], reviews_view_model=reviews, settings_view_model=settings) == 23
    application.setWindowIcon.assert_called_once_with(icon.return_value)
    context = engine.rootContext.return_value
    context.setContextProperty.assert_any_call("appReviewsViewModel", reviews)
    context.setContextProperty.assert_any_call("appSettingsViewModel", settings)


def test_compose_builds_the_settings_view_model_wired_to_store_config_and_catalog(relay):
    config, store = relay
    catalog_run = object()

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            catalog_run=catalog_run,
        )
    ) as composed:
        assert composed.settings._store is store
        assert composed.settings._config is config
        assert composed.settings._run is catalog_run
        assert composed.settings._follow_account is True
        assert composed.settings.autopilotEnabled is config.autopilot.enabled
        assert [row["id"] for row in composed.settings.reviewModels] == list(
            config.autopilot.review_models
        )


def test_a_build_cut_off_by_a_crash_is_shown_once_and_does_not_block_the_next_start(relay):
    config, store = relay
    store.record_event(REPO, 308, "builder_start", "feature/308-x")
    store.set_setting(f"builder_claim/{REPO}", '{"number": 308}')
    detail = "GitKeeper closed while this build was running."

    for _ in range(2):
        with closing(compose(config, github=github_client(), store=RelayStore(store.path))) as app:
            assert claim(store, REPO) is None
            assert store.count_events(REPO, 308, "builder_failed", detail) == 1
            card = app.home.builderCard
            assert (card["state"], card["number"], card["line"]) == ("stopped", 308, detail)


def test_compose_offers_the_oldest_ready_task_of_the_configured_repositories(relay):
    config, store = relay
    title = "Home: expose next task state"
    created = "2026-12-14T09:00:00Z"
    github = github_client()
    github.blocked_by_issue_numbers.return_value = (300,)
    github.task_candidates.side_effect = lambda repository: [
        TaskCandidate(repository, 305, "Blocked", "Scope", created, 1),
        TaskCandidate(repository, 306, title, "Scope", created, 0),
    ]

    with closing(compose(config, github=github, store=store, database=store.path)) as composed:
        task = composed.home._next_task()

    assert (task.repository, task.number, task.state) == (REPO, 306, "ready")
    assert task.skipped_blocked == ((REPO, 305),)
    assert task.branch == "feature/306-home-expose-next-task-state"
    assert "Scope" in task.prompt


def test_the_next_task_follows_the_saved_order_after_a_restart(relay):
    _, store = relay
    other = "SumukhaK/GitKeeper"
    found = {
        REPO: [
            TaskCandidate(REPO, number, "Task", "", f"2026-12-0{number}T09:00:00Z", 0)
            for number in (1, 2, 3)
        ],
        other: GitHubUnavailable(),
    }

    def candidates(repository):
        if isinstance(found[repository], Exception):
            raise found[repository]
        return found[repository]

    github = github_client()
    github.task_candidates.side_effect = candidates
    next_task = _next_task_finder(Config(OWNER, (REPO, other), {}), github, {}, store.path)
    store.save_queue(QueueState(((other, 9), (REPO, 3), (REPO, 5), (REPO, 1))))

    assert next_task().number == 3

    with closing(RelayStore(store.path)) as reopened:
        saved = reopened.load_queue()
    # 5 was closed, 2 is new, and 9 stays because its repository could not be read.
    assert saved.sequence == ((other, 9), (REPO, 3), (REPO, 1), (REPO, 2))
    assert saved.group_order == (REPO, other)


def test_the_queue_page_and_the_next_task_share_one_saved_order(relay):
    config, store = relay
    github = github_client()
    github.task_candidates.return_value = [
        TaskCandidate(REPO, number, "Task", "", f"2026-12-0{number}T09:00:00Z", 0)
        for number in (1, 2)
    ]
    store.save_queue(QueueState(((REPO, 2), (REPO, 1))))
    with closing(compose(config, github=github, store=store, database=store.path)) as app:
        app.queue.refresh()
        deadline = time.monotonic() + 5
        while app.queue.loading and time.monotonic() < deadline:
            QApplication.processEvents()
        rows = [(row["number"], row["state"]) for row in app.queue.rows]
    assert rows == [(2, "next"), (1, "ready")]
    assert _next_task_finder(config, github, {}, store.path)().number == 2


def test_the_queue_is_saved_only_when_it_changed(relay, monkeypatch):
    _, store = relay
    github = github_client()
    github.task_candidates.return_value = [TaskCandidate(REPO, 1, "Task", "", "2026-12-01", 0)]
    next_task = _next_task_finder(Config(OWNER, (REPO,), {}), github, {}, store.path)
    saves = []
    save = RelayStore.save_queue
    monkeypatch.setattr(
        RelayStore, "save_queue", lambda self, state: (saves.append(state), save(self, state))
    )

    next_task()
    next_task()

    assert [state.sequence for state in saves] == [((REPO, 1),)]


def test_an_unreadable_queue_is_an_error_the_home_page_can_show(relay, monkeypatch):
    _, store = relay
    monkeypatch.setattr(RelayStore, "load_queue", Mock(side_effect=sqlite3.OperationalError()))
    next_task = _next_task_finder(Config(OWNER, (REPO,), {}), github_client(), {}, store.path)

    with pytest.raises(StorageUnavailable):
        next_task()


def test_the_next_task_names_an_unreadable_repository_only_when_nothing_else_is_found(relay):
    _, store = relay
    other = "SumukhaK/GitKeeper"
    task = TaskCandidate(other, 60, "Task", "Body", "2026-12-14T09:00:00Z", 0)
    found = {REPO: GitHubUnavailable(), other: [task]}
    github = github_client()

    def candidates(repository):
        if isinstance(found[repository], Exception):
            raise found[repository]
        return found[repository]

    github.task_candidates.side_effect = candidates
    next_task = _next_task_finder(Config(OWNER, (REPO, other), {}), github, {}, store.path)

    assert next_task().number == 60

    found[other] = []
    with pytest.raises(QueueError, match=f"{REPO}: GitHub is unavailable."):
        next_task()


def test_the_account_seen_at_start_reaches_the_poller(relay, monkeypatch):
    config, store = relay
    monkeypatch.setattr("gitkeeper.ui.viewmodels.settings.set_owner", lambda path, owner: None)
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.home.account_seen.emit("Rakeshcool")

        assert app.poller._owner == "Rakeshcool"


def test_a_refused_github_sign_in_offers_githubs_commands_again(relay, monkeypatch):
    signed_in = {"github": "signed in", "account": "", "opencode": "signed in"}
    monkeypatch.setattr("gitkeeper.__main__.status_reader", lambda *_: lambda: signed_in)
    config, store = relay
    recorder, opened = ProblemRecorder(store, Translator().text), []
    problem = recorder.record("poll", severity="warning", code="github.auth")
    with closing(compose(config, github=github_client(), store=store, reviews_async=False)) as app:
        app.home._status_map = signed_in
        app.home._open_terminal = lambda commands: opened.append(commands) or "Opened."
        app.problems.open(problem)
        app.problems.runAction()
        assert [text.split("\n")[:2] for text in opened] == [["gh auth login", "gh auth setup-git"]]


def test_the_review_status_opt_in_reaches_every_review_path(relay):
    config, store = relay
    config = replace(config, review_status=frozenset({REPO}))
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        autopilot = app.autopilot_factory(store)
        assert autopilot.actions.review_status == {REPO}
        assert app.reviews._actions.review_status == {REPO}


def test_home_follows_a_poll_and_a_saved_model_list(relay, qtbot, monkeypatch):
    signed_in = {"github": "signed in", "account": "", "opencode": ""}
    monkeypatch.setattr("gitkeeper.__main__.status_reader", lambda *_: lambda: signed_in)

    def phases(app):
        return [record.phase for record in app.home._data.active]

    config, store = relay
    store.put(PrRecord(REPO, 19, SHA, Phase.ci_pending, 0, 0, None, None))
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        qtbot.waitUntil(lambda: phases(app) == [Phase.review_needed])
        store.put(PrRecord(REPO, 19, SHA, Phase.ready_to_merge, 1, 0, SHA, None))
        app.refresh()  # What a poll without a status line does.
        qtbot.waitUntil(lambda: phases(app) == [Phase.ready_to_merge])
        app.settings._catalog = ["opencode-go/new", *app.settings._review]
        app.settings._worker = ["opencode-go/new"]
        app.settings.save()
        qtbot.waitUntil(lambda: app.home.nextTaskModels == "new")
        app.settings.resetToConfig()
        first = short_name(config.autopilot.worker_models[0])
        qtbot.waitUntil(lambda: app.home.nextTaskModels.startswith(first))


def test_close_joins_the_reviews_refresh_worker(relay, monkeypatch):
    config, store = relay
    app = compose(config, github=github_client(), store=store, database=store.path)
    joined, worker = [], app.reviews._refresh_thread
    join = worker.join
    monkeypatch.setattr(worker, "join", lambda *a: (joined.append(1), join(*a)))
    app.close()
    assert joined == [1]


def test_the_window_counts_and_acts_on_open_problems(relay):
    config, store = relay
    with closing(
        compose(
            config, github=github_client(), store=store, database=store.path, reviews_async=False
        )
    ) as app:
        assert app.problems.openCount == 0
        problem_id = store.record_problem(
            "review", "stopped", "review.unreadable", "t", "d",
            repository=REPO, number=19, at=datetime.now(timezone.utc),
        )  # fmt: skip
        app.reviews.refresh()
        assert app.problems.openCount == 1

        store.put(
            replace(store.get(REPO, 19), phase=Phase.blocked, blocked_reason="review_unreadable")
        )
        app.problems.open(problem_id)
        app.problems.runAction()
        assert store.get(REPO, 19).phase is Phase.ci_pending  # From there to a review.


def test_the_line_after_a_failed_step_names_the_steps_own_problem(relay):
    QApplication.instance() or QApplication([])
    config, store = relay
    config = replace(config, autopilot=replace(config.autopilot, enabled=True))
    stepped = threading.Event()

    class Failing:
        steps = 0

        def __init__(self, worker_store):
            self.store = worker_store

        def step(self, now):
            self.steps += 1
            if self.steps == 1:
                for source in ("fix", "Watching GitHub"):
                    self.store.record_problem(source, "stopped", "worker.failed", "", "", at=now)
                return "PR #5: the fix failed"
            stepped.set()
            return "idle: nothing to do"

    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            autopilot_factory=Failing,
        )
    ) as app:
        app.start()
        deadline = time.monotonic() + 5
        linked = []
        while not linked or not stepped.is_set():
            assert time.monotonic() < deadline, app.home.activity
            app._step_wanted.set()
            QApplication.processEvents()
            linked = [r["problem"] for r in app.home.activity if r["problem"]]
        assert store.problem(linked[0]).source == "fix"


def test_no_other_loops_line_comes_between_a_line_and_its_problem(relay):
    config, store = relay
    posted = []
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        other = threading.Thread(target=lambda: app._post("other line"))

        def line_posted(line):
            posted.append(line)
            if line == "failed line":
                other.start()
                other.join(0.2)  # Time enough to come in between.

        app.reviews.autopilot_status_posted.connect(line_posted, Qt.ConnectionType.DirectConnection)
        app.reviews.problem_posted.connect(posted.append, Qt.ConnectionType.DirectConnection)
        app._post("failed line", 7)
        other.join(5)
    assert posted == ["failed line", 7, "other line", 0]


def test_a_crash_of_the_github_loop_is_counted_at_once(relay, monkeypatch):
    config, store = relay

    def broken(self):
        raise RuntimeError("boom")

    with closing(
        compose(
            config, github=github_client(), store=store, database=store.path, reviews_async=False
        )
    ) as app:
        QApplication.processEvents()  # The first refresh is over before the crash.
        monkeypatch.setattr("gitkeeper.__main__.RelayPoller.poll_once", broken)
        app.start()
        app._thread.join(5)
        assert not app._thread.is_alive()
        QApplication.processEvents()
        assert store.open_problem_count() == 1
        assert app.problems.openCount == 1


def test_home_and_settings_check_the_used_engines_again_after_the_lists_change(relay, monkeypatch):
    config, store = relay
    given, checks = [], []

    def status_reader(*arguments):
        given.append(arguments)
        used = len(given)  # Settings gets the first reader and Home the second.
        return lambda: checks.append(used) or {"github": "signed in", "account": "", "opencode": ""}

    monkeypatch.setattr("gitkeeper.__main__.status_reader", status_reader)
    monkeypatch.setattr("gitkeeper.__main__.RelayPoller", relay_thread_poller(poll_result()))
    with closing(compose(config, github=github_client(), store=store, database=store.path)) as app:
        app.home._connections_async = app.settings._connections_async = False
        assert given == [(config, store.path)] * 2
        app.settings._worker.clear()
        app.settings.save()  # Refused: a list may not be empty.
        assert checks == []
        app.settings.resetToConfig()
        assert sorted(checks) == [1, 2]
