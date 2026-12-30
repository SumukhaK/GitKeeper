"""The local log file: rotating, and free of secrets (ADR 0005)."""

from __future__ import annotations

import logging
import re
import sqlite3
import sys
import threading
import traceback
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay.config import data_dir
from gitkeeper.relay.explain import RELAY_BLOCKS, classify, explain
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore

_MAX_BYTES = 2_000_000
_BACKUPS = 5
_REDACTED = "[redacted]"
# A short sk- match must not follow a letter, so that "task-queue" stays readable. An escaped
# line end, as in a repr, is not a letter.
_TOKEN = re.compile(
    r"gh[pousr]_[\w.-]+|github_pat_\w+|(?:(?<![A-Za-z])|(?<=\\[nrt]))sk-[\w-]+|sk-[\w-]{32,}"
    r"|(?<=Bearer )[\w.~+/=-]+",
    re.IGNORECASE,
)

_LINE_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d(?= )")

_log = logging.getLogger(__name__)
_secrets: set[str] = set()


def logs_dir() -> Path:
    return data_dir() / "logs"


def add_secret(secret: str) -> None:
    """Keep a value that has no recognisable pattern out of the log from now on."""
    if secret.strip():
        _secrets.add(secret.strip())


def redact(text: str) -> str:
    for secret in sorted(_secrets, key=len, reverse=True):
        text = text.replace(secret, _REDACTED)
    return _TOKEN.sub(_REDACTED, text)


def log_excerpt(directory: Path, at: datetime, minutes: int = 2) -> str:
    """The log's lines from that many minutes before a moment to that many after it."""
    start, end = at - timedelta(minutes=minutes), at + timedelta(minutes=minutes)
    found: list[str] = []
    for file in sorted(directory.glob("gitkeeper.log*"), reverse=True):  # The oldest first.
        try:
            if file.stat().st_mtime < start.timestamp():
                continue
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:  # The log started a new file at this moment.
            continue
        inside = False
        for line in lines:
            if stamp := _LINE_TIME.match(line):  # A line without a time goes with the one above.
                inside = start <= datetime.fromisoformat(stamp[0]) <= end
            if inside:
                found.append(line)
    return "\n".join(found)


class ProblemRecorder:
    """Saves each failure as a problem in plain words, for the thread that owns the store."""

    def __init__(self, store: RelayStore, text: Callable[[str], str] = str) -> None:
        self._store, self._text = store, text

    def title(
        self, error: BaseException | None = None, reason: str = "", repository: str = ""
    ) -> str:
        return self._word(explain(classify(error, reason)), repository)

    def _word(self, explanation, repository: str) -> str:
        return self._text(explanation.title_key).replace("{repository}", repository)

    def record(
        self,
        source: str,
        error: BaseException | None = None,
        reason: str = "",
        *,
        repository: str = "",
        number: int = 0,
        run_id: str = "",
        severity: str,
        code: str = "",
        otherwise: str = "unknown",
        since: datetime | None = None,
    ) -> int:
        """Return the problem's id, or 0 when it could not be saved.

        A code replaces the one the error or reason gives; otherwise is for when they give none.
        With since, the problem names the newest run of this PR or issue from then on.
        """
        code = code or classify(error, reason)
        code = otherwise if code == "unknown" else code
        summary = self._word(explain(code), repository)
        detail = redact("".join(traceback.format_exception(error)) if error else reason)
        if isinstance(error, QueueError) and error.cause:
            detail = f"{detail.rstrip()}\nCause: {error.cause}"
        level = logging.WARNING if severity == "warning" else logging.ERROR
        _log.log(level, "%s: %s", source, summary)
        try:
            if since is not None:
                run_id = self._store.last_run_id(repository, number, since)
            return self._store.record_problem(
                source,
                severity,
                code,
                summary,
                detail,
                repository=repository,
                number=number,
                run_id=run_id,
                at=datetime.now(timezone.utc),
            )
        except sqlite3.Error:
            _log.exception("Could not save a problem")
            return 0

    def resolve(self, *codes: str, repository: str = "", number: int = 0) -> None:
        now = datetime.now(timezone.utc)
        try:
            for code in codes:
                self._store.resolve_problems(code, repository, number, now)
        except sqlite3.Error:
            _log.exception("Could not resolve a problem")

    def settle(self, repository: str, number: int) -> None:
        """Close every open problem of a PR or issue: the work on it succeeded."""
        now = datetime.now(timezone.utc)
        try:
            for problem in self._store.problems(repository=repository, number=number):
                self._store.resolve_problem(problem.id, now)
        except sqlite3.Error:
            _log.exception("Could not resolve a problem")

    def sync_blocks(self) -> None:
        """Keep one open problem for each PR that its checks or reviews block, and no other."""
        try:
            blocked = {
                (pr.repository, pr.number, classify(reason=pr.blocked_reason or "")): pr
                for pr in self._store.list_active()
                if pr.phase is Phase.blocked
            }
            known = {
                (p.repository, p.number, p.code): p.detail for p in self._store.problems(limit=-1)
            }
        except sqlite3.Error:
            _log.exception("Could not read the blocked pull requests")
            return
        for repository, number, code in known.keys() - blocked.keys():
            if code in RELAY_BLOCKS:
                self.resolve(code, repository=repository, number=number)
        for key, pr in blocked.items():
            repository, number, code = key
            # The same block can get another reason, such as other checks that never ran.
            if code in RELAY_BLOCKS and known.get(key) != redact(pr.blocked_reason):
                self.record(
                    "review",
                    reason=pr.blocked_reason,
                    repository=repository,
                    number=number,
                    severity="stopped",
                )


class _Redact(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact(record.getMessage()), None
        if record.exc_info:
            # The formatter prints exc_text as it is when it is already set.
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        if record.stack_info:
            record.stack_info = redact(record.stack_info)
        return True


class _Line(logging.Formatter):
    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        return datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="seconds")

    def formatMessage(self, record: logging.LogRecord) -> str:
        name = record.name.rpartition(".")[2]
        return f"{record.asctime} {record.levelname} {name} {record.message}"

    def usesTime(self) -> bool:
        return True


def setup_logging(directory: Path, secrets: Iterable[str] = ()) -> RotatingFileHandler:
    """Write GitKeeper's log, and every uncaught error, to a file in the directory."""
    for secret in secrets:
        add_secret(secret)
    directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        directory / "gitkeeper.log", maxBytes=_MAX_BYTES, backupCount=_BACKUPS, encoding="utf-8"
    )
    handler.addFilter(_Redact())
    handler.setFormatter(_Line())
    logger = logging.getLogger("gitkeeper")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    _log_uncaught_errors()
    return handler


def _log_uncaught_errors() -> None:
    app_hook, thread_hook = sys.excepthook, threading.excepthook

    def in_app(kind, error, trace) -> None:
        if issubclass(kind, Exception):
            _log.error("Uncaught error in the app", exc_info=(kind, error, trace))
        app_hook(kind, error, trace)

    def in_thread(args) -> None:
        if issubclass(args.exc_type, Exception):
            name = args.thread.name if args.thread else "a thread"
            info = (args.exc_type, args.exc_value, args.exc_traceback)
            _log.error("Uncaught error in %s", name, exc_info=info)
        thread_hook(args)

    sys.excepthook, threading.excepthook = in_app, in_thread
