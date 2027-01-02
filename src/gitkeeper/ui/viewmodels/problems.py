"""The problems the window can show: count them, open one, act on it, mark it solved."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay.diagnostics import log_excerpt, logs_dir, redact
from gitkeeper.relay.explain import explain
from gitkeeper.relay.ladder import name_in
from gitkeeper.relay.opencode import INTERRUPTED
from gitkeeper.relay.run_archive import RunArchive, archive_for
from gitkeeper.relay.store import ModelRun, Problem, RelayStore
from gitkeeper.relay.update_check import UpdateChecker
from gitkeeper.ui.viewmodels.home import compact, dollars
from gitkeeper.ui.viewmodels.reviews import blocked_context, blocked_line

_log = logging.getLogger(__name__)
_MAX_ROWS = 200
_RESULTS = {"none": "ok", INTERRUPTED: "stopped"}


def _result(run: ModelRun, archive: RunArchive) -> str:
    """How a run ended; only its saved facts tell a timeout or a missing model apart."""
    if run.outcome in _RESULTS:
        return _RESULTS[run.outcome]
    try:
        saved = json.loads(archive.read(run.run_id, "meta.json") or "{}")
    except (ValueError, OSError):  # Cut off, as by a crash while it was written, or not readable.
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    if run.outcome == "limit":
        gone = "model not found" in str(saved.get("raw_error")).lower()
        return "not_found" if gone else "limit"
    return saved.get("outcome", "failed")


def _in_words(detail: str, text: Callable[[str], str]) -> str:
    """A saved block reason as a sentence; empty for any other detail."""
    context = blocked_context(detail.strip())
    known = text(context["blockedKey"]) != context["blockedKey"]
    return blocked_line(context, text) if known else ""


class ProblemsViewModel(QObject):
    changed = Signal()
    # What only the window can do.
    modelsWanted = Signal()
    linkWanted = Signal(str)
    _read = Signal(object)

    def __init__(
        self,
        store: RelayStore,
        translator,
        *,
        actions: Mapping[str, Callable[[str, int], object]] | None = None,
        reads_async: bool = False,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        logs: Path | None = None,
        ladders: Callable[[RelayStore], tuple] = lambda store: ((), ()),
    ) -> None:
        super().__init__()
        self._store, self._translator, self._now = store, translator, now
        self._actions = dict(actions or {})
        self._async, self._logs = reads_async, logs or logs_dir()
        self._open_count = 0
        self._problem: Problem | None = None
        self._models: list[str] = []
        self._ladders, self._lists = ladders, ((), ())
        self._reply: str | None = None
        self._log_text = ""
        self._tab = "error"
        self._listing = self._show_solved = False
        self._rows: list[Problem] = []
        self._runs: list[tuple[ModelRun, str]] = []
        self._opened_run: dict = {}
        self._waiting: list[Callable[[RelayStore], dict]] = []
        self.thread: threading.Thread | None = None
        self._read.connect(self._apply)
        translator.changed.connect(self.changed)

    openCount = Property(int, lambda self: self._open_count, notify=changed)

    @Property(str, notify=changed)
    def output(self) -> str:
        """What the model answered in the problem's run."""
        if self._problem is None:
            return ""
        return self._translator.text("details.notKept") if self._reply is None else self._reply

    @Property(str, notify=changed)
    def logExcerpt(self) -> str:
        return self._log_text if self._problem else ""

    @Property(str, notify=changed)
    def tab(self) -> str:
        return self._tab

    @tab.setter
    def tab(self, tab: str) -> None:
        self._tab = tab
        self.changed.emit()

    @Property("QVariantMap", notify=changed)
    def current(self) -> dict:
        """The open problem in the owner's language; empty when none is open."""
        problem = self._problem
        if problem is None:
            return {}
        text, explanation = self._translator.text, explain(problem.code)
        words = _in_words(problem.detail, text)
        return {
            "id": problem.id,
            "title": text(explanation.title_key).replace("{repository}", problem.repository),
            "step": text(explanation.step_key),
            "action": explanation.action,
            "source": problem.source,
            "severity": problem.severity,
            "time": self._time(problem.last_at),
            "repository": problem.repository,
            "number": problem.number,
            "models": ", ".join(
                self._name(model, problem.source, self._models) for model in self._models
            ),
            "count": problem.count,
            "detail": words or problem.detail,
            "cause": words or problem.detail.strip().rpartition("\n")[2],
            "runId": problem.run_id,
        }

    @Property(bool, notify=changed)
    def listing(self) -> bool:
        """True while a page shows the lists; only then are they read."""
        return self._listing

    @listing.setter
    def listing(self, listing: bool) -> None:
        self._listing = listing
        self.refresh()

    @Property(bool, notify=changed)
    def showSolved(self) -> bool:
        return self._show_solved

    @showSolved.setter
    def showSolved(self, solved: bool) -> None:
        self._show_solved = solved
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def problems(self) -> list[dict]:
        """The open problems, or the solved ones, newest first."""
        rows = [row for row in self._rows if bool(row.resolved_at) == self._show_solved]
        return [self._row(problem) for problem in rows[:_MAX_ROWS]]

    def _row(self, problem: Problem) -> dict:
        text, place, seen = self._translator.text, "", ""
        if problem.repository:
            place = problem.repository.rsplit("/", 1)[-1]
            if problem.number:
                place += f" #{problem.number}"
        if problem.count > 1:
            seen = text("details.seen").replace("{n}", str(problem.count))
        word = problem.severity
        if word == "stopped":
            word = problem.source if problem.source in ("build", "review", "fix") else "app"
        return {
            "id": problem.id,
            "severity": problem.severity,
            "word": text(f"details.severity.{word}"),
            "sentence": text(explain(problem.code).title_key).replace(
                "{repository}", problem.repository
            ),
            "meta": " · ".join(filter(None, (place, self._time(problem.last_at), seen))),
        }

    def _name(self, model: str, kind: str, shown: Sequence[str]) -> str:
        """Told apart from the models beside it and from those in the list that it came from."""
        return name_in(model, (*shown, *self._lists[kind != "review"]))

    @Property("QVariantList", notify=changed)
    def runs(self) -> list[dict]:
        """The newest model runs; result is ok, limit, timeout, failed or stopped."""
        unknown = self._translator.text("runs.unknown")
        shown = [run.model for run, _ in self._runs]
        return [
            {
                "id": run.id,
                "runId": run.run_id,
                "time": self._time(run.at),
                "kind": run.kind,
                "task": f"#{run.number}",
                "model": self._name(run.model, run.kind, shown),
                "result": result,
                "tokens": compact(run.tokens) if run.tokens else unknown,
                "cost": unknown if run.cost is None else dollars(run.cost),
            }
            for run, result in self._runs
        ]

    @Property("QVariantMap", notify=changed)
    def openedRun(self) -> dict:
        """The reply and OpenCode's log of the run that openRun read last."""
        not_kept = self._translator.text("runs.notKept")
        return {key: not_kept if text is None else text for key, text in self._opened_run.items()}

    @Slot(str)
    def openRun(self, run_id: str) -> None:
        def read(store: RelayStore) -> dict:
            archive = archive_for(store)
            reply, log = (archive.read(run_id, name) for name in ("reply.md", "opencode.log"))
            return {"opened_run": {"runId": run_id, "reply": reply, "log": log}}

        self._start(read)

    def _time(self, stored: str) -> str:
        at, today = datetime.fromisoformat(stored).astimezone(), self._now().astimezone().date()
        day = self._translator.text("usage.today") if at.date() == today else f"{at:%Y-%m-%d}"
        return f"{day} {at:%H:%M}"

    @Slot()
    def refresh(self) -> None:
        self._start(self._count)

    @Slot(int)
    def open(self, problem_id: int) -> None:
        """Open one problem, or the newest open one for 0."""

        def read(store: RelayStore) -> dict:
            newest = store.problems(limit=1) or [None]
            problem = store.problem(problem_id) if problem_id else newest[0]
            if problem is None:
                return {"problem": None, **self._count(store)}
            return {
                "problem": problem,
                "models": store.models_of(problem),
                "reply": archive_for(store).read(problem.run_id, "reply.md"),
                "log": log_excerpt(self._logs, datetime.fromisoformat(problem.last_at)),
                **self._count(store),
            }

        self._tab = "error"
        self._start(read)

    @Slot()
    def close(self) -> None:
        self._problem = None
        self.changed.emit()

    @Slot()
    def solve(self) -> None:
        problem = self._problem
        if problem is None:
            return

        def solved(store: RelayStore) -> dict:
            store.resolve_problem(problem.id, self._now())
            return {"problem": None, **self._count(store)}

        self._start(solved)

    @Slot()
    def runAction(self) -> None:
        """Do the one thing the open problem's next step names."""
        problem = self._problem
        action = explain(problem.code).action if problem else "none"
        if action in self._actions:
            self._actions[action](problem.repository, problem.number)
        elif action == "open_models":
            self.modelsWanted.emit()
        elif action == "open_logs":
            self.openLogs()
        elif action == "open_pr":
            self.linkWanted.emit(self._link(problem))

    @Slot()
    def openLogs(self) -> None:
        self.linkWanted.emit(QUrl.fromLocalFile(str(self._logs)).toString())

    @staticmethod
    def _link(problem: Problem) -> str:
        page = "issues" if problem.source == "build" else "pull"
        return f"https://github.com/{problem.repository}/{page}/{problem.number}"

    @Slot()
    def copyReport(self) -> None:
        """Put the problem on the clipboard as Markdown, without the model's reply."""
        problem = self._problem
        if problem is None:
            return
        facts = [f"`{problem.code}`", problem.last_at, f"GitKeeper {UpdateChecker().version}"]
        if problem.repository:
            facts.append(self._link(problem))
        log = "\n".join(self._log_text.splitlines()[-40:])
        report = f"## {self.current['title']}\n\n" + "\n".join(f"- {fact}" for fact in facts)
        for name, text in (("Error", problem.detail), ("Log", log)):
            report += f"\n\n### {name}\n\n````text\n{text.strip()}\n````"
        QGuiApplication.clipboard().setText(redact(report) + "\n")

    def _count(self, store: RelayStore) -> dict:
        found: dict = {"count": store.open_problem_count(), "lists": self._ladders(store)}
        if self._listing:
            archive = archive_for(store)
            found["rows"] = store.problems(open_only=False, limit=-1)
            found["runs"] = [(run, _result(run, archive)) for run in store.model_runs(_MAX_ROWS)]
        return found

    def _start(self, read: Callable[[RelayStore], dict]) -> None:
        """Run one request after the other, each with its own store on a worker thread."""
        if not self._async:
            self._apply(self._ask(read, nullcontext(self._store)))
        elif self.thread is None:
            self.thread = threading.Thread(
                target=self._work, args=(read,), name="gitkeeper-problems", daemon=True
            )
            self.thread.start()
        elif read not in self._waiting:
            self._waiting.append(read)

    def _work(self, read: Callable[[RelayStore], dict]) -> None:
        found: dict = {}
        try:
            found = self._ask(read)
        finally:  # Whatever went wrong, the next request must be able to start.
            self._read.emit(found)

    def _ask(self, read: Callable[[RelayStore], dict], opened=None) -> dict:
        """What a request found; nothing when it failed, so that the last answer stays."""
        try:
            with opened or closing(RelayStore(self._store.path)) as store:
                return read(store)
        except (sqlite3.Error, QueueError, OSError):
            _log.exception("Could not read the problems")
            return {}

    def _apply(self, data: dict) -> None:
        self.thread = None
        self._open_count = data.get("count", self._open_count)
        self._problem = data.get("problem", self._problem)
        self._models = data.get("models", self._models)
        self._reply = data.get("reply", self._reply)
        self._log_text = data.get("log", self._log_text)
        self._lists = data.get("lists", self._lists)
        self._rows = data.get("rows", self._rows)
        self._runs = data.get("runs", self._runs)
        self._opened_run = data.get("opened_run", self._opened_run)
        self.changed.emit()
        if self._waiting:
            self._start(self._waiting.pop(0))
