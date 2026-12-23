import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from gitkeeper.relay.explain import ACTIONS
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator

REPO = "o/r"
NOW = datetime(2026, 12, 23, 9, 30, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        yield store


def fail(store, code="builder.failed", number=58, *, severity="stopped", source="build", at=NOW):
    return store.record_problem(
        source, severity, code, "saved title", "saved detail",
        repository=REPO, number=number, run_id="run-2", at=at,
    )  # fmt: skip


def make(store, **kwargs):
    return ProblemsViewModel(store, Translator(), now=lambda: NOW, **kwargs)


def test_opening_a_problem_says_what_happened_in_the_owners_words(store):
    for minutes, model in ((-300, "go/old"), (-40, "go/hy4"), (-1, "go/qwen3.7-plus")):
        at = NOW + timedelta(minutes=minutes)
        store.record_run_usage(at, REPO, 58, "build", model, None, "other", f"run-{minutes}")
    store.record_run_usage(NOW, REPO, 58, "build", "go/qwen3.7-plus", None, "other", "run-2")
    fail(store)
    problem_id = fail(store)
    problems = make(store)
    assert problems.current == {}

    problems.open(problem_id)

    assert problems.current == {
        "id": problem_id,
        "title": "The build of a task failed",
        "step": "Open the log to see why, then press Start builder to try again.",
        "action": "open_logs",
        "severity": "Build stopped",
        "time": f"Today {NOW.astimezone():%H:%M}",
        "repository": REPO,
        "number": 58,
        "models": "hy4, qwen3.7-plus",
        "count": 2,
        "detail": "saved detail",
        "runId": "run-2",
    }
    problems.close()
    assert problems.current == {}


@pytest.mark.parametrize(
    ("source", "severity", "word"),
    [
        ("review", "stopped", "Review blocked"),
        ("fix", "stopped", "Fix blocked"),
        ("Autopilot", "stopped", "GitKeeper stopped"),
        ("review", "warning", "Warning"),
        ("poll", "info", "Note"),
    ],
)
def test_the_severity_is_a_word(store, source, severity, word):
    problems = make(store)
    problems.open(fail(store, source=source, severity=severity))
    assert problems.current["severity"] == word


def test_an_older_problem_shows_its_date_and_a_missing_one_opens_nothing(store):
    problems = make(store)
    problems.open(fail(store, at=NOW - timedelta(days=3)))
    assert problems.current["time"].startswith("2026-12-20 ")
    problems.open(999)
    assert problems.current == {}


def test_open_without_an_id_opens_the_newest_problem(store):
    newest = fail(store, number=2, at=NOW)
    fail(store, number=1, at=NOW - timedelta(hours=1))
    problems = make(store)
    problems.open(0)
    assert problems.current["id"] == newest


def test_the_count_follows_the_store_and_solving_lowers_it(store):
    first = fail(store)
    problems = make(store)
    problems.refresh()
    assert problems.openCount == 1

    fail(store, number=59)
    problems.refresh()
    assert problems.openCount == 2

    problems.open(first)
    problems.solve()
    assert (problems.openCount, problems.current) == (1, {})
    assert store.problem(first).resolved_at is not None


def test_the_texts_follow_the_language(store):
    translator = Translator()
    problems = ProblemsViewModel(store, translator, now=lambda: NOW)
    problems.open(fail(store, "review.failing", source="review"))
    seen = []
    problems.changed.connect(lambda: seen.append(problems.current["title"]))
    translator.select_language(1)
    assert seen == ["La revisión automática falló 3 veces"]


CODE_FOR = {
    "start": "crash.thread",
    "sign_in": "github.auth",
    "open_models": "review.failing",
    "reset": "review.unreadable",
    "open_pr": "worker.no_push",
    "open_logs": "worker.failed",
    "none": "github.unavailable",
}


def test_every_action_calls_its_own_command(store):
    class Commands(QObject):
        done = Signal(str, str, int)

    commands, calls = Commands(), []
    commands.done.connect(lambda *call: calls.append(call))
    actions = {
        name: lambda repository, number, name=name: commands.done.emit(name, repository, number)
        for name in ("start", "sign_in", "reset")
    }
    problems = make(store, actions=actions)
    problems.modelsWanted.connect(lambda: calls.append("models"))
    problems.logWanted.connect(lambda: calls.append("log"))
    problems.linkWanted.connect(calls.append)

    assert set(CODE_FOR) == set(ACTIONS)
    problems.runAction()
    assert calls == []
    for code in CODE_FOR.values():
        problems.open(fail(store, code, source="fix"))
        problems.runAction()
    problems.open(fail(store, "ci.infra", source="build"))
    problems.runAction()

    assert calls == [
        ("start", REPO, 58),
        ("sign_in", REPO, 58),
        "models",
        ("reset", REPO, 58),
        "https://github.com/o/r/pull/58",
        "log",
        "https://github.com/o/r/issues/58",
    ]


def test_the_store_is_read_off_the_ui_thread_one_request_at_a_time(store, monkeypatch):
    application = QApplication.instance() or QApplication([])
    first = fail(store)
    threads = []

    def opened(path):
        threads.append(threading.current_thread().name)
        return RelayStore(path)

    monkeypatch.setattr("gitkeeper.ui.viewmodels.problems.RelayStore", opened)
    problems = make(store, reads_async=True)
    problems.refresh()
    problems.open(first)
    problems.solve()
    deadline = datetime.now(timezone.utc) + timedelta(seconds=5)
    while store.problem(first).resolved_at is None or problems.busy:
        assert datetime.now(timezone.utc) < deadline
        application.processEvents()

    assert threads == ["gitkeeper-problems"] * 3
    assert (problems.openCount, problems.current) == (0, {})
