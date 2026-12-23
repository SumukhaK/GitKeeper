"""The problems the window can show: count them, open one, act on it, mark it solved."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import datetime, timezone

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay.diagnostics import logs_dir
from gitkeeper.relay.explain import explain
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.store import Problem, RelayStore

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
    ) -> None:
        super().__init__()
        self._store, self._translator, self._now = store, translator, now
        self._actions = dict(actions or {})
        self._async = reads_async
        self._open_count = 0
        self._problem: Problem | None = None
        self._models: list[str] = []
        self._waiting: list[Callable[[RelayStore], dict]] = []
        self.thread: threading.Thread | None = None
        self._read.connect(self._apply)
        translator.changed.connect(self.changed)

    openCount = Property(int, lambda self: self._open_count, notify=changed)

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
            models = store.models_of(problem) if problem else []
            return {"problem": problem, "models": models, **self._count(store)}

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
            self.linkWanted.emit(QUrl.fromLocalFile(str(logs_dir())).toString())
        elif action == "open_pr":
            page = "issues" if problem.source == "build" else "pull"
            self.linkWanted.emit(f"https://github.com/{problem.repository}/{page}/{problem.number}")

    @staticmethod
    def _count(store: RelayStore) -> dict:
        return {"count": store.open_problem_count()}

    def _start(self, read: Callable[[RelayStore], dict]) -> None:
        """Run one request after the other, each with its own store on a worker thread."""
        if not self._async:
            self._apply(read(self._store))
        elif self.thread is None:
            self.thread = threading.Thread(
                target=self._work, args=(read,), name="gitkeeper-problems", daemon=True
            )
            self.thread.start()
        elif read not in self._waiting:
            self._waiting.append(read)

    def _work(self, read: Callable[[RelayStore], dict]) -> None:
        data = {}
        try:
            with closing(RelayStore(self._store.path)) as store:
                data = read(store)
        except (sqlite3.Error, QueueError, OSError):
            _log.exception("Could not read the problems")
        self._read.emit(data)

    def _apply(self, data: dict) -> None:
        self.thread = None
        self._open_count = data.get("count", self._open_count)
        self._problem = data.get("problem", self._problem)
        self._models = data.get("models", self._models)
        self.changed.emit()
        if self._waiting:
            self._start(self._waiting.pop(0))
