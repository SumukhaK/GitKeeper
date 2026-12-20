"""Reviews page state: pull request cards, their actions and the autopilot status."""

import sqlite3
import threading
from datetime import datetime, timezone
from functools import wraps

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder, state
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.verdict import VerdictError

_ACTIONS = {
    state.Phase.ci_failed: ["ci_fix_prompt"],
    state.Phase.review_needed: ["review_packet"],
    state.Phase.awaiting_verdict: ["review_packet", "submit_verdict", "re_review"],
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


def _error_text(error: Exception) -> str:
    """Show reasons the owner can act on; hide internal failures behind one line."""
    if isinstance(error, (QueueError, VerdictError)):
        return str(error)
    return "The request could not be completed."


def _safe(method):
    @wraps(method)
    def call(self, *args):
        self._error = ""
        result = None
        try:
            result = method(self, *args)
        except (QueueError, VerdictError, ValueError, KeyError, sqlite3.Error) as error:
            self._error = _error_text(error)
        self.changed.emit()
        return result if result is not None else method.__annotations__["return"]()

    return call


class ReviewsViewModel(QObject):
    changed = Signal()
    busyChanged = Signal()
    autopilot_status_posted = Signal(str)
    actionCompleted = Signal(str, str, int, str)
    _items_loaded = Signal(object)

    def __init__(
        self,
        github,
        store,
        templates,
        required_checks,
        *,
        autopilot_enabled=False,
        review_status=(),
        refresh_async=False,
        actions_async=False,
        translator=None,
    ) -> None:
        super().__init__()
        self._review_status = frozenset(review_status)
        self._actions = RelayActions(
            github, store, templates, required_checks, review_status=self._review_status
        )
        self._github = self._actions.github
        self._store = self._actions.store
        self._templates = templates
        self._required_checks = required_checks
        self._items = []
        self._error = ""
        self._autopilot_enabled = autopilot_enabled
        self._autopilot_status = "autopilot starting" if autopilot_enabled else "autopilot off"
        self._resting = ""
        self._paused = False
        self._focus_pr = ""
        self._focus_notice = ""
        self._translator = translator
        self._refresh_async = refresh_async
        self._refresh_loading = False
        self._refresh_thread = None
        self._actions_async = actions_async
        self._action_thread = None
        self._busy = {}
        self._merged = set()
        self._items_loaded.connect(self._apply_items)
        if translator is not None:
            translator.changed.connect(self.changed.emit)
        self.autopilot_status_posted.connect(self._show_autopilot_status)

    items = Property("QVariantList", lambda self: self._items, notify=changed)
    review_waiting = Property(
        bool,
        lambda self: any("review_packet" in i["allowed_actions"] for i in self._items),
        notify=changed,
    )
    # Pull requests with an action in flight: "owner/repo#number" -> action. Its own signal,
    # because changed rebuilds the cards and would clear a half-typed verdict.
    busyActions = Property("QVariantMap", lambda self: dict(self._busy), notify=busyChanged)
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
        if self._refresh_loading:
            return False
        if not self._refresh_async:
            return self._apply_items(self._build_items(self._store))
        self._refresh_loading = True
        self._refresh_thread = threading.Thread(
            target=self._refresh_worker,
            name="gitkeeper-reviews-refresh",
            daemon=True,
        )
        self._refresh_thread.start()
        return True

    def _refresh_worker(self) -> None:
        store = None
        try:
            store = RelayStore(self._store.path)
            data = self._build_items(store)
        except (sqlite3.Error, QueueError, OSError) as error:
            data = {"error": str(error)}
        finally:
            if store is not None:
                store.close()
        self._items_loaded.emit(data)

    def _build_items(self, store) -> dict:
        items = [
            {
                "repository": record.repository,
                "pr_number": record.number,
                "title": record.title
                or self._github.get_pr_details(record.repository, record.number).title,
                "phase": record.phase.value,
                "blocked_reason": record.blocked_reason or "",
                "review_rounds": record.review_rounds,
                "ci_attempts": record.ci_attempts,
                "allowed_actions": list(_ACTIONS.get(record.phase, ())),
                "head_sha": record.head_sha,
                "reviewed_sha": record.reviewed_sha,
                "worker_prompt": (
                    store.get_prompt(record.repository, record.number) or ""
                    if record.phase in (state.Phase.changes_requested, state.Phase.ci_failed)
                    else ""
                ),
                "last_model": store.last_model(record.repository, record.number).split("/", 1)[-1],
            }
            for record in store.list_active()
        ]
        focus = store.focus_pr()
        focus_pr = "" if focus is None else f"{focus[0]}#{focus[1]}"
        focus_notice = ""
        if focus is not None and not any(
            f"{i['repository']}#{i['pr_number']}" == focus_pr for i in items
        ):
            store.clear_focus_pr()
            focus_notice = f"Focused PR {focus_pr} is no longer open; focus cleared."
            focus_pr = ""
        items.sort(key=lambda i: f"{i['repository']}#{i['pr_number']}" != focus_pr)
        paused, resting_text = self._paused, self._resting
        if self._autopilot_enabled:
            paused = ladder.is_paused(store)
            resting = store.resting_models(datetime.now(timezone.utc))
            resting_text = ", ".join(
                f"{model.split('/', 1)[-1]} until {until.astimezone():%H:%M}"
                for model, until in sorted(resting.items())
            )
        return {
            "items": items,
            "focus_pr": focus_pr,
            "focus_notice": focus_notice,
            "paused": paused,
            "resting": resting_text,
        }

    def _apply_items(self, data: dict) -> bool:
        self._refresh_loading = False
        self._refresh_thread = None
        if "error" in data:
            self._error = data["error"]
            self.changed.emit()
            return False
        self._items = data["items"]
        self._focus_pr = data["focus_pr"]
        self._focus_notice = data["focus_notice"]
        self._paused = data["paused"]
        self._resting = data["resting"]
        self.changed.emit()
        listed = {f"{item['repository']}#{item['pr_number']}" for item in self._items}
        for key in self._merged - listed:
            self._busy.pop(key, None)
            self._merged.discard(key)
            self.busyChanged.emit()
        return True

    def _call_action(self, work):
        try:
            return work(), ""
        except (QueueError, VerdictError, ValueError, KeyError, sqlite3.Error) as error:
            return None, _error_text(error)

    def _busy_worker(self, key, *args):
        try:
            self._action_worker(*args)
        finally:
            if key not in self._merged:
                self._busy.pop(key, None)
                self.busyChanged.emit()

    def _action_worker(self, action, repository, pr_number, method, args):
        store = None
        try:
            store = RelayStore(self._store.path)
            actions = RelayActions(
                self._github,
                store,
                self._templates,
                self._required_checks,
                review_status=self._review_status,
            )
            result, error = self._call_action(lambda: getattr(actions, method)(*args))
        except (sqlite3.Error, OSError) as failure:
            result, error = None, str(failure)
        finally:
            if store is not None:
                store.close()
        self._finish_action(action, repository, pr_number, result, error)

    def _run_action(self, action, repository, pr_number, method, args, default):
        if not self._actions_async:
            result, error = self._call_action(lambda: getattr(self._actions, method)(*args))
            self._finish_action(action, repository, pr_number, result, error)
            return default if error else result
        key = f"{repository}#{pr_number}"
        if key in self._busy:
            return default
        self._busy[key] = action
        self.busyChanged.emit()
        self._action_thread = threading.Thread(
            target=self._busy_worker,
            args=(key, action, repository, pr_number, method, args),
            name=f"gitkeeper-review-{action}",
            daemon=True,
        )
        self._action_thread.start()
        return default

    def _finish_action(self, action, repository, pr_number, result, error):
        self._action_thread = None
        self._error = error
        if action == "merge" and not error:
            # The card stays disabled until a refresh takes it off the list.
            self._merged.add(f"{repository}#{pr_number}")
            if isinstance(result, str) and result:
                self.autopilot_status_posted.emit(result)
        self.changed.emit()
        text = result if isinstance(result, str) else "1" if result else ""
        self.actionCompleted.emit(action, repository, pr_number, text)

    @Slot(str, int, result=str)
    def review_packet(self, repository: str, pr_number: int) -> str:
        return self._run_action(
            "review_packet", repository, pr_number, "review_packet", (repository, pr_number), ""
        )

    @Slot(str, int, str, result=str)
    def submit_verdict(self, repository: str, pr_number: int, text: str) -> str:
        # The verdict is for the head shown when the packet was copied; a newer head is refused.
        shown = next(
            (
                item["head_sha"]
                for item in self._items
                if item["repository"] == repository and item["pr_number"] == pr_number
            ),
            None,
        )
        return self._run_action(
            "submit_verdict",
            repository,
            pr_number,
            "submit_verdict",
            (repository, pr_number, text, shown),
            "",
        )

    @Slot(str, int, result=str)
    def ci_fix_prompt(self, repository: str, pr_number: int) -> str:
        return self._run_action(
            "ci_fix_prompt", repository, pr_number, "ci_fix_prompt", (repository, pr_number), ""
        )

    @Slot(str, int, result=bool)
    def merge(self, repository: str, pr_number: int) -> bool:
        result = self._run_action(
            "merge", repository, pr_number, "merge", (repository, pr_number), False
        )
        return bool(result)

    @Slot(str, int, result=bool)
    def reset(self, repository: str, pr_number: int) -> bool:
        return self._run_action(
            "reset", repository, pr_number, "reset", (repository, pr_number), False
        )

    @Slot(str, int, result=bool)
    def re_review(self, repository: str, pr_number: int) -> bool:
        return self._run_action(
            "re_review", repository, pr_number, "re_review", (repository, pr_number), False
        )
