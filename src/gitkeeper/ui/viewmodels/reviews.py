import sqlite3
from functools import wraps

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import state
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.verdict import VerdictError

_ACTIONS = {
    state.Phase.ci_failed: ["ci_fix_prompt"],
    state.Phase.review_needed: ["review_packet"],
    state.Phase.awaiting_verdict: ["review_packet", "submit_verdict"],
    state.Phase.ready_to_merge: ["merge"],
    state.Phase.blocked: ["reset"],
}


def _safe(method):
    @wraps(method)
    def call(self, *args):
        self._error = ""
        result = None
        try:
            result = method(self, *args)
        except QueueError as error:
            self._error = str(error)
        except (VerdictError, ValueError, KeyError, sqlite3.Error):
            self._error = "The request could not be completed."
        self.changed.emit()
        return result if result is not None else method.__annotations__["return"]()

    return call


class ReviewsViewModel(QObject):
    changed = Signal()

    def __init__(self, *args) -> None:
        super().__init__()
        if len(args) == 1 and isinstance(args[0], RelayActions):
            self._actions = args[0]
        elif len(args) == 3 and isinstance(args[2], RelayActions):
            self._actions = args[2]
        else:
            self._actions = RelayActions(*args)
        self._github = self._actions.github
        self._store = self._actions.store
        self._templates = self._actions.templates
        self._required_checks = self._actions.required_checks
        self._items = []
        self._error = ""

    items = Property("QVariantList", lambda self: self._items, notify=changed)
    review_waiting = Property(
        bool,
        lambda self: any("review_packet" in i["allowed_actions"] for i in self._items),
        notify=changed,
    )
    error_message = Property(str, lambda self: self._error, notify=changed)

    def _template(self, repository: str, name: str) -> str:
        return self._actions._template(repository, name)

    def _record(self, repository: str, number: int, *, remote: bool = False):
        return self._actions._record(repository, number, remote=remote)

    @_safe
    @Slot(result=bool)
    def refresh(self) -> bool:
        self._items = [
            {
                "repository": record.repository,
                "pr_number": record.number,
                "title": self._github.get_pr_details(record.repository, record.number).title,
                "phase": record.phase.value,
                "review_rounds": record.review_rounds,
                "ci_attempts": record.ci_attempts,
                "allowed_actions": list(_ACTIONS.get(record.phase, ())),
                "head_sha": record.head_sha,
                "reviewed_sha": record.reviewed_sha,
                "worker_prompt": self._store.get_prompt(record.repository, record.number) or "",
            }
            for record in self._store.list_active()
        ]
        return True

    @_safe
    @Slot(str, int, result=str)
    def review_packet(self, repository: str, pr_number: int) -> str:
        return self._actions.review_packet(repository, pr_number)

    @_safe
    @Slot(str, int, str, result=str)
    def submit_verdict(self, repository: str, pr_number: int, text: str) -> str:
        return self._actions.submit_verdict(repository, pr_number, text)

    @_safe
    @Slot(str, int, result=str)
    def ci_fix_prompt(self, repository: str, pr_number: int) -> str:
        return self._actions.ci_fix_prompt(repository, pr_number)

    @_safe
    @Slot(str, int, result=bool)
    def merge(self, repository: str, pr_number: int) -> bool:
        return self._actions.merge(repository, pr_number)

    @_safe
    @Slot(str, int, result=bool)
    def reset(self, repository: str, pr_number: int) -> bool:
        return self._actions.reset(repository, pr_number)

    @_safe
    @Slot(str, result=str)
    def next_task_prompt(self, repository: str) -> str:
        return self._actions.next_task_prompt(repository)
