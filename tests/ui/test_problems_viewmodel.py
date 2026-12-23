import logging
import sys
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication

from gitkeeper.relay.diagnostics import setup_logging
from gitkeeper.relay.explain import ACTIONS
from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.run_archive import record_run
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.update_check import UpdateChecker
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel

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
    logs = store.path.parent / "logs"
    return ProblemsViewModel(store, Translator(), now=lambda: NOW, logs=logs, **kwargs)


def write_log(store, name, *minutes_and_texts):
    lines = [
        f"{(NOW + timedelta(minutes=minutes)).astimezone().isoformat(timespec='seconds')} {text}\n"
        for minutes, text in minutes_and_texts
    ]
    file = store.path.parent / "logs" / name
    file.parent.mkdir(exist_ok=True)
    file.write_text("".join(lines), encoding="utf-8")
    return file


def test_opening_a_problem_says_what_happened_in_the_owners_words(store):
    calls = ((-300, "go/old", "a"), (-40, "go/hy4", "b"), (0, "go/qwen3.7-plus", "run-2"))
    for minutes, model, run_id in calls:
        at = NOW + timedelta(minutes=minutes)
        store.record_run_usage(at, REPO, 58, "build", model, None, "other", run_id)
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
        "source": "build",
        "severity": "stopped",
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


def test_an_older_problem_shows_its_date_and_no_id_opens_the_newest(store):
    problems = make(store)
    problems.open(fail(store, at=NOW - timedelta(days=3)))
    assert problems.current["time"].startswith("2026-12-20 ")
    problems.open(999)
    assert problems.current == {}
    newest = fail(store, number=2)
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
    calls = []
    actions = {
        name: lambda *pr, name=name: calls.append((name, *pr))
        for name in ("start", "sign_in", "reset")
    }
    problems = make(store, actions=actions)
    problems.modelsWanted.connect(lambda: calls.append("models"))
    problems.linkWanted.connect(calls.append)

    assert set(CODE_FOR) == set(ACTIONS)
    problems.runAction()
    assert calls == []
    for code in CODE_FOR.values():
        problems.open(fail(store, code, source="fix"))
        problems.runAction()

    assert calls == [
        ("start", REPO, 58),
        ("sign_in", REPO, 58),
        "models",
        ("reset", REPO, 58),
        "https://github.com/o/r/pull/58",
        QUrl.fromLocalFile(str(store.path.parent / "logs")).toString(),
    ]


def test_the_store_is_read_off_the_ui_thread_one_request_at_a_time(store, monkeypatch):
    application = QApplication.instance() or QApplication([])
    first = fail(store)
    threads = []

    def opened(path):
        threads.append(threading.current_thread().name)
        return RelayStore(path)

    def finish():
        deadline = datetime.now(timezone.utc) + timedelta(seconds=5)
        while problems.thread:
            assert datetime.now(timezone.utc) < deadline
            application.processEvents()

    monkeypatch.setattr("gitkeeper.ui.viewmodels.problems.RelayStore", opened)
    problems = make(store, reads_async=True)
    problems.refresh()
    problems.open(first)
    finish()
    assert (problems.openCount, problems.current["id"]) == (1, first)
    problems.solve()
    finish()

    assert threads == ["gitkeeper-problems"] * 3
    assert (problems.openCount, problems.current) == (0, {})


def test_the_log_shows_two_minutes_around_the_problem_from_every_file(store):
    write_log(store, "gitkeeper.log.1", (-2.1, "INFO too early"), (-2, "INFO first"))
    trace = "ERROR failed\nTraceback\n  disk full"
    write_log(store, "gitkeeper.log", (0, trace), (2, "INFO last"), (2.1, "INFO too late\n  trace"))
    problems = make(store)
    problems.open(fail(store))
    shown = [line.partition(" ")[2] for line in problems.logExcerpt.splitlines()]
    assert shown == ["INFO first", "ERROR failed", "", " disk full", "INFO last"]
    assert "Traceback" in problems.logExcerpt


def test_the_reply_is_shown_or_a_note_that_it_was_not_kept(store):
    run_id = record_run(
        store, "build", REPO, 58, "m", ["opencode"], RunResult("The reply", "none", ""), NOW, NOW
    )
    problems = make(store)
    problems.open(
        store.record_problem("build", "stopped", "builder.failed", "", "", run_id=run_id, at=NOW)
    )
    assert problems.output == "The reply"
    problems.open(fail(store))  # Its run has no folder.
    assert problems.output == "The model's output was not kept."
    problems.close()
    assert (problems.output, problems.logExcerpt) == ("", "")


def test_a_problem_always_opens_on_its_error(store):
    problems = make(store)
    problems.open(fail(store))
    assert problems.tab == "error"
    problems.tab = "log"
    assert problems.tab == "log"
    problems.close()
    problems.open(fail(store))
    assert problems.tab == "error"


def test_the_copied_report_has_the_facts_and_no_secret_and_no_reply(store):
    secrets = ("sk-" + "a" * 40, "ghp_" + "b" * 36, "github_pat_" + "c" * 30)
    run_id = record_run(
        store, "fix", REPO, 7, "m", ["opencode"], RunResult("The reply", "none", ""), NOW, NOW
    )
    write_log(store, "gitkeeper.log", *((0, f"INFO line {n} {secrets[n % 3]}") for n in range(50)))
    problems = make(store)
    problem_id = store.record_problem(
        "fix", "stopped", "worker.failed", "", f"exit code 1 {' '.join(secrets)}",
        repository=REPO, number=7, run_id=run_id, at=NOW,
    )  # fmt: skip
    problems.open(problem_id)

    problems.copyReport()

    report = QApplication.clipboard().text()
    assert report.startswith(f"## {problems.current['title']}\n")
    assert "`worker.failed`" in report
    assert NOW.isoformat() in report
    assert f"GitKeeper {UpdateChecker().version}" in report
    assert f"https://github.com/{REPO}/pull/7" in report
    assert "exit code 1 [redacted]" in report
    assert [n for n in range(50) if f"INFO line {n} " in report] == list(range(10, 50))
    assert not any(kind in report for kind in ("sk-", "ghp_", "github_pat_", "The reply"))


def test_a_report_about_gitkeeper_itself_has_no_link(store):
    problems = make(store)
    problems.open(store.record_problem("app", "stopped", "crash.thread", "", "boom", at=NOW))
    problems.copyReport()
    assert "github.com" not in QApplication.clipboard().text()


def test_the_report_after_a_build_without_a_commit_has_no_word_of_the_reply(store, monkeypatch):
    for module in (sys, threading):  # Put back after the test: the log sets its own hooks.
        monkeypatch.setattr(module, "excepthook", module.excepthook)
    handler = setup_logging(store.path.parent / "logs")
    try:
        home = HomeViewModel(store, auth_check=lambda: "", quota_async=False)
        home._apply_builder("no commit: The SDK field is missing.", "")
    finally:
        logging.getLogger("gitkeeper").removeHandler(handler)
        handler.close()
    assert home.activity[-1]["message"] == "Builder: no commit: The SDK field is missing."
    problems = make(store)
    problems.open(fail(store, at=datetime.now(timezone.utc)))

    problems.copyReport()

    report = QApplication.clipboard().text()
    assert "Builder: no commit" in report
    assert "SDK" not in report
