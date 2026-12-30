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


def step_text(event: dict) -> str:
    """One short line describing what a JSON event says the model is doing."""
    if (kind := event.get("type")) != "tool_use":
        return "Thinking" if kind == "step_start" else ""
    part = event.get("part")
    state = part.get("state") if isinstance(part, dict) else None
    inp = state.get("input") if isinstance(state, dict) else None
    tool = part.get("tool") if isinstance(part, dict) else None
    if not isinstance(tool, str) or not isinstance(inp, dict):
        return ""
    if tool in _EDIT_TOOLS or tool == "read":
        name = PureWindowsPath(path).name if isinstance(path := inp.get("filePath"), str) else ""
        return f"{'Reading' if tool == 'read' else 'Editing'} {name}" if name else ""
    if tool in _SEARCH_TOOLS:
        return "Searching the code"
    if tool == "bash" and isinstance(command := inp.get("command"), str):
        return "Running tests" if any(w in command for w in _TEST_COMMANDS) else "Running a command"
    return "Asking a helper" if tool == "task" else ""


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
    running: bool = False  # A tool, or an engine that reports no steps, is at work.

    def stale(self, now: datetime) -> bool:
        return not self.running and now - self.at >= _STALE_AFTER


_lock = threading.Lock()
_slots: dict[str, LiveStep] = {}


def begin(role: str, *, kind: str, model: str, repository: str, number: int, title: str) -> None:
    now = datetime.now(timezone.utc)
    with _lock:
        previous = _slots.get(role)
        key = (kind, repository, number)
        same = previous is not None and (previous.kind, previous.repository, previous.number) == key
        took_over_from = previous.model if same and previous.model != model else ""
        _slots[role] = LiveStep(
            kind, model, repository, number, title, "Starting", now, now, took_over_from
        )


def begin_run(role, kind, model, repository, number, title) -> None:
    begin(role, kind=kind, model=model, repository=repository, number=number, title=title)


def step(role: str, text: str, running: bool | None = None) -> None:
    """A sign of life; an empty text or no `running` keeps what the slot has."""
    with _lock:
        if (slot := _slots.get(role)) is not None:
            _slots[role] = replace(
                slot,
                text=text or slot.text,
                at=datetime.now(timezone.utc),
                running=slot.running if running is None else running,
            )


def end(role: str) -> None:
    with _lock:
        _slots.pop(role, None)


def current(role: str) -> LiveStep | None:
    with _lock:
        return _slots.get(role)
