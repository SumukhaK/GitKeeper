"""Everything the Queue page draws: the tasks of every repository in the owner's order."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass, field

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError, StorageUnavailable
from gitkeeper.relay import queue_order
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import QueueState, TaskKey, merge
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import all_candidates, blockers
from gitkeeper.ui.viewmodels.role_cards import seal

_HUES = 4
_STORAGE = ""  # the errors entry that belongs to this computer, not to a repository


@dataclass
class _Loaded:
    """One look at GitHub and at the saved order, which is None when it can't be read."""

    tasks: list[TaskCandidate]
    errors: dict[str, str]
    unreadable: frozenset[str]
    state: QueueState | None = None
    blocked_by: dict[TaskKey, tuple[int, ...]] = field(default_factory=dict)


def _name(repository: str) -> str:
    return repository.rsplit("/", 1)[-1]


class QueueViewModel(QObject):
    changed = Signal()
    _loaded = Signal(object)

    def __init__(
        self,
        repositories: Sequence[str],
        github,
        open_store: Callable[[], RelayStore],
        run_async: bool = True,
    ) -> None:
        super().__init__()
        self._repositories, self._github = tuple(repositories), github
        self._open_store = open_store  # sqlite connections stay on their own thread
        self._run_async = run_async
        self._state = QueueState()
        self._tasks: dict[TaskKey, TaskCandidate] = {}
        self._blocked_by: dict[TaskKey, tuple[int, ...]] = {}
        self._stale: frozenset[str] = frozenset()
        self._errors: dict[str, str] = {}
        self._loading = False
        self._loaded.connect(self._apply)

    rows = Property("QVariantList", lambda self: self._rows(), notify=changed)
    count = Property(int, lambda self: len(self._order()), notify=changed)
    mode = Property(str, lambda self: self._state.mode, notify=changed)
    groups = Property("QVariantList", lambda self: self._groups(), notify=changed)
    loading = Property(bool, lambda self: self._loading, notify=changed)
    errors = Property(
        "QVariantList",
        lambda self: [{"repository": r, "message": m} for r, m in self._errors.items()],
        notify=changed,
    )

    @Slot()
    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.changed.emit()
        if self._run_async:
            threading.Thread(
                target=lambda: self._loaded.emit(self._load()),
                name="gitkeeper-queue-load",
                daemon=True,
            ).start()
        else:
            self._apply(self._load())

    def _load(self) -> _Loaded:
        tasks, errors = all_candidates(self._repositories, self._github)
        loaded = _Loaded(tasks, errors, frozenset(errors))
        try:
            with closing(self._open_store()) as store:
                loaded.state = store.update_queue(
                    lambda saved: merge(saved, tasks, self._repositories, loaded.unreadable)[0]
                )
        except (sqlite3.Error, StorageUnavailable):
            errors[_STORAGE] = str(StorageUnavailable())
        for task in tasks:
            try:
                loaded.blocked_by[task.repository, task.number] = blockers(task, self._github)
            except QueueError as error:
                errors[task.repository] = str(error)
        return loaded

    def _apply(self, loaded: _Loaded) -> None:
        kept = {key: task for key, task in self._tasks.items() if key[0] in loaded.unreadable}
        self._tasks = kept | {(task.repository, task.number): task for task in loaded.tasks}
        self._blocked_by |= loaded.blocked_by
        self._stale, self._errors = loaded.unreadable, loaded.errors
        # Without the saved order, the one on screen takes in what GitHub said.
        self._state = (
            loaded.state or merge(self._state, loaded.tasks, self._repositories, self._stale)[0]
        )
        self._loading = False
        self.changed.emit()

    def _order(self) -> list[TaskKey]:
        return [key for key in queue_order.effective_order(self._state) if key in self._tasks]

    def _task_state(self, key: TaskKey) -> str:
        if key[0] in self._stale:
            return "stale"
        task = self._tasks[key]
        unsure = task.open_blockers or not task.blockers_known
        return "blocked" if self._blocked_by.get(key, unsure) else "ready"

    def _rows(self) -> list[dict]:
        rows, has_next = [], False
        for position, key in enumerate(self._order(), 1):
            state = self._task_state(key)
            if state == "ready" and not has_next:
                state, has_next = "next", True
            rows.append(self._row(key, position, state))
        return rows

    def _names(self, repository: str) -> dict:
        hue = self._repositories.index(repository) % _HUES
        return {
            "repository": repository,
            "name": _name(repository),
            "seal": seal(repository),
            "hue": hue,
        }

    def _row(self, key: TaskKey, position: int, state: str) -> dict:
        (repository, number), task = key, self._tasks[key]
        return self._names(repository) | {
            "key": f"{repository}#{number}",
            "number": number,
            "title": task.title,
            "meta": f"{_name(repository)} · #{number}",
            "position": position,
            "state": state,
            "blockedBy": list(self._blocked_by.get(key, ())),
        }

    def _groups(self) -> list[dict]:
        tasks = [repository for repository, _ in self._order()]
        return [
            self._names(repository) | {"count": tasks.count(repository)}
            for repository in self._state.group_order
        ]
