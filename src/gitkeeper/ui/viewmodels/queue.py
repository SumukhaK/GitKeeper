"""Everything the Queue page draws: the tasks of every repository in the owner's order."""

from __future__ import annotations

import sqlite3
import threading
from collections import deque
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError, StorageUnavailable
from gitkeeper.relay import queue_order
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState, TaskKey, merge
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
    _loaded = Signal(object, int)
    _save_failed = Signal(str)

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
        self._state, self._edits = QueueState(), 0
        self._tasks: dict[TaskKey, TaskCandidate] = {}
        self._blocked_by: dict[TaskKey, tuple[int, ...]] = {}
        self._stale: frozenset[str] = frozenset()
        self._errors: dict[str, str] = {}
        self._loading = False
        self._saves: deque[Callable[[RelayStore], object]] = deque()
        self._saving = threading.Lock()
        self._loaded.connect(self._apply)
        self._save_failed.connect(self._show_save_failure)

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
        self._loading, edits = True, self._edits
        self.changed.emit()
        self._start(lambda: self._loaded.emit(self._load(), edits), "gitkeeper-queue-load")

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode in (MIXED, GROUPED) and mode != self._state.mode:
            self._edit(lambda state: replace(state, mode=mode))

    def _start(self, work: Callable[[], None], name: str) -> None:
        if self._run_async:
            threading.Thread(target=work, name=name, daemon=True).start()
        else:
            work()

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

    def _apply(self, loaded: _Loaded, edits: int) -> None:
        kept = {key: task for key, task in self._tasks.items() if key[0] in loaded.unreadable}
        self._tasks = kept | {(task.repository, task.number): task for task in loaded.tasks}
        self._blocked_by |= loaded.blocked_by
        self._stale, self._errors = loaded.unreadable, loaded.errors
        if loaded.state is not None and edits == self._edits:
            self._state = loaded.state
        else:  # the order on screen is newer than the one that was read
            self._state, _ = merge(self._state, loaded.tasks, self._repositories, self._stale)
        self._loading = False
        self.changed.emit()

    def _edit(self, change: Callable[[QueueState], QueueState]) -> None:
        """Change the order on screen now, and the saved one in the background."""
        self._state, self._edits = change(self._state), self._edits + 1
        self._save(lambda store: store.update_queue(change))
        self.changed.emit()

    def _save(self, save: Callable[[RelayStore], object]) -> None:
        self._saves.append(save)
        self._start(self._run_saves, "gitkeeper-queue-save")

    def _run_saves(self) -> None:
        with self._saving:  # one at a time, in the order they were made
            try:
                with closing(self._open_store()) as store:
                    while self._saves:
                        self._saves.popleft()(store)
            except (sqlite3.Error, StorageUnavailable):
                self._save_failed.emit(str(StorageUnavailable()))

    def _show_save_failure(self, message: str) -> None:
        self._errors = self._errors | {_STORAGE: message}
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
