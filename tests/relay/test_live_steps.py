import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from gitkeeper.relay import live_steps

FIXTURES = Path(__file__).parent / "fixtures" / "opencode"
AT = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)


def fixture_event(tool=None):
    lines = (FIXTURES / "denied_edit.jsonl").read_text(encoding="utf-8").splitlines()
    for line in lines:
        event = json.loads(line)
        if event["type"] == ("tool_use" if tool else "step_start"):
            if tool is None or event["part"]["tool"] == tool:
                return event
    raise AssertionError(f"no {tool or 'step_start'} event in fixture")


def tool_use(tool, **inp):
    return {"type": "tool_use", "part": {"tool": tool, "state": {"input": inp}}}


@pytest.fixture(autouse=True)
def empty_registry():
    live_steps.end("builder")
    live_steps.end("reviewer")
    yield
    live_steps.end("builder")
    live_steps.end("reviewer")


def task(model="m/one", **changes):
    return {"kind": "build", "model": model, "repository": "o/r", "number": 7,
            "title": "A task", **changes}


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
        ({"type": "step_finish"}, ""),
        ({"type": "tool_use"}, ""),
        ({"type": "tool_use", "part": {"tool": "bash"}}, ""),
        (tool_use("edit"), ""),
        (fixture_event("invalid"), ""),
    ],
)
def test_step_text(event, expected):
    assert live_steps.step_text(event) == expected


def test_begin_step_and_end():
    assert live_steps.current("builder") is None
    live_steps.step("builder", "Thinking")
    live_steps.begin("builder", **task())

    slot = live_steps.current("builder")
    assert (slot.kind, slot.model, slot.repository, slot.number, slot.title) == (
        "build", "m/one", "o/r", 7, "A task"
    )
    assert (slot.text, slot.started_at, slot.took_over_from) == ("Starting", slot.at, "")

    live_steps.step("builder", "Running tests")
    assert live_steps.current("builder").text == "Running tests"
    live_steps.end("builder")
    assert live_steps.current("builder") is None


def test_a_second_model_on_the_same_task_took_over():
    live_steps.begin("builder", **task())
    live_steps.begin("builder", **task("m/two"))
    assert live_steps.current("builder").took_over_from == "m/one"


@pytest.mark.parametrize("changes", [{"number": 8}, {"repository": "o/other"}, {"kind": "fix"}])
def test_a_different_task_has_no_take_over(changes):
    live_steps.begin("builder", **task())
    live_steps.begin("builder", **task("m/two", **changes))
    assert live_steps.current("builder").took_over_from == ""


def test_the_same_model_again_has_no_take_over():
    live_steps.begin("builder", **task())
    live_steps.begin("builder", **task())
    assert live_steps.current("builder").took_over_from == ""


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(minutes=4, seconds=59), False),
        (timedelta(minutes=5), True),
        (timedelta(minutes=6), True),
    ],
)
def test_stale_five_minutes_after_the_last_step(delta, expected):
    slot = live_steps.LiveStep("build", "m/one", "o/r", 7, "A task", "Starting", AT, AT, "")
    assert slot.stale(AT + delta) is expected
