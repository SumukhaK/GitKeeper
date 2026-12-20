"""What each running role last did, for the Home cards."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import PureWindowsPath

_STALE_AFTER = timedelta(minutes=5)
_EDIT_TOOLS = ("edit", "write", "patch")
_SEARCH_TOOLS = ("grep", "glob", "list")
_TEST_COMMANDS = ("pytest", "npm test", "npm run test", "gradlew test", "ruff")


def _tool_and_input(event: dict) -> tuple[str, dict]:
    part = event.get("part")
    state = part.get("state") if isinstance(part, dict) else None
    inp = state.get("input") if isinstance(state, dict) else None
    tool = part.get("tool") if isinstance(part, dict) else None
    return (tool, inp) if isinstance(tool, str) and isinstance(inp, dict) else ("", {})


def step_text(event: dict) -> str:
    """One short line describing what a JSON event says the model is doing."""
    if event.get("type") == "step_start":
        return "Thinking"
    if event.get("type") != "tool_use":
        return ""
    tool, inp = _tool_and_input(event)
    if tool in _EDIT_TOOLS or tool == "read":
        path = inp.get("filePath")
        name = PureWindowsPath(path).name if isinstance(path, str) else ""
        if not name:
            return ""
        return f"{'Reading' if tool == 'read' else 'Editing'} {name}"
    if tool in _SEARCH_TOOLS:
        return "Searching the code"
    if tool == "bash":
        command = inp.get("command")
        if not isinstance(command, str):
            return ""
        return "Running tests" if any(w in command for w in _TEST_COMMANDS) else "Running a command"
    if tool == "task":
        return "Asking a helper"
    return ""


@dataclass(frozen=True)
class LiveStep:
    kind: str
    model: str
    repository: str
    number: int
    title: str
    text: str
    started_at: datetime
    at: datetime
    took_over_from: str

    def stale(self, now: datetime) -> bool:
        return now - self.at >= _STALE_AFTER


_lock = threading.Lock()
_slots: dict[str, LiveStep] = {}


def begin(role: str, *, kind: str, model: str, repository: str, number: int, title: str) -> None:
    now = datetime.now(timezone.utc)
    with _lock:
        previous = _slots.get(role)
        same = previous is not None and (previous.kind, previous.repository, previous.number) == (
            kind,
            repository,
            number,
        )
        took_over_from = previous.model if same and previous.model != model else ""
        _slots[role] = LiveStep(
            kind, model, repository, number, title, "Starting", now, now, took_over_from
        )


def step(role: str, text: str) -> None:
    with _lock:
        slot = _slots.get(role)
        if slot is not None:
            _slots[role] = replace(slot, text=text, at=datetime.now(timezone.utc))


def end(role: str) -> None:
    with _lock:
        _slots.pop(role, None)


def current(role: str) -> LiveStep | None:
    with _lock:
        return _slots.get(role)
