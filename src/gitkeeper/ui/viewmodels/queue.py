"""Everything the Queue page draws: the tasks of every repository in the owner's order."""

from __future__ import annotations

import sqlite3
import threading
from collections import deque
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from gitkeeper.queue.errors import GitHubUnavailable, QueueError, StorageUnavailable
from gitkeeper.relay import queue_order
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState, TaskKey, merge
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import all_candidates, blockers
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.role_cards import seal

_HUES = 4
_UNDO_STEPS = 20
_STORAGE = ""  # the errors entry that belongs to this computer, not to a repository


@dataclass
class _Loaded:
    """One look at GitHub and at the saved order, which is None when it can't be read."""

    tasks: list[TaskCandidate]
    errors: dict[str, str]
    unreadable: frozenset[str]
    offline: bool = False  # nothing could be read, only because GitHub was out of reach
    state: QueueState | None = None
    unseen: set[TaskKey] = field(default_factory=set)


@dataclass
class _Details:
    """What the rows can wait for."""

    errors: dict[str, str] = field(default_factory=dict)
    blocked_by: dict[TaskKey, tuple[int, ...]] = field(default_factory=dict)
    parked: dict[str, list[dict]] = field(default_factory=dict)


def _key(key: str) -> TaskKey:
    repository, number = key.rsplit("#", 1)
    return repository, int(number)


def _name(repository: str) -> str:
    return repository.rsplit("/", 1)[-1]


class QueueViewModel(QObject):
    changed = Signal()
    _loaded = Signal(object, int)
    _detailed = Signal(object)
    _stored = Signal()
    _save_failed = Signal(str)
    _prompt_ready = Signal(str, str)

    def __init__(
        self,
        repositories: Sequence[str],
        github,
        open_store: Callable[[], RelayStore],
        translator: Translator | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        prompt: Callable[[TaskCandidate], str] = lambda task: "",
        run_async: bool = True,
    ) -> None:
        super().__init__()
        self._repositories, self._github = tuple(repositories), github
        self._open_store = open_store  # sqlite connections stay on their own thread
        self._translator = translator or Translator()
        self._now, self._prompt, self._run_async = now, prompt, run_async
        self._state, self._edits = QueueState(), 0
        self._tasks: dict[TaskKey, TaskCandidate] = {}
        self._blocked_by: dict[TaskKey, tuple[int, ...]] = {}
        self._parked: dict[str, list] = {}
        self._stale: frozenset[str] = frozenset()
        self._new: set[TaskKey] = set()
        self._seen: set[TaskKey] = set()  # since the start; a running load may not know it
        self._errors: dict[str, str] = {}
        self._hidden: set[str] = set()
        self._filter, self._loading, self._load_again = "", False, False
        self._building: TaskKey | None = None  # in the Now row, so not in the list
        self._build_ended = False
        self._undo: deque[QueueState] = deque(maxlen=_UNDO_STEPS)
        self._announcement = self._last_move = ""
        self._updated, self._offline, self._notice = "", False, ""
        self._saves: deque[Callable[[RelayStore], object]] = deque()
        self._saving = threading.Lock()
        self._loaded.connect(self._apply)
        self._detailed.connect(self._apply_details)
        self._stored.connect(self._show_saved)
        self._save_failed.connect(self._show_save_failure)
        self._prompt_ready.connect(self._copy_prompt)
        self._translator.changed.connect(self.changed.emit)

    rows = Property("QVariantList", lambda self: self._rows(), notify=changed)
    count = Property(int, lambda self: len(self._order()), notify=changed)
    mode = Property(str, lambda self: self._state.mode, notify=changed)
    groups = Property("QVariantList", lambda self: self._groups(), notify=changed)
    loading = Property(bool, lambda self: self._loading, notify=changed)
    parked = Property("QVariantList", lambda self: self._parked_rows(), notify=changed)
    waiting = Property(int, lambda self: self._can_start(), notify=changed)
    updated = Property(str, lambda self: self._updated, notify=changed)
    announcement = Property(str, lambda self: self._announcement, notify=changed)
    lastMove = Property(str, lambda self: self._last_move, notify=changed)
    notice = Property(str, lambda self: self._notice, notify=changed)
    offline = Property(bool, lambda self: self._offline, notify=changed)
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
        self._start(lambda: self._look(edits), "gitkeeper-queue-load")

    def _look(self, edits: int) -> None:
        """Show the tasks as soon as their order is known, and the slower details after them."""
        loaded = self._load()
        self._loaded.emit(loaded, edits)
        self._detailed.emit(self._load_details(loaded))

    @Slot(str)
    def setBuilding(self, key: str) -> None:
        """Leave the task being built out; after the build, until GitHub was read again."""
        self._build_ended = not key
        if key:
            self._building = _key(key)
            self.changed.emit()
        elif self._loading:  # that look may be from before the pull request
            self._load_again = True
        else:
            self.refresh()

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode in (MIXED, GROUPED) and mode != self._state.mode:
            # Undo takes back an order, not this choice.
            chosen = [replace(state, mode=mode) for state in self._undo]
            self._undo = deque(chosen, maxlen=_UNDO_STEPS)
            self._edit(replace(self._state, mode=mode))

    @Slot(str)
    def moveUp(self, key: str) -> None:
        self._move(key, self._place(key) - 1)

    @Slot(str)
    def moveDown(self, key: str) -> None:
        self._move(key, self._place(key) + 1)

    @Slot(str)
    def moveToTop(self, key: str) -> None:
        self._move(key, 0)

    @Slot(str)
    def moveToBottom(self, key: str) -> None:
        self._move(key, len(self._order()) - 1)

    @Slot(str, int)
    def moveTo(self, key: str, index: int) -> None:
        self._move(key, index)

    @Slot(str, int)
    def moveGroup(self, repository: str, index: int) -> None:
        groups = list(dict.fromkeys(name for name, _ in self._order()))
        there = groups[max(0, min(index, len(groups) - 1))]
        with_tasks = {name for name, _ in self._state.sequence}
        to_index = [name for name in self._state.group_order if name in with_tasks].index(there)
        if self._reorder(queue_order.move_group(self._state, repository, to_index)):
            groups = list(dict.fromkeys(name for name, _ in self._order()))
            self._say_moved(_name(repository), groups.index(repository) + 1, len(groups))

    @Slot(str)
    def arrange(self, how: str) -> None:
        if self._reorder(queue_order.arrange(self._state, how, self._tasks.values())):
            self._say(self._translator.text("queuePage.arranged"))

    @Slot()
    def undo(self) -> None:
        if self._undo:
            self._edit(queue_order.adopt(self._state, self._undo.pop()))
            self._say(self._translator.text("queuePage.undone"), "")

    @Slot(str)
    def toggleRepository(self, repository: str) -> None:
        self._hidden ^= {repository}
        self.changed.emit()

    @Slot(str)
    def setFilter(self, text: str) -> None:
        self._filter = text.strip().casefold()
        self.changed.emit()

    @Slot()
    def markSeen(self) -> None:
        """The owner has seen the queue: tasks shown until now are no longer new."""
        tasks, self._new, self._notice = list(self._tasks), set(), ""
        self._seen.update(tasks)
        self._save(lambda store: store.mark_seen(tasks))
        self.changed.emit()

    @Slot(str, int)
    def copyPrompt(self, repository: str, number: int) -> None:
        task = self._tasks[repository, number]
        self._start(lambda: self._prompt_ready.emit(*self._load_prompt(task)), "gitkeeper-prompt")

    def _load_prompt(self, task: TaskCandidate) -> tuple[str, str]:
        try:
            return self._prompt(task), ""
        except QueueError as error:
            return "", str(error)

    def _copy_prompt(self, prompt: str, error: str) -> None:
        if prompt:
            QGuiApplication.clipboard().setText(prompt)
        key = "queuePage.copied" if prompt else "queuePage.noPrompt"
        self._notice = error or self._translator.text(key)
        self.changed.emit()

    def _start(self, work: Callable[[], None], name: str) -> None:
        if self._run_async:
            threading.Thread(target=work, name=name, daemon=True).start()
        else:
            work()

    def _load(self) -> _Loaded:
        tasks, failures = all_candidates(self._repositories, self._github)
        errors = {repository: str(error) for repository, error in failures.items()}
        loaded = _Loaded(tasks, errors, frozenset(errors))
        offline = [name for name, e in failures.items() if isinstance(e, GitHubUnavailable)]
        loaded.offline = bool(offline) and len(offline) == len(self._repositories)
        try:
            with closing(self._open_store()) as store:
                loaded.state = store.update_queue(
                    lambda saved: merge(saved, tasks, self._repositories, loaded.unreadable)[0]
                )
                loaded.unseen = store.unseen_tasks()
        except (sqlite3.Error, StorageUnavailable):
            errors[_STORAGE] = str(StorageUnavailable())
        return loaded

    def _load_details(self, loaded: _Loaded) -> _Details:
        details = _Details()
        for repository in self._repositories:
            if repository not in loaded.unreadable:
                try:
                    self._load_details_of(repository, loaded.tasks, details)
                except QueueError as error:
                    details.errors[repository] = str(error)
        return details

    def _load_details_of(
        self, repository: str, tasks: list[TaskCandidate], details: _Details
    ) -> None:
        details.parked[repository] = [
            self._names(repository) | {"number": issue.number, "title": issue.title}
            for issue in self._github.parked_issues(repository)
        ]
        for task in tasks:
            if task.repository == repository:
                details.blocked_by[repository, task.number] = blockers(task, self._github)

    def _apply(self, loaded: _Loaded, edits: int) -> None:
        kept = {key: task for key, task in self._tasks.items() if key[0] in loaded.unreadable}
        self._tasks = kept | {(task.repository, task.number): task for task in loaded.tasks}
        for task in loaded.tasks:
            key = task.repository, task.number
            if task.blockers_known and not task.open_blockers:
                self._blocked_by[key] = ()
            elif not self._blocked_by.get(key):  # an older look's "none" may be wrong by now
                self._blocked_by.pop(key, None)
        self._stale, self._errors = loaded.unreadable, loaded.errors
        self._offline = loaded.offline
        if len(self._stale) < len(self._repositories):
            self._updated = self._now().astimezone().strftime("%H:%M")
        if loaded.state is not None and edits == self._edits:
            self._state = loaded.state
        else:  # the order on screen is newer than the one that was read
            self._state, _ = merge(self._state, loaded.tasks, self._repositories, self._stale)
        # In a queue that nobody has opened yet, "new" would mark every task.
        unseen = loaded.unseen - self._seen
        self._new = unseen if set(self._tasks) - unseen else set()
        if self._build_ended and not self._load_again:
            self._building = None
        self.changed.emit()

    def _apply_details(self, details: _Details) -> None:
        self._blocked_by |= details.blocked_by
        self._parked |= details.parked
        self._errors = self._errors | details.errors
        self._loading = False
        if self._load_again:
            self._load_again = False
            return self.refresh()
        self.changed.emit()

    def _place(self, key: str) -> int:
        order, key = self._order(), _key(key)
        return order.index(key) if key in order else -1

    def _move(self, name: str, index: int) -> None:
        """Move a task to the place of the task that is now at index of the list."""
        key, order = _key(name), self._order()
        if key not in order:  # a refresh took it off the list
            return
        there = order[max(0, min(index, len(order) - 1))]
        to_index = queue_order.effective_order(self._state).index(there)
        if self._reorder(queue_order.move(self._state, key, to_index)):
            task = f"{_name(key[0])} #{key[1]}"
            self._say_moved(task, self._place(name) + 1, len(order))

    def _reorder(self, state: QueueState) -> bool:
        if state == self._state:
            self._announcement = self._last_move = ""
            return False
        self._undo.append(self._state)
        self._edit(state)
        return True

    def _say_moved(self, what: str, position: int, total: int) -> None:
        place = {"task": what, "position": position, "total": total}
        self._say(
            self._translator.message("queuePage.movedTo", place),
            self._translator.message("queuePage.moved", place),
        )

    def _say(self, announcement: str, last_move: str | None = None) -> None:
        self._announcement = announcement
        self._last_move = announcement if last_move is None else last_move
        self.changed.emit()

    def _edit(self, state: QueueState) -> None:
        """Change the order on screen now, and the saved one in the background."""
        self._state, self._edits, self._notice = state, self._edits + 1, ""

        def save(store: RelayStore) -> None:
            store.update_queue(lambda saved: queue_order.adopt(saved, state))
            self._stored.emit()

        self._save(save)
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

    def _show_saved(self) -> None:
        self._notice = self._translator.text("queuePage.saved")
        self.changed.emit()

    def _show_save_failure(self, message: str) -> None:
        self._errors = self._errors | {_STORAGE: message}
        self.changed.emit()

    def _order(self) -> list[TaskKey]:
        order = queue_order.effective_order(self._state)
        return [key for key in order if key in self._tasks and key != self._building]

    def _task_state(self, key: TaskKey) -> str:
        if key[0] in self._stale:
            return "stale"
        task = self._tasks[key]
        if self._blocked_by.get(key, task.open_blockers or not task.blockers_known):
            return "blocked"
        return "new" if key in self._new else "ready"

    def _can_start(self) -> int:
        return sum(self._task_state(key) != "blocked" for key in self._order())

    def _rows(self) -> list[dict]:
        rows, has_next = [], False
        for position, key in enumerate(self._order(), 1):
            state = self._task_state(key)
            if state in ("new", "ready") and not has_next:
                state, has_next = "next", True
            if self._shown(key):
                rows.append(self._row(key, position, state))
        return rows

    def _shown(self, key: TaskKey) -> bool:
        repository, number = key
        text = f"{_name(repository)} #{number} {self._tasks[key].title}".casefold()
        return repository not in self._hidden and self._filter in text

    def _names(self, repository: str) -> dict:
        hue = self._repositories.index(repository) % _HUES
        return {
            "repository": repository,
            "name": _name(repository),
            "seal": seal(repository),
            "hue": hue,
        }

    def _parked_rows(self) -> list[dict]:
        return [row for name in self._repositories for row in self._parked.get(name, ())]

    def _row(self, key: TaskKey, position: int, state: str) -> dict:
        (repository, number), task = key, self._tasks[key]
        opened = self._opened(task.created_at)
        return self._names(repository) | {
            "key": f"{repository}#{number}",
            "number": number,
            "title": task.title,
            "meta": f"{_name(repository)} · #{number} · {opened}",
            "position": position,
            "state": state,
            "blockedBy": list(self._blocked_by.get(key, ())),
        }

    def _opened(self, created_at: str) -> str:
        opened = datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone()
        days = (self._now().astimezone().date() - opened.date()).days
        if days < 2:
            return self._translator.text(f"queue.opened{'Yesterday' if days == 1 else 'Today'}")
        return self._translator.message("queue.openedDays", {"n": days})

    def _groups(self) -> list[dict]:
        tasks = [repository for repository, _ in self._order()]
        return [
            self._names(repository)
            | {"count": tasks.count(repository), "shown": repository not in self._hidden}
            for repository in self._state.group_order
        ]
