import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from gitkeeper.relay import live_steps

FIXTURE = Path(__file__).parent / "fixtures" / "opencode" / "denied_edit.jsonl"
EVENTS = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
AT = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)


def fixture_event(tool=None):
    kind = "tool_use" if tool else "step_start"
    return next(e for e in EVENTS if e["type"] == kind and (not tool or e["part"]["tool"] == tool))


def tool_use(tool, **inp):
    return {"type": "tool_use", "part": {"tool": tool, "state": {"input": inp}}}


@pytest.fixture(autouse=True)
def empty():
    live_steps.end("builder")
    yield
    live_steps.end("builder")


def task(**changes):
    return dict(kind="build", model="m1", repository="o/r", number=7, title="T") | changes


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (tool_use("edit", filePath=r"C:\work\src\DevicesPage.tsx"), "Editing DevicesPage.tsx"),
        (tool_use("write", filePath="/work/notes.md"), "Editing notes.md"),
        (tool_use("patch", filePath="DevicesPage.tsx"), "Editing DevicesPage.tsx"),
        (fixture_event("read"), "Reading x.txt"),
        (tool_use("grep", pattern="x"), "Searching the code"),
        (tool_use("glob", pattern="*.py"), "Searching the code"),
        (tool_use("list", path="src"), "Searching the code"),
        (tool_use("bash", command="python -m pytest -q"), "Running tests"),
        (tool_use("bash", command="npm test"), "Running tests"),
        (tool_use("bash", command="npm run test"), "Running tests"),
        (tool_use("bash", command="./gradlew test"), "Running tests"),
        (tool_use("bash", command="ruff check ."), "Running tests"),
        (tool_use("bash", command="git status"), "Running a command"),
        (fixture_event("task"), "Asking a helper"),
        (fixture_event(), "Thinking"),
        ({"type": "text"}, ""),
        (tool_use("edit"), ""),
    ],
)
def test_step_text(event, expected):
    assert live_steps.step_text(event) == expected


def test_begin_step_and_end():
    assert live_steps.current("builder") is None
    live_steps.step("builder", "Thinking")
    live_steps.begin("builder", **task())
    s = live_steps.current("builder")
    assert (s.kind, s.model, s.repository, s.number, s.title) == ("build", "m1", "o/r", 7, "T")
    assert (s.text, s.started_at, s.took_over_from) == ("Starting", s.at, "")
    live_steps.step("builder", "Running tests")
    assert live_steps.current("builder").text == "Running tests"
    live_steps.end("builder")
    assert live_steps.current("builder") is None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"model": "m2"}, "m1"),
        ({"number": 8, "model": "m2"}, ""),
        ({"repository": "o/other", "model": "m2"}, ""),
        ({"kind": "fix", "model": "m2"}, ""),
        ({}, ""),
    ],
)
def test_take_over_by_a_different_model_on_the_same_task(changes, expected):
    live_steps.begin("builder", **task())
    live_steps.begin("builder", **task(**changes))
    assert live_steps.current("builder").took_over_from == expected


@pytest.mark.parametrize(
    ("delta", "expected"),
    [(timedelta(minutes=4, seconds=59), False), (timedelta(minutes=5), True)],
)
def test_stale_five_minutes_after_the_last_step(delta, expected):
    slot = live_steps.LiveStep("build", "m1", "o/r", 7, "T", "Starting", AT, AT, "")
    assert slot.stale(AT + delta) is expected


def test_a_running_tool_is_not_stale_until_it_ends():
    live_steps.begin("builder", **task())
    live_steps.step("builder", "Running a tool", running=True)
    live_steps.step("builder", "Running tests")
    s = live_steps.current("builder")
    assert (s.text, s.running, s.stale(s.at + timedelta(minutes=29))) == (
        "Running tests",
        True,
        False,
    )
    live_steps.step("builder", "", running=False)
    s = live_steps.current("builder")
    assert (s.text, s.stale(s.at + timedelta(minutes=5))) == ("Running tests", True)
