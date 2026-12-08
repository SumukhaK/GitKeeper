import sqlite3
from datetime import datetime, timezone
from functools import wraps

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder, state
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.verdict import VerdictError

_ACTIONS = {
    state.Phase.ci_failed: ["ci_fix_prompt"],
    state.Phase.review_needed: ["review_packet"],
    state.Phase.awaiting_verdict: ["review_packet", "submit_verdict"],
    state.Phase.ready_to_merge: ["merge"],
    state.Phase.blocked: ["reset"],
}


_STATUS_KEYS = {
    "autopilot off": "autopilot.off",
    "autopilot paused": "autopilot.paused",
    "autopilot stopped": "autopilot.stopped",
    "autopilot starting": "autopilot.starting",
    "idle: nothing to do": "autopilot.idle",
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
    autopilot_status_posted = Signal(str)

    def __init__(
        self,
        github,
        store,
        templates,
        required_checks,
        *,
        autopilot_enabled=False,
        translator=None,
    ) -> None:
        super().__init__()
        self._actions = RelayActions(github, store, templates, required_checks)
        self._github = self._actions.github
        self._store = self._actions.store
        self._items = []
        self._error = ""
        self._autopilot_enabled = autopilot_enabled
        self._autopilot_status = "autopilot starting" if autopilot_enabled else "autopilot off"
        self._resting = ""
        self._paused = False
        self._focus_pr = ""
        self._focus_notice = ""
        self._translator = translator
        if translator is not None:
            translator.changed.connect(self.changed.emit)
        self.autopilot_status_posted.connect(self._show_autopilot_status)

    items = Property("QVariantList", lambda self: self._items, notify=changed)
    review_waiting = Property(
        bool,
        lambda self: any("review_packet" in i["allowed_actions"] for i in self._items),
        notify=changed,
    )
    error_message = Property(str, lambda self: self._error, notify=changed)
    autopilotEnabled = Property(bool, lambda self: self._autopilot_enabled, notify=changed)

    @Property(str, notify=changed)
    def autopilotStatus(self) -> str:
        key = _STATUS_KEYS.get(self._autopilot_status)
        if key is None or self._translator is None:
            return self._autopilot_status
        return self._translator.text(key)

    autopilotPaused = Property(bool, lambda self: self._paused, notify=changed)
    restingModels = Property(str, lambda self: self._resting, notify=changed)
    focusPr = Property(str, lambda self: self._focus_pr, notify=changed)
    focusNotice = Property(str, lambda self: self._focus_notice, notify=changed)

    @Slot(str)
    def _show_autopilot_status(self, status: str) -> None:
        self._autopilot_status = status
        self.changed.emit()

    @_safe
    @Slot(bool, result=bool)
    def setAutopilotOn(self, enabled: bool) -> bool:
        self._autopilot_enabled = enabled
        self._paused = enabled and ladder.is_paused(self._store)
        return True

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
                "worker_prompt": (
                    self._store.get_prompt(record.repository, record.number) or ""
                    if record.phase in (state.Phase.changes_requested, state.Phase.ci_failed)
                    else ""
                ),
                "last_model": self._store.last_model(record.repository, record.number).split(
                    "/", 1
                )[-1],
            }
            for record in self._store.list_active()
        ]
        focus = self._store.focus_pr()
        self._focus_pr = "" if focus is None else f"{focus[0]}#{focus[1]}"
        self._focus_notice = ""
        if focus is not None and not any(
            f"{i['repository']}#{i['pr_number']}" == self._focus_pr for i in self._items
        ):
            self._store.clear_focus_pr()
            self._focus_notice = f"Focused PR {self._focus_pr} is no longer open; focus cleared."
            self._focus_pr = ""
        self._items.sort(key=lambda i: f"{i['repository']}#{i['pr_number']}" != self._focus_pr)
        if self._autopilot_enabled:
            self._paused = ladder.is_paused(self._store)
            resting = self._store.resting_models(datetime.now(timezone.utc))
            self._resting = ", ".join(
                f"{model.split('/', 1)[-1]} until {until.astimezone():%H:%M}"
                for model, until in sorted(resting.items())
            )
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
