"""The Home landing view model: auth, start/stop and the activity log."""

from __future__ import annotations

import re
import sqlite3
from contextlib import suppress
from datetime import datetime

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder, model_catalog
from gitkeeper.relay.token import gh_token_provider

_MAX_ENTRIES = 200


def default_auth_check() -> str:
    """An empty string when GitHub and OpenCode Go are signed in, else the problem."""
    try:
        gh_token_provider()
        catalog = model_catalog.list_models()
    except (OSError, QueueError) as error:
        return str(error)
    return catalog.error


class HomeViewModel(QObject):
    changed = Signal()

    def __init__(self, store=None, auth_check=None, now=None) -> None:
        super().__init__()
        self._store = store
        self._auth_check = auth_check or default_auth_check
        self._now = now or datetime.now
        self._state, self._status, self._stage = "idle", "Idle", ""
        self._current_pr, self._queue = "", 0
        self._started_at, self._elapsed = None, "00:00"
        self._auth, self._auth_message = "unknown", "Auth not checked yet."
        self._entries: list[dict[str, str]] = []
        self._auto_follow = True

    state = Property(str, lambda self: self._state, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    stage = Property(str, lambda self: self._stage, notify=changed)
    currentPr = Property(str, lambda self: self._current_pr, notify=changed)
    queue = Property(int, lambda self: self._queue, notify=changed)
    elapsed = Property(str, lambda self: self._elapsed, notify=changed)
    activity = Property("QVariantList", lambda self: self._entries, notify=changed)
    autoFollow = Property(bool, lambda self: self._auto_follow, notify=changed)
    authStatus = Property(str, lambda self: self._auth, notify=changed)
    authMessage = Property(str, lambda self: self._auth_message, notify=changed)

    @Slot(str, str)
    def append(self, level: str, message: str) -> None:
        entry = {"time": self._now().strftime("%H:%M:%S"), "level": level, "message": message}
        self._entries = (self._entries + [entry])[-_MAX_ENTRIES:]
        self.changed.emit()

    @Slot(bool)
    def setAutoFollow(self, follow: bool) -> None:
        self._auto_follow = follow
        self.changed.emit()

    @Slot()
    def tick(self) -> None:
        if self._store is not None:
            with suppress(sqlite3.Error):
                self._queue = len(self._store.list_active())
        if self._started_at is not None:
            seconds = max(0, int((self._now() - self._started_at).total_seconds()))
            self._elapsed = f"{seconds // 60:02d}:{seconds % 60:02d}"
        self.changed.emit()

    def _sign_in(self) -> str:
        self._auth, self._auth_message = "checking", "Checking sign-in…"
        self.changed.emit()
        error = self._auth_check()
        if error:
            self._auth, self._auth_message = "signed_out", "Not signed in"
            self.append("ERROR", f"Auth failed: {error}")
        else:
            self._auth, self._auth_message = "signed_in", "Signed in"
        return error

    @Slot()
    def checkAuth(self) -> None:
        if not self._sign_in():
            self.append("OK", "GitHub and OpenCode Go are signed in.")
        self.changed.emit()

    @Slot()
    def start(self) -> None:
        self._state, self._status = "authenticating", "Authenticating"
        self._stage = "Checking sign-in"
        self.append("INFO", "Checking authentication…")
        if self._sign_in():
            self._state, self._status = "auth_needed", "Auth needed"
            self._stage = "Sign in to continue"
            return self.tick()
        if self._store is not None:
            ladder.set_paused(self._store, False)
        self._state, self._status, self._stage = "working", "Working", "Autopilot resumed"
        self._started_at, self._elapsed = self._now(), "00:00"
        self.append("OK", "Signed in; autopilot resumed.")
        self.tick()

    @Slot()
    def stop(self) -> None:
        if self._store is not None:
            ladder.set_paused(self._store, True)
        self._state, self._status, self._stage = "paused", "Paused", "Autopilot paused"
        self.append("INFO", "Autopilot paused.")
        self.tick()

    @Slot(str)
    def autopilotStatus(self, status: str) -> None:
        if not status:
            return
        lowered = status.lower()
        level = (
            "ERROR"
            if "error" in lowered
            else "OK"
            if any(word in lowered for word in ("merged", "approved", "cleared", "done"))
            else "INFO"
        )
        self._stage = status
        found = re.search(r"#(\d+)", status)
        self._current_pr = f"#{found.group(1)}" if found else self._current_pr
        if self._state in ("idle", "stopped") and not lowered.startswith(("idle", "autopilot")):
            self._state, self._status = "working", "Working"
        self.append(level, status)
        self.tick()
