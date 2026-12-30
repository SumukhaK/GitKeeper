import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from gitkeeper.relay import cli_engine, opencode
from gitkeeper.relay.cli_engine import CliEngine
from gitkeeper.relay.cli_output import json_lines, matches_limit
from gitkeeper.relay.engine import Run, RunResult

PROMPT = "Line one\n\u201cLine two\u201d"


class FakeEngine(CliEngine):
    name = "fake"
    executable = "fake-tool"
    label = "Fake Tool"
    min_version = (2, 0, 0)
    extra_limit_patterns = ("credits are used up",)
    login_hint = "fake login"

    def argv(self, request):
        return [sys.executable, "-c", "import sys; print(sys.stdin.read().strip())", request.model]

    def parse(self, stdout, stderr, exit_code, limit_patterns):
        return RunResult(stdout.strip(), "none" if exit_code == 0 else "other", stderr)


def completed(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(["fake-tool"], returncode, stdout, stderr)


def stub_process(monkeypatch, *outcomes):
    """Each run_process call returns (or raises) the next outcome; calls are recorded."""
    calls = []
    queue = list(outcomes)

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(cli_engine, "run_process", run)
    return calls


@pytest.fixture
def real_process(monkeypatch):
    """Record what the base starts, but really run it so stdin is read."""
    calls = []
    run = opencode.run_process

    def record(argv, **kwargs):
        calls.append((argv, kwargs))
        return run(argv, **kwargs)

    monkeypatch.setattr(cli_engine, "run_process", record)
    return calls


def test_a_fake_engine_sends_the_prompt_on_stdin_and_not_in_argv(real_process):
    engine = FakeEngine()
    request = Run(
        "m/1", PROMPT, Path("."), timeout_s=7, limit_patterns=("429",), env={"TOKEN": "x"}
    )

    result = engine.run(request, lambda text: None)

    ((argv, options),) = real_process
    assert set(options) == {"input", "timeout", "env", "cut", "on_line", "stop_when", "on_exit"}
    assert options["input"] == PROMPT
    assert options["timeout"] == 7
    assert options["env"] == request.env
    assert isinstance(options["cut"], threading.Event)
    assert callable(options["on_line"])
    assert options["stop_when"] == engine.stop_when
    assert PROMPT not in argv
    assert not any("Line one" in item for item in argv)
    assert result.text == PROMPT
    assert result.argv == tuple(argv)
    assert result.stdout.strip() == PROMPT


def test_the_default_stop_when_never_stops():
    assert FakeEngine().stop_when("usage limit reached") is False


def test_a_subclass_stop_rule_reaches_the_process(monkeypatch):
    class Stopping(FakeEngine):
        def stop_when(self, line):
            return "credits" in line

    calls = stub_process(monkeypatch, completed())
    Stopping().run(Run("m/1", PROMPT, Path(".")))

    assert calls[0][1]["stop_when"]("credits are used up") is True


def test_parse_receives_the_output_and_the_runs_limit_patterns(monkeypatch):
    seen = []

    class Recording(FakeEngine):
        def parse(self, stdout, stderr, exit_code, limit_patterns):
            seen.append((stdout, stderr, exit_code, limit_patterns))
            return RunResult("answer", "limit", "none left")

    calls = stub_process(monkeypatch, completed("answer\n", "note\n"))
    result = Recording().run(Run("m/1", PROMPT, Path("."), limit_patterns=("429",)))

    assert seen == [("answer\n", "note\n", 0, ("429",))]
    assert result == RunResult("answer", "limit", "none left")
    assert (result.argv, result.stdout, result.stderr) == (tuple(calls[0][0]), "answer\n", "note\n")
    assert len(calls) == 1


def test_a_timeout_becomes_the_exact_timeout_result(monkeypatch):
    calls = stub_process(monkeypatch, subprocess.TimeoutExpired(["fake-tool"], 7))

    assert FakeEngine().run(Run("m/1", PROMPT, Path("."))) == RunResult("", "other", "timeout")
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("installed", "shown"),
    [
        ("1.9.9\n", "GitKeeper needs Fake Tool 2.0.0 or later; found 1.9.9."),
        ("v1.9.9 (node 20.11.0)", "GitKeeper needs Fake Tool 2.0.0 or later; found 1.9.9."),
        ("2.0.0\n", "boom"),
        ("2.3.4 (node 20.11.0)\n", "boom"),
    ],
)
def test_an_other_failure_checks_the_version(monkeypatch, installed, shown):
    calls = stub_process(
        monkeypatch,
        completed("", "boom", 1),
        subprocess.CompletedProcess(["fake-tool", "--version"], 0, installed, ""),
    )
    result = FakeEngine().run(Run("m/1", PROMPT, Path(".")))

    assert result == RunResult("", "other", shown)
    assert [argv for argv, _ in calls] == [
        [sys.executable, "-c", "import sys; print(sys.stdin.read().strip())", "m/1"],
        ["fake-tool", "--version"],
    ]
    assert set(calls[1][1]) == {"timeout", "cut", "env"}
    assert calls[1][1]["timeout"] == 30
    assert calls[1][1]["cut"] is calls[0][1]["cut"]


def test_a_successful_run_does_not_check_the_version(monkeypatch):
    calls = stub_process(monkeypatch, completed("answer\n"))

    assert FakeEngine().run(Run("m/1", PROMPT, Path("."))).error_kind == "none"
    assert len(calls) == 1


@pytest.mark.parametrize(
    "outcome",
    [
        FileNotFoundError("fake-tool"),
        subprocess.TimeoutExpired(["fake-tool", "--version"], 30),
        completed("", "", 1),
        completed("no version here\n"),
    ],
)
def test_version_error_says_the_tool_is_not_installed(monkeypatch, outcome):
    stub_process(monkeypatch, outcome)

    assert FakeEngine().version_error() == "Fake Tool is not installed."


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        ("1.2.3", "GitKeeper needs Fake Tool 2.0.0 or later; found 1.2.3."),
        ("tool 1.2.3, node 20.11.0", "GitKeeper needs Fake Tool 2.0.0 or later; found 1.2.3."),
        ("2.0.0", ""),
        ("tool 2.3.4 (node 20.11.0)", ""),
    ],
)
def test_version_error_reads_the_first_version(monkeypatch, installed, expected):
    calls = stub_process(monkeypatch, subprocess.CompletedProcess([], 0, installed, ""))

    assert FakeEngine().version_error() == expected
    assert calls[0][0] == ["fake-tool", "--version"]
    assert calls[0][1] == {"timeout": 30, "cut": None, "env": None}


@pytest.mark.skipif(os.name != "nt", reason="stopping a run uses taskkill")
def test_stop_ends_a_cli_engine_run_at_once(monkeypatch):
    class Sleeping(FakeEngine):
        def argv(self, request):
            return [
                sys.executable,
                "-c",
                "import time; print('ready', flush=True); time.sleep(60)",
            ]

    ready = threading.Event()
    calls = []

    def start(argv, **kwargs):
        calls.append(argv)
        kwargs["on_line"] = lambda line: "ready" in line and ready.set()
        return opencode.run_process(argv, **kwargs)

    monkeypatch.setattr(cli_engine, "run_process", start)
    outcomes = []

    def work():
        outcomes.append(Sleeping().run(Run("m/1", PROMPT, Path("."), timeout_s=5)))

    thread = threading.Thread(target=work, daemon=True)
    started = time.monotonic()
    thread.start()
    assert ready.wait(5)

    opencode.interrupt_runs()
    thread.join(10)

    assert outcomes == [RunResult("", "interrupted", "")]
    assert len(calls) == 1
    assert time.monotonic() - started < 5


@pytest.mark.skipif(os.name != "nt", reason="stopping a run uses taskkill")
def test_stop_ends_the_version_check_at_once(monkeypatch):
    class Failing(FakeEngine):
        def argv(self, request):
            return [sys.executable, "-c", "import sys; sys.exit(1)"]

    version_started = threading.Event()
    calls = []

    def start(argv, **kwargs):
        calls.append(argv)
        if "--version" in argv:
            kwargs["on_line"] = lambda line: "ready" in line and version_started.set()
            argv = [sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(60)"]
        return opencode.run_process(argv, **kwargs)

    monkeypatch.setattr(cli_engine, "run_process", start)
    monkeypatch.setattr(cli_engine, "_VERSION_TIMEOUT_S", 8)
    outcomes = []

    def work():
        outcomes.append(Failing().run(Run("m/1", PROMPT, Path("."))))

    thread = threading.Thread(target=work, daemon=True)
    started = time.monotonic()
    thread.start()
    assert version_started.wait(5)

    opencode.interrupt_runs()
    thread.join(10)

    assert outcomes == [RunResult("", "interrupted", "")]
    assert len(calls) == 2
    assert calls[1] == ["fake-tool", "--version"]
    assert time.monotonic() - started < 8


def test_after_stop_a_new_cli_engine_run_does_not_start(monkeypatch):
    calls = stub_process(monkeypatch)

    opencode.interrupt_runs()
    result = FakeEngine().run(Run("m/1", PROMPT, Path(".")))

    assert result == RunResult("", "interrupted", "")
    assert calls == []


@pytest.mark.parametrize("make", [FakeEngine, opencode.OpenCodeEngine])
def test_after_stop_a_run_the_owner_asked_for_starts_and_only_the_next_stop_ends_it(
    held_model, tmp_path, make
):
    request = Run("m/1", PROMPT, tmp_path, by_hand=True)
    opencode.interrupt_runs()
    outcomes = []
    thread = threading.Thread(target=lambda: outcomes.append(make().run(request)), daemon=True)
    thread.start()
    assert held_model.started.wait(5)
    assert held_model.kills == []

    opencode.interrupt_runs()
    thread.join(5)

    assert [(result.text, result.error_kind) for result in outcomes] == [("", "interrupted")]
    assert len(held_model.kills) == 1
    assert make().run(Run("m/1", PROMPT, tmp_path)) == RunResult("", "interrupted", "")


def test_run_registration_is_shared_with_opencode(monkeypatch):
    calls = []

    def record(execute, *, by_hand):
        calls.append(execute)
        return RunResult("shared", "none", "")

    assert cli_engine.run_model is opencode.run_model
    monkeypatch.setattr(cli_engine, "run_model", record)
    monkeypatch.setattr(opencode, "run_model", record)

    assert FakeEngine().run(Run("m/1", PROMPT, Path("."))).text == "shared"
    assert opencode.run_opencode(["opencode", "run"], timeout_s=5).text == "shared"
    assert len(calls) == 2


def test_a_subclass_turns_an_output_line_into_a_live_step(monkeypatch):
    class Stepping(FakeEngine):
        reports_steps = True

        def step(self, line):
            return "Reading " + line.strip() if line.startswith("file:") else ""

    calls = stub_process(monkeypatch, completed("done\n"))
    steps = []
    Stepping().run(Run("m/1", PROMPT, Path(".")), steps.append)

    on_line = calls[0][1]["on_line"]
    on_line("file: x.txt\n")
    on_line("nothing\n")
    assert steps == ["Reading file: x.txt"]


def test_an_engine_without_steps_says_when_its_process_runs(monkeypatch):
    seen = []

    def run(argv, **kwargs):
        seen.append("started")
        kwargs["on_exit"]()
        seen.append("answer read")
        return completed("done\n")

    monkeypatch.setattr(cli_engine, "run_process", run)
    FakeEngine().run(
        Run("m/1", PROMPT, Path(".")), lambda text, running=None: seen.append((text, running))
    )
    assert seen == [("", True), "started", ("", False), "answer read"]


def test_opencode_still_parses_through_the_shared_helpers():
    event = '{"type":"text","part":{"text":"PONG"}}'
    assert opencode.parse_events(event, "", 0, ()) == RunResult("PONG", "none", "")
    limited = opencode.parse_events("", "RATE LIMIT exceeded", 1, ("rate limit",))
    assert limited.error_kind == "limit"


def test_json_lines_reads_only_json_objects():
    text = "\n".join(['{"a": 1}', "not json", "[1, 2]", '{"b": 2}'])

    assert list(json_lines(text)) == [{"a": 1}, {"b": 2}]


@pytest.mark.parametrize(
    ("pattern", "text", "codes", "matched"),
    [
        ("429", "Error: 429 Too Many Requests", set(), True),
        ("429", "provider said 429", {429}, True),
        ("429", "build 14291 failed", set(), False),
        ("429", "Traceback: worker.py:429", set(), False),
        ("usage limit", "USAGE LIMIT reached", set(), True),
        ("usage limit", "not a usage limits page", set(), False),
    ],
)
def test_matches_limit_handles_status_codes_and_words(pattern, text, codes, matched):
    assert matches_limit(pattern, text, codes) is matched
