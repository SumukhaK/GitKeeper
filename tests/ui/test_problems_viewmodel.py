import ast
import logging
import sys
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication

from gitkeeper.relay import autopilot_fix, autopilot_review
from gitkeeper.relay.diagnostics import setup_logging
from gitkeeper.relay.explain import ACTIONS
from gitkeeper.relay.opencode import INTERRUPTED, RunResult, RunUsage
from gitkeeper.relay.run_archive import archive_for, record_run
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
        "cause": "saved detail",
        "runId": "run-2",
    }
    problems.close()
    assert problems.current == {}


@pytest.mark.parametrize(
    ("kind", "start"),
    [("build", "builder_start"), ("fix", "fix_start"), ("review", "review_start")],
)
def test_details_name_only_the_models_of_the_try_that_failed(store, kind, start):
    def attempt(minutes, *models_and_runs):
        store.record_event(REPO, 58, start, at=NOW + timedelta(minutes=minutes))
        for offset, (model, run_id) in enumerate(models_and_runs, start=1):
            at = NOW + timedelta(minutes=minutes + offset)
            store.record_run_usage(at, REPO, 58, kind, model, None, "other", run_id)

    attempt(-60, ("go/old", "run-1"))
    attempt(-30, ("go/hy4", "a"), ("go/qwen3.7-plus", "run-2"))
    problem_id = fail(store)
    attempt(-10, ("go/later", "run-3"))  # A later try is not part of it either.
    problems = make(store)

    problems.open(problem_id)

    assert problems.current["models"] == "hy4, qwen3.7-plus"


def block_codes(module):
    """Every code a module blocks a pull request with, read from its calls of block()."""
    codes = set()
    for function in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
        if not isinstance(function, ast.FunctionDef):
            continue
        nodes = list(ast.walk(function))
        assigned = {
            node.targets[0].id: node.value
            for node in nodes
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        }
        for node in nodes:
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("block", "_block"):
                reason = node.args[-1]
                reason = assigned.get(getattr(reason, "id", ""), reason)
                if isinstance(reason, ast.JoinedStr):
                    reason = reason.values[0]
                if isinstance(reason, ast.Constant):
                    codes.add(reason.value.partition(":")[0])
    return codes


def test_every_code_autopilot_blocks_with_has_words():
    codes = block_codes(autopilot_fix) | block_codes(autopilot_review)
    assert codes >= {
        "size_cap", "worker_no_progress", "review_failing", "review_unreadable",
        "asks_missing", "asks_invalid",
    }  # fmt: skip
    text = Translator().text
    assert [code for code in sorted(codes) if text(f"blocked.{code}") == f"blocked.{code}"] == []


@pytest.mark.parametrize(
    ("detail", "cause"),
    [
        ("worker_no_progress", "The worker tried twice and pushed no fix. Push one yourself, "),
        ("size_cap: 612/400", "The fix needs about 612 lines; the limit is 400. "),
        (
            "asks_missing: Ask 1, Ask 2",
            "The reviewer didn't say whether these earlier asks are done: Ask 1, Ask 2. ",
        ),
        ("Traceback\nWorkspaceError: disk full\n", "WorkspaceError: disk full"),
        ("hy4 failed: timeout", "hy4 failed: timeout"),
        ("", ""),
    ],
)
def test_a_block_is_a_sentence_and_the_report_keeps_the_saved_detail(store, detail, cause):
    store.record_problem("fix", "stopped", "unknown", "", detail, repository=REPO, number=5, at=NOW)
    problems = make(store)
    problems.open(0)

    assert problems.current["cause"].startswith(cause)
    blocked = detail.partition(":")[0] in ("worker_no_progress", "size_cap", "asks_missing")
    assert problems.current["detail"] == (problems.current["cause"] if blocked else detail)
    problems.copyReport()
    assert detail.strip() in QApplication.clipboard().text()


def test_the_cause_follows_the_chosen_language(store):
    store.record_problem("fix", "stopped", "worker.no_push", "", "worker_no_progress", at=NOW)
    translator = Translator()
    problems = ProblemsViewModel(store, translator)
    problems.open(0)
    translator.language = "de"
    assert problems.current["cause"] == translator.text("blocked.worker_no_progress")
    assert problems.current["cause"] != Translator().text("blocked.worker_no_progress")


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


def finish(problems):
    deadline = datetime.now(timezone.utc) + timedelta(seconds=5)
    while problems.thread:
        assert datetime.now(timezone.utc) < deadline
        QApplication.processEvents()


def test_the_store_is_read_off_the_ui_thread_one_request_at_a_time(store, monkeypatch):
    QApplication.instance() or QApplication([])
    first = fail(store)
    threads = []

    def opened(path):
        threads.append(threading.current_thread().name)
        return RelayStore(path)

    monkeypatch.setattr("gitkeeper.ui.viewmodels.problems.RelayStore", opened)
    problems = make(store, reads_async=True)
    problems.refresh()
    problems.open(first)
    finish(problems)
    assert (problems.openCount, problems.current["id"]) == (1, first)
    problems.solve()
    finish(problems)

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
    assert home.activity[-1]["message"] == "no commit: The SDK field is missing."
    problems = make(store)
    problems.open(fail(store, at=datetime.now(timezone.utc)))

    problems.copyReport()

    report = QApplication.clipboard().text()
    assert "Builder: no commit" in report
    assert "SDK" not in report


def test_the_lists_are_read_only_while_the_page_shows_them(store):
    solved = fail(store, number=57, severity="warning", source="review", code="model.timeout")
    store.resolve_problem(solved, NOW)
    fail(store)
    newest = fail(store, code="crash.thread", source="Autopilot", at=NOW + timedelta(minutes=1))
    fail(store, at=NOW + timedelta(minutes=2))
    problems = make(store)
    problems.refresh()
    assert (problems.problems, problems.runs) == ([], [])

    problems.listing = True

    clock = f"{NOW.astimezone() + timedelta(minutes=2):%H:%M}"
    first, second = problems.problems
    assert first["meta"] == f"r #58 · Today {clock} · seen 2 times"
    assert (first["sentence"], first["severity"], first["word"]) == (
        "The build of a task failed",
        "stopped",
        "Build stopped",
    )
    assert (second["id"], second["word"]) == (newest, "GitKeeper stopped")

    problems.showSolved = True
    assert [(row["id"], row["word"]) for row in problems.problems] == [(solved, "Warning")]
    problems.showSolved = False
    problems.open(newest)
    problems.solve()
    assert [row["id"] for row in problems.problems] == [first["id"]]


def test_the_runs_are_listed_newest_first_with_what_is_known(store):
    known = RunUsage(17_000, 1_400, 0, 0, 0, 0.02)
    for minutes, kind, result in (
        (0, "review", RunResult("ok", "none", "", known)),
        (1, "fix", RunResult("", "other", "timeout")),
        (2, "build", RunResult("", "other", "exit code 1")),
        (3, "build", RunResult("", "limit", "429")),
    ):
        at = NOW + timedelta(minutes=minutes)
        record_run(store, kind, REPO, 58, "go/hy4", ["opencode"], result, at, at)
    store.record_run_usage(
        NOW + timedelta(minutes=4), REPO, 58, "fix", "go/hy4", None, INTERRUPTED
    )  # No files, as when the owner keeps no runs.
    problems = make(store)
    problems.listing = True

    rows = problems.runs
    assert [(row["kind"], row["result"]) for row in rows] == [
        ("fix", "stopped"),
        ("build", "limit"),
        ("build", "failed"),
        ("fix", "timeout"),
        ("review", "ok"),
    ]
    assert {key: rows[-1][key] for key in ("time", "task", "model", "tokens", "cost")} == {
        "time": f"Today {NOW.astimezone():%H:%M}",
        "task": "#58",
        "model": "hy4",
        "tokens": "18.4k",
        "cost": "$0.02",
    }
    assert (rows[0]["runId"], rows[0]["tokens"], rows[0]["cost"]) == ("", "n/a", "n/a")


def meta_of(store, result):
    """The saved facts of a run that ended with this result."""
    run_id = record_run(store, "build", REPO, 7, "m", ["opencode"], result, NOW, NOW)
    return archive_for(store).root / "runs" / run_id / "meta.json"


@pytest.mark.parametrize(
    ("error", "shown"),
    [
        ("Model not found: go/gone. Did you mean: go/hy4?", "not_found"),
        ("Free usage limit reached (weekly, resets in 2d 12h)", "limit"),
    ],
)
def test_a_missing_model_is_not_a_reached_limit(store, error, shown):
    meta_of(store, RunResult("", "limit", error))
    problems = make(store)
    problems.listing = True
    assert [row["result"] for row in problems.runs] == [shown]


@pytest.mark.parametrize(
    "damaged", [b'{"outc', b"[]", b"\xff", b'{"raw_error": 5}', None, "folder"]
)
def test_a_limit_without_readable_facts_stays_a_limit(store, damaged):
    meta = meta_of(store, RunResult("", "limit", "Model not found: go/gone."))
    meta.unlink()
    if damaged == "folder":  # Reading it fails, as when another program holds the file.
        meta.mkdir()
    elif damaged is not None:
        meta.write_bytes(damaged)
    problems = make(store)
    problems.listing = True
    assert [row["result"] for row in problems.runs] == ["limit"]


@pytest.mark.parametrize("damaged", [b'{"outc', b"[]", b"\xff"])
def test_a_run_with_a_damaged_file_counts_as_failed(store, damaged):
    QApplication.instance() or QApplication([])
    fail(store)
    result = RunResult("", "other", "timeout")
    run_id = record_run(store, "fix", REPO, 7, "m", ["opencode"], result, NOW, NOW)
    (archive_for(store).root / "runs" / run_id / "meta.json").write_bytes(damaged)
    problems = make(store, reads_async=True)

    problems.listing = True
    finish(problems)

    assert [row["result"] for row in problems.runs] == ["failed"]
    assert problems.openCount == 1


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_an_unforeseen_error_in_a_read_does_not_stop_the_next_one(store):
    QApplication.instance() or QApplication([])
    problems = make(store, reads_async=True)
    problems._start(lambda _store: {}["missing"])
    finish(problems)
    fail(store)

    problems.refresh()
    finish(problems)

    assert problems.openCount == 1


def test_an_opened_run_gives_its_reply_and_log_or_says_they_are_not_kept(store):
    result = RunResult("The reply", "none", "", stderr="log line")
    run_id = record_run(store, "fix", REPO, 7, "m", ["opencode"], result, NOW, NOW)
    problems = make(store)
    assert problems.openedRun == {}
    problems.openRun(run_id)
    assert problems.openedRun == {"runId": run_id, "reply": "The reply", "log": "log line"}
    problems.openRun("20261223T093000-fix-pr7-000000")
    assert problems.openedRun["reply"] == problems.openedRun["log"] == "Not kept"


def test_the_lists_hold_the_newest_200_rows(store):
    for number in range(1, 203):
        fail(store, number=number, at=NOW + timedelta(seconds=number))
        store.record_run_usage(NOW, REPO, number, "fix", "m", None, "none")
    problems = make(store)
    problems.listing = True
    assert (len(problems.problems), len(problems.runs)) == (200, 200)
    assert problems.problems[0]["meta"].startswith("r #202 ")
    assert problems.runs[0]["task"] == "#202"
