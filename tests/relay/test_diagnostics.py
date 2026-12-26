import logging
import re
import sys
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gitkeeper import __main__ as app
from gitkeeper.queue.errors import GitHubAuthorizationError
from gitkeeper.relay import diagnostics, go_key
from gitkeeper.relay.config import data_dir
from gitkeeper.relay.diagnostics import ProblemRecorder, logs_dir, redact, setup_logging
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.verdict import VerdictError
from gitkeeper.ui.i18n import Translator

TOKENS = {
    "personal token": "ghp_" + "a1B2" * 9,
    "app token with dots": "ghs_123_eyJhbGci.eyJpc3Mi.c2ln-bmF0_dXJl",
    "fine-grained token": "github_pat_" + "11ABC_def" * 5,
    "API key": "sk-" + "Ab3_-x" * 7,
    "short API key": "sk-abc123",
}


@pytest.fixture(autouse=True)
def _clean_logging(monkeypatch):
    """Each test gets its own log handlers, exception hooks and secrets."""
    logger = logging.getLogger("gitkeeper")
    handlers, level = logger.handlers[:], logger.level
    monkeypatch.setattr(sys, "excepthook", lambda *_: None)
    monkeypatch.setattr(threading, "excepthook", lambda _: None)
    monkeypatch.setattr(diagnostics, "_secrets", set())
    yield
    for handler in set(logger.handlers) - set(handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(level)


def log_text(tmp_path) -> str:
    return (tmp_path / "logs" / "gitkeeper.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("token", TOKENS.values(), ids=TOKENS.keys())
@pytest.mark.parametrize("around", ["{}", "token={}&x=1", "https://x:{}@github.com", "a\\n{}\\n"])
def test_redact_removes_a_token_wherever_it_stands(token, around) -> None:
    text = redact(around.format(token))
    assert token not in text
    assert "[redacted]" in text


def test_redact_removes_a_bearer_value_and_keeps_ordinary_text() -> None:
    assert redact('{"Authorization": "Bearer abc.def/+="}') == (
        '{"Authorization": "Bearer [redacted]"}'
    )
    plain = "feature/task-queue-order on disk-usage, #557: 3 passed"
    assert redact(plain) == plain


def test_a_secret_never_reaches_the_file_by_any_route(tmp_path) -> None:
    setup_logging(tmp_path / "logs", secrets=("", "saved-go-key"))
    log = logging.getLogger("gitkeeper.relay.autopilot")
    log.info("key %s", "saved-go-key")
    log.info("dict %(token)s", {"token": TOKENS["personal token"]})
    log.warning("stack", stack_info=True)
    try:
        raise RuntimeError("failed with saved-go-key and " + TOKENS["API key"])
    except RuntimeError:
        log.exception("run failed")

    text = log_text(tmp_path)
    assert "saved-go-key" not in text
    assert not any(token in text for token in TOKENS.values())
    assert text.count("[redacted]") >= 4
    assert "RuntimeError: failed with [redacted] and [redacted]" in text


def test_a_go_key_saved_while_the_app_runs_is_redacted_too(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(go_key, "write_secret", lambda *_: None)
    setup_logging(tmp_path / "logs")
    assert go_key.GoKey(backend=object()).save("typed-later")
    logging.getLogger("gitkeeper.relay.go_key").info("key typed-later")
    assert "typed-later" not in log_text(tmp_path)


def test_a_line_has_local_time_level_and_the_short_logger_name(tmp_path) -> None:
    setup_logging(tmp_path / "logs")
    logging.getLogger("gitkeeper.relay.autopilot").error("Größe %d", 3)

    line = log_text(tmp_path)
    found = re.fullmatch(r"(\S+) ERROR autopilot Größe 3\n", line)
    assert found, line
    at = datetime.fromisoformat(found[1])
    assert at.microsecond == 0
    assert at.utcoffset() == datetime.now().astimezone().utcoffset()


def test_the_file_rotates_at_two_megabytes_and_keeps_five_backups(tmp_path) -> None:
    handler = setup_logging(tmp_path / "logs")
    assert handler.baseFilename == str(tmp_path / "logs" / "gitkeeper.log")
    assert (handler.maxBytes, handler.backupCount) == (2_000_000, 5)
    assert handler.encoding == "utf-8"


def test_an_uncaught_error_in_a_thread_is_logged_with_its_traceback(tmp_path) -> None:
    seen = []
    threading.excepthook = lambda args: seen.append(args.exc_type)
    setup_logging(tmp_path / "logs")

    def broken_loop():
        raise ValueError("boom")

    thread = threading.Thread(target=broken_loop, name="gitkeeper-relay")
    thread.start()
    thread.join()

    text = log_text(tmp_path)
    assert "ERROR diagnostics Uncaught error in gitkeeper-relay\nTraceback" in text
    assert "in broken_loop" in text
    assert "ValueError: boom" in text
    assert seen == [ValueError]


def test_an_uncaught_error_in_the_app_is_logged_but_closing_it_is_not(tmp_path) -> None:
    seen = []
    sys.excepthook = lambda kind, *_: seen.append(kind)
    setup_logging(tmp_path / "logs")
    for error in (KeyError("lost"), KeyboardInterrupt(), SystemExit(1)):
        sys.excepthook(type(error), error, None)

    text = log_text(tmp_path)
    assert "Uncaught error in the app\nKeyError: 'lost'" in text
    assert text.count("Uncaught") == 1
    assert seen == [KeyError, KeyboardInterrupt, SystemExit]


def open_app(monkeypatch, tmp_path, folder) -> tuple[int, list[bool]]:
    opened = []

    def window(**_):
        opened.append((folder / "gitkeeper.log").is_file())
        return 0

    monkeypatch.setattr(app, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(app, "logs_dir", lambda: folder)
    monkeypatch.setattr(app, "config_path", lambda: tmp_path / "config.toml")
    monkeypatch.setattr(app, "store_path", lambda: tmp_path / "relay.sqlite3")
    monkeypatch.setattr(app, "GoKey", lambda: SimpleNamespace(read=lambda: "saved-go-key"))
    monkeypatch.setattr(app.ui_app, "main", window)
    return app.main([]), opened


def test_the_log_exists_before_the_window_opens(tmp_path, monkeypatch) -> None:
    assert logs_dir() == data_dir() / "logs"
    assert open_app(monkeypatch, tmp_path, tmp_path / "logs") == (0, [True])
    logging.getLogger("gitkeeper.x").info("saved-go-key")
    assert "saved-go-key" not in log_text(tmp_path)


def test_the_app_opens_without_a_log_when_the_folder_cannot_be_made(tmp_path, monkeypatch) -> None:
    (tmp_path / "file").write_text("", encoding="utf-8")
    assert open_app(monkeypatch, tmp_path, tmp_path / "file" / "logs") == (0, [False])


def test_a_recorded_problem_has_a_code_a_plain_summary_and_a_redacted_traceback(tmp_path) -> None:
    setup_logging(tmp_path / "logs")
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        recorder = ProblemRecorder(store, Translator().text)
        try:
            raise VerdictError("ASKS list is wrong " + TOKENS["personal token"])
        except VerdictError as error:
            first = recorder.record(
                "review", error, repository="o/r", number=5, run_id="r1", severity="warning"
            )
        second = recorder.record("fix", reason="worker_no_progress", severity="warning")

        problem = store.problem(first)
        assert (problem.code, problem.source, problem.severity) == (
            "review.asks_missing",
            "review",
            "warning",
        )
        assert (problem.repository, problem.number, problem.run_id) == ("o/r", 5, "r1")
        assert problem.summary == "A review reply skipped an earlier ask"
        assert problem.detail.startswith("Traceback")
        assert "VerdictError: ASKS list is wrong [redacted]" in problem.detail
        assert store.problem(second).code == "worker.no_push"
        assert store.problem(second).detail == "worker_no_progress"
    assert "WARNING diagnostics review: A review reply skipped an earlier ask" in log_text(tmp_path)


@pytest.mark.parametrize(
    ("error", "ending"),
    [
        (GitHubAuthorizationError("HTTP 401"), "GitHub authorization failed.\nCause: HTTP 401"),
        (GitHubAuthorizationError(), "GitHub authorization failed.\n"),
    ],
    ids=["with a cause", "without"],
)
def test_a_saved_problem_ends_with_the_cause_of_the_error(tmp_path, error, ending) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        problem_id = ProblemRecorder(store).record("poll", error, severity="warning")
        problem = store.problem(problem_id)
    assert problem.detail.endswith(ending)
    assert problem.code == "github.auth"


def test_a_problem_that_cannot_be_saved_is_logged_and_does_not_raise(tmp_path) -> None:
    setup_logging(tmp_path / "logs")
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.close()
    recorder = ProblemRecorder(store, Translator().text)
    assert recorder.record("poll", reason="timeout", severity="warning") == 0
    assert "Could not save a problem" in log_text(tmp_path)


def test_a_crashed_loop_leaves_its_traceback_in_the_log(tmp_path) -> None:
    setup_logging(tmp_path / "logs")
    reviews = Mock()
    composition = Mock(reviews=reviews, _database=tmp_path / "relay.sqlite3", translator=None)

    def loop():
        raise RuntimeError("boom " + TOKENS["personal token"])

    thread = app.Composition._background(composition, "Autopilot", loop, "gitkeeper-test")
    thread.start()
    thread.join()

    text = log_text(tmp_path)
    assert "ERROR main Autopilot stopped\nTraceback" in text
    assert "in loop" in text
    assert "RuntimeError: boom [redacted]" in text
    assert TOKENS["personal token"] not in text


def test_a_problem_names_the_newest_run_since_the_step_began(tmp_path) -> None:
    now = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        recorder = ProblemRecorder(store, Translator().text)
        for minutes, number, run_id in ((-5, 5, "old"), (1, 5, "a"), (2, 5, "b"), (3, 6, "other")):
            at = now + timedelta(minutes=minutes)
            store.record_run_usage(at, "o/r", number, "fix", "m", None, "other", run_id)

        def record(number: int, severity: str):
            return store.problem(
                recorder.record(
                    "fix",
                    reason="exit code 1",
                    repository="o/r",
                    number=number,
                    severity=severity,
                    otherwise="worker.failed",
                    since=now,
                )
            )

        problem = record(5, "warning")
        assert (problem.code, problem.severity, problem.run_id) == ("worker.failed", "warning", "b")
        assert record(7, "warning").run_id == ""
        assert (record(5, "stopped").severity, record(5, "stopped").count) == ("stopped", 3)
