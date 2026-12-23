"""The problems the window can show: count them, open one, act on it, mark it solved."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable, Mapping
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay.diagnostics import log_excerpt, logs_dir, redact
from gitkeeper.relay.explain import explain
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.run_archive import archive_for
from gitkeeper.relay.store import Problem, RelayStore
from gitkeeper.relay.update_check import UpdateChecker

_log = logging.getLogger(__name__)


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
    ) -> None:
        super().__init__()
        self._store, self._translator, self._now = store, translator, now
        self._actions = dict(actions or {})
        self._async, self._logs = reads_async, logs or logs_dir()
        self._open_count = 0
        self._problem: Problem | None = None
        self._models: list[str] = []
        self._reply: str | None = None
        self._log_text = ""
        self._tab = "error"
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
        return {
            "id": problem.id,
            "title": text(explanation.title_key),
            "step": text(explanation.step_key),
            "action": explanation.action,
            "source": problem.source,
            "severity": problem.severity,
            "time": self._time(problem.last_at),
            "repository": problem.repository,
            "number": problem.number,
            "models": ", ".join(short_name(model) for model in self._models),
            "count": problem.count,
            "detail": problem.detail,
            "runId": problem.run_id,
        }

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
                "reply": archive_for(store).reply(problem.run_id),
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
            self.linkWanted.emit(QUrl.fromLocalFile(str(self._logs)).toString())
        elif action == "open_pr":
            self.linkWanted.emit(self._link(problem))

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

    @staticmethod
    def _count(store: RelayStore) -> dict:
        return {"count": store.open_problem_count()}

    def _start(self, read: Callable[[RelayStore], dict]) -> None:
        """Run one request after the other, each with its own store on a worker thread."""
        if not self._async:
            self._apply(self._result(read, nullcontext(self._store)))
        elif self.thread is None:
            self.thread = threading.Thread(
                target=self._work, args=(read,), name="gitkeeper-problems", daemon=True
            )
            self.thread.start()
        elif read not in self._waiting:
            self._waiting.append(read)

    def _work(self, read: Callable[[RelayStore], dict]) -> None:
        self._read.emit(self._result(read))

    def _result(self, read: Callable[[RelayStore], dict], opened=None) -> dict:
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
        self.changed.emit()
        if self._waiting:
            self._start(self._waiting.pop(0))
