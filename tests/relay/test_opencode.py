import ast
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import gitkeeper
from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.opencode import (
    RunResult,
    RunUsage,
    _resolve_executable,
    allow_runs,
    build_argv,
    interrupt_runs,
    parse_events,
    review_agent_config,
    run_opencode,
    run_process,
    stop_all,
    version_error,
)

FIXTURES = Path(__file__).parent / "fixtures" / "opencode"
LIMIT_PATTERNS = AutopilotConfig().limit_patterns
SUCCESS_USAGE = RunUsage(
    input=14603, output=10, reasoning=16, cache_read=1856, cache_write=0, cost=0.0
)
GO_ERROR = "410 Model hy4-flash-free has been deprecated. Use hy4-flash instead."


def event_lines(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def completed(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(["opencode"], returncode, stdout, stderr)


class FakeRun:
    def __init__(self, *, result=None, raises=None):
        self.result = result if result is not None else completed()
        self.raises = raises
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        if self.raises is not None:
            raise self.raises
        return self.result


def _fake_process(pid, wait, stdout=""):
    process = subprocess.Popen.__new__(subprocess.Popen)
    process.pid = pid
    process._handle = 0  # Windows has one; 0 is never a real process.
    process.returncode = 0
    process.stdin, process.stderr = io.StringIO(), io.StringIO()
    process.stdout = io.StringIO(stdout)
    process.wait = wait
    return process


def test_build_argv_returns_argument_list_without_a_shell():
    expected = (
        "opencode run -m opencode/beam-free --format json --pure --print-logs --dir C:\\work\\pr"
    )
    argv = build_argv("opencode/beam-free", "review this", directory="C:\\work\\pr")
    assert argv == expected.split() + ["review this"]


def test_build_argv_adds_agent_auto_and_files():
    expected = [
        "opencode",
        "run",
        "-m",
        "m/x",
        "--format",
        "json",
        "--pure",
        "--print-logs",
        "--dir",
        "d",
        "--agent",
        "gitkeeper-review",
        "--auto",
        "fix it",
        "-f",
        "packet.md",
        "-f",
        "notes.md",
    ]
    argv = build_argv(
        "m/x",
        "fix it",
        directory="d",
        files=("packet.md", "notes.md"),
        agent="gitkeeper-review",
        auto=True,
    )
    assert argv == expected


def test_build_argv_keeps_the_message_out_of_the_file_array():
    argv = build_argv("m/x", "review this", directory="d", files=("packet.md",))
    assert argv.index("review this") < argv.index("-f")
    assert argv[argv.index("review this") + 1 :] == ["-f", "packet.md"]


def test_build_argv_never_builds_a_shell_string():
    argv = build_argv("m/x", "say $(whoami) & echo hi", directory="d")
    assert isinstance(argv, list)
    assert all(isinstance(item, str) for item in argv)
    assert "say $(whoami) & echo hi" in argv


def test_parse_events_success_fixture_yields_final_text():
    result = parse_events(event_lines("success.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result == RunResult("PONG", "none", "", SUCCESS_USAGE)


def test_parse_events_with_file_fixture_yields_its_final_text():
    result = parse_events(event_lines("with_file.jsonl"), "", 0, LIMIT_PATTERNS)
    assert (result.text, result.error_kind, result.raw_error) == (
        "GitKeeper is piloting an integration with OpenCode.",
        "none",
        "",
    )


def test_parse_events_denied_edit_fixture_final_text_says_file_contains_hi():
    result = parse_events(event_lines("denied_edit.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result.text == 'x.txt created containing "hi".'
    assert result.error_kind == "none"


def test_parse_events_unknown_model_fixture_is_a_limit_when_configured():
    patterns = (*LIMIT_PATTERNS, "unexpected server error")
    result = parse_events(event_lines("unknown_model.jsonl"), "", 1, patterns)
    assert result.error_kind == "limit"
    assert "server error" in result.raw_error


def test_parse_events_unknown_model_fixture_is_other_under_default_patterns():
    result = parse_events(event_lines("unknown_model.jsonl"), "", 1, LIMIT_PATTERNS)
    assert result.error_kind == "other"
    assert "Unexpected server error" in result.raw_error


def test_parse_events_real_go_410_error_is_a_limit():
    stdout = json.dumps(
        {"type": "error", "error": {"name": "UnknownError", "data": {"message": GO_ERROR}}}
    )
    result = parse_events(stdout, "", 1, LIMIT_PATTERNS)
    assert result.error_kind == "limit"
    assert GO_ERROR in result.raw_error


def test_parse_events_matches_limit_patterns_case_insensitively_and_in_stderr():
    result = parse_events("", "RATE LIMIT exceeded", 1, LIMIT_PATTERNS)
    assert result.error_kind == "limit"


def test_parse_events_ignores_unknown_types_and_malformed_lines():
    events = "\n".join(
        [
            json.dumps({"type": "brand_new", "part": {"text": "noise"}}),
            "not json",
            event_lines("success.jsonl").strip(),
            json.dumps({"type": "another_unknown"}),
        ]
    )
    result = parse_events(events, "", 0, LIMIT_PATTERNS)
    assert result == RunResult("PONG", "none", "", SUCCESS_USAGE)


def test_parse_events_nonzero_exit_without_an_error_event_is_other():
    result = parse_events(event_lines("success.jsonl"), "", 1, LIMIT_PATTERNS)
    assert result.error_kind == "other"
    assert result.raw_error == ""


def test_parse_events_uses_last_text_event():
    events = "\n".join(
        [
            json.dumps({"type": "text", "part": {"text": "first"}}),
            json.dumps({"type": "text", "part": {"text": "last"}}),
        ]
    )
    assert parse_events(events, "", 0, LIMIT_PATTERNS).text == "last"


def test_run_opencode_injects_run_and_parses_its_output():
    fake = FakeRun(result=completed(event_lines("success.jsonl"), "", 0))
    result = run_opencode(["opencode", "run"], timeout_s=5, run=fake)
    assert result == RunResult("PONG", "none", "", SUCCESS_USAGE)
    assert fake.calls[0][0] == ["opencode", "run"]
    assert fake.calls[0][1]["capture_output"] is True
    assert fake.calls[0][1]["text"] is True
    assert fake.calls[0][1]["timeout"] == 5
    assert fake.calls[0][1]["shell"] is False


def test_run_opencode_timeout_with_stderr_returns_exactly_timeout():
    expired = subprocess.TimeoutExpired(["opencode"], 5, output=b"partial", stderr=b"warn")
    fake = FakeRun(raises=expired)
    result = run_opencode(["opencode", "run"], timeout_s=5, run=fake)
    assert result == RunResult("", "other", "timeout")


def test_default_runner_returns_parsed_output(monkeypatch):
    process = _fake_process(4242, lambda timeout=None: None, event_lines("success.jsonl"))
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **_: process)
    result = run_opencode(["opencode", "run"], timeout_s=5, run=None)
    assert result == RunResult("PONG", "none", "", SUCCESS_USAGE)


def test_default_runner_kills_process_tree_on_timeout(monkeypatch):
    def never_finishes(timeout=None):
        raise subprocess.TimeoutExpired(["opencode"], timeout)

    process = _fake_process(4242, never_finishes)
    kills = []

    def fake_kill(argv, **kwargs):
        kills.append(argv)
        return completed()

    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **_: process)
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.run", fake_kill)
    result = run_opencode(["opencode", "run"], timeout_s=5, run=None)
    assert result == RunResult("", "other", "timeout")
    assert kills == [["taskkill", "/T", "/F", "/PID", "4242"]]


def test_default_runner_waits_for_a_killed_process_to_exit_on_timeout(monkeypatch):
    waits = []

    def wait(timeout=None):
        waits.append(timeout)
        if len(waits) == 1:
            raise subprocess.TimeoutExpired(["opencode"], timeout)

    process = _fake_process(4242, wait)

    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **_: process)
    monkeypatch.setattr(
        "gitkeeper.relay.opencode.subprocess.run",
        lambda argv, **kwargs: completed(),
    )
    run_opencode(["opencode", "run"], timeout_s=5, run=None)

    assert waits == [5, 5]


def test_run_opencode_forwards_limit_error_from_parser():
    content = json.dumps(
        {"type": "error", "error": {"name": "UnknownError", "data": {"message": GO_ERROR}}}
    )
    fake = FakeRun(result=completed(content, "", 1))
    result = run_opencode(["opencode"], timeout_s=5, run=fake, limit_patterns=("410",))
    assert result.error_kind == "limit"

    @pytest.mark.parametrize("name", ["success", "unknown_model", "denied_edit", "with_file"])
    def test_all_a1_fixtures_are_used(name):
        assert (FIXTURES / f"{name}.jsonl").exists()


def test_cmd_shim_resolves_to_the_exe_it_calls(tmp_path, monkeypatch):
    exe = tmp_path / "tool.exe"
    exe.write_bytes(b"")
    shim = tmp_path / "tool.cmd"
    target = "%dp0%\\tool.exe" if os.name == "nt" else "%dp0%/tool.exe"
    shim.write_text(f'@ECHO off\r\n"{target}" %*\r\n', encoding="utf-8")
    monkeypatch.setattr("gitkeeper.relay.opencode.shutil.which", lambda name: str(shim))

    assert _resolve_executable("tool") == str(exe)


def test_missing_cmd_shim_keeps_the_resolved_path(tmp_path, monkeypatch):
    shim = tmp_path / "tool.cmd"
    monkeypatch.setattr("gitkeeper.relay.opencode.shutil.which", lambda name: str(shim))

    assert _resolve_executable("tool") == str(shim)


def test_run_process_resolves_the_command_shim(monkeypatch):
    seen = {}

    class Process:
        stderr = io.StringIO()
        stdout = io.StringIO("ok")
        pid = 1
        returncode = 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(argv, **kwargs):
        seen["argv"] = argv
        seen["kwargs"] = kwargs
        return Process()

    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", fake_popen)
    monkeypatch.setattr(
        "gitkeeper.relay.opencode.shutil.which", lambda name: r"C:\npm\opencode.CMD"
    )
    result = run_process(["opencode", "models", "opencode-go"], timeout=5)
    assert seen["argv"][0] == r"C:\npm\opencode.CMD"
    assert seen["kwargs"]["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert result.args == ["opencode", "models", "opencode-go"]


class VersionedRun:
    """A CLI whose `run` fails the way OpenCode 2.x rejects the 1.x flags."""

    def __init__(self, version, run_result):
        self.version = version
        self.run_result = run_result
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        if argv[-1] == "--version":
            return completed(self.version, "", 0)
        return self.run_result


def test_a_failed_run_on_opencode_2_reports_the_version():
    run = VersionedRun("2.0.22\n", completed("", "Usage: opencode run [message..]", 1))

    result = run_opencode(["opencode", "run"], timeout_s=5, run=run)

    assert result == RunResult("", "other", "GitKeeper needs OpenCode 1.x; found 2.0.22.")
    assert run.calls == [["opencode", "run"], ["opencode", "--version"]]


def test_a_failed_run_on_opencode_1_keeps_its_own_error():
    run = VersionedRun("1.19.6\n", completed("", "boom", 1))

    result = run_opencode(["opencode", "run"], timeout_s=5, run=run)

    assert result == RunResult("", "other", "boom")


def test_a_successful_run_does_not_check_the_version():
    run = VersionedRun("2.0.22\n", completed(event_lines("success.jsonl"), "", 0))

    run_opencode(["opencode", "run"], timeout_s=5, run=run)

    assert run.calls == [["opencode", "run"]]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.19.6", ""),
        ("v1.19.6\n", ""),
        ("2.0.22", "GitKeeper needs OpenCode 1.x; found 2.0.22."),
        (
            "node v20.11.0 is unsupported",
            "GitKeeper needs OpenCode 1.x; could not read the installed version.",
        ),
        ("", "GitKeeper needs OpenCode 1.x; could not read the installed version."),
    ],
)
def test_version_error_reads_only_a_bare_version(text, expected):
    assert version_error(text) == expected


def test_the_version_re_check_uses_a_short_timeout():
    run = VersionedRun("1.19.6\n", completed("", "boom", 1))
    timeouts = []

    def recording(argv, **kwargs):
        timeouts.append(kwargs["timeout"])
        return run(argv, **kwargs)

    run_opencode(["opencode", "run"], timeout_s=1800, run=recording)

    assert timeouts == [1800, 30]


def test_parse_events_reads_the_zero_cost_usage_of_a_subscription_run():
    result = parse_events(event_lines("success.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result.usage == SUCCESS_USAGE


def test_parse_events_reads_the_cost_of_a_paid_run():
    result = parse_events(event_lines("denied_review_agent.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result.usage == RunUsage(
        input=2778, output=70, reasoning=251, cache_read=960, cache_write=0, cost=0.0055512
    )


def test_parse_events_sums_usage_over_every_step():
    result = parse_events(event_lines("denied_edit.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result.usage == RunUsage(
        input=12703 + 165 + 13211 + 529,
        output=29 + 92 + 39 + 10,
        reasoning=22 + 210 + 15 + 15,
        cache_read=1856 + 14528 + 1856 + 14656,
        cache_write=0,
        cost=0.0,
    )


def test_parse_events_without_a_step_finish_has_no_usage():
    result = parse_events(event_lines("unknown_model.jsonl"), "", 1, LIMIT_PATTERNS)
    assert result.usage is None


def step(tokens, cost):
    part = {"type": "step-finish", "tokens": tokens}
    if cost is not None:
        part["cost"] = cost
    return json.dumps({"type": "step_finish", "part": part})


def test_parse_events_counts_missing_or_non_numeric_fields_as_zero():
    stdout = "\n".join(
        [
            step({"input": 10, "output": "many", "cache": {"read": 4}}, None),
            step({"input": 5, "output": 2, "reasoning": True, "cache": "x"}, "free"),
            step("nothing", None),
        ]
    )
    result = parse_events(stdout, "", 0, LIMIT_PATTERNS)
    assert result.usage == RunUsage(
        input=15, output=2, reasoning=0, cache_read=4, cache_write=0, cost=None
    )


def test_parse_events_sums_costs_and_ignores_steps_without_one():
    stdout = "\n".join(
        [
            step({"input": 1, "output": 1}, 0.25),
            step({"input": 2, "output": 3, "cache": {"write": 7}}, None),
            step({"input": 3, "output": 5}, 0.5),
        ]
    )
    result = parse_events(stdout, "", 0, LIMIT_PATTERNS)
    assert result.usage == RunUsage(
        input=6, output=9, reasoning=0, cache_read=0, cache_write=7, cost=0.75
    )


def test_run_process_passes_the_environment_to_the_process(monkeypatch):
    seen = {}

    class Process:
        stderr = io.StringIO()
        stdout = io.StringIO()
        pid = 1
        returncode = 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(argv, **kwargs):
        seen.update(kwargs)
        return Process()

    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", fake_popen)
    run_process(["opencode", "run"], timeout=5, env={"GH_TOKEN": "t"})
    assert seen["env"] == {"GH_TOKEN": "t"}


def test_run_opencode_forwards_the_environment_only_when_given():
    fake = FakeRun(result=completed(event_lines("success.jsonl"), "", 0))
    run_opencode(["opencode", "run"], timeout_s=5, run=fake, env={"GH_TOKEN": "t"})
    run_opencode(["opencode", "run"], timeout_s=5, run=fake)
    assert fake.calls[0][1]["env"] == {"GH_TOKEN": "t"}
    assert "env" not in fake.calls[1][1]


def _error_event(message, **data):
    return json.dumps(
        {"type": "error", "error": {"name": "APIError", "data": {"message": message, **data}}}
    )


@pytest.mark.parametrize(
    "stderr",
    [
        "fatal: could not apply a1b4290f9e3c7d2b8a6f5e4d3c2b1a0f9e8d7c6b",
        "error: pathspec 'c0ffee410ab' did not match",
        "merge conflict in 402dead1beef",
        "Traceback: src/gitkeeper/relay/worker.py:429 in run",
        "SyntaxError at line 410",
        "build 14291 failed",
    ],
)
def test_parse_events_does_not_mistake_shas_or_line_numbers_for_limits(stderr):
    result = parse_events("", stderr, 1, LIMIT_PATTERNS)
    assert result.error_kind == "other"
    assert result.raw_error == stderr


@pytest.mark.parametrize(
    "stderr",
    [
        "Error: 429 Too Many Requests",
        "HTTP status 402: Payment Required",
        "Error: insufficient quota for this model (429)",
        "Rate limit reached for opencode-go/glm-5.3",
    ],
)
def test_parse_events_still_finds_real_limit_messages(stderr):
    assert parse_events("", stderr, 1, LIMIT_PATTERNS).error_kind == "limit"


def test_parse_events_reads_the_status_code_of_an_error_event():
    stdout = _error_event("Provider returned an error", statusCode=429, isRetryable=True)
    assert parse_events(stdout, "", 1, LIMIT_PATTERNS).error_kind == "limit"


def test_parse_events_error_event_with_another_status_code_is_other():
    stdout = _error_event("Bad request for a1b4290f", statusCode=400)
    assert parse_events(stdout, "", 1, LIMIT_PATTERNS).error_kind == "other"


def test_parse_events_stderr_beside_a_good_answer_is_not_a_failure():
    stderr = "WARN plugin cache a1b4290f stale; 429 entries refreshed"
    result = parse_events(event_lines("success.jsonl"), stderr, 0, LIMIT_PATTERNS)
    assert result == RunResult("PONG", "none", "", SUCCESS_USAGE)


def test_parse_events_stderr_without_an_answer_is_a_failure():
    result = parse_events("", "opencode crashed", 0, LIMIT_PATTERNS)
    assert (result.error_kind, result.raw_error) == ("other", "opencode crashed")


def test_closing_the_app_kills_a_running_model_and_starts_no_other(monkeypatch):
    started, killed, kills = threading.Event(), threading.Event(), []
    outcome = []

    def runs_until_killed(timeout=None):
        started.set()
        assert killed.wait(5)
        return "", ""

    def fake_kill(argv, **kwargs):
        kills.append(argv)
        killed.set()
        return completed()

    process = _fake_process(4242, runs_until_killed)
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **_: process)
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.run", fake_kill)
    monkeypatch.setattr("gitkeeper.relay.opencode._closing", threading.Event())

    def work():
        try:
            run_opencode(["opencode", "run"], timeout_s=60)
        except InterruptedError as error:
            outcome.append(str(error))

    thread = threading.Thread(target=work)
    thread.start()
    assert started.wait(5)
    stop_all()
    thread.join(5)

    assert outcome == ["GitKeeper is closing."]
    assert kills == [["taskkill", "/T", "/F", "/PID", "4242"]]
    with pytest.raises(InterruptedError):
        run_process(["opencode", "run"], timeout=5)


def in_thread(work):
    """Run `work` on a thread; return the thread and the list its result lands in."""
    outcome = []
    thread = threading.Thread(target=lambda: outcome.append(work()))
    thread.start()
    return thread, outcome


INTERRUPTED = RunResult("", "interrupted", "", SUCCESS_USAGE)


def test_interrupt_ends_the_running_model_and_refuses_new_runs_until_allowed(held_model):
    thread, outcome = in_thread(lambda: run_opencode(["opencode", "run"], timeout_s=60))
    assert held_model.started.wait(5)

    interrupt_runs()
    refused = run_opencode(["opencode", "run"], timeout_s=5)
    thread.join(5)

    assert outcome == [INTERRUPTED]
    assert refused == RunResult("", "interrupted", "")
    ((pid, killer),) = held_model.kills
    assert pid == "4242" and killer is not threading.current_thread()

    allow_runs()
    assert run_opencode(["opencode", "run"], timeout_s=5).error_kind == "none"


def test_a_run_stays_interrupted_when_runs_are_allowed_before_it_has_gone(held_model):
    held_model.exits.clear()
    thread, outcome = in_thread(lambda: run_opencode(["opencode", "run"], timeout_s=60))
    assert held_model.started.wait(5)

    interrupt_runs()
    allow_runs()
    held_model.exits.set()
    thread.join(5)

    assert outcome == [INTERRUPTED]


def test_interrupt_leaves_other_commands_alone(held_model):
    thread, outcome = in_thread(lambda: run_process(["opencode", "models"], timeout=30))
    assert held_model.started.wait(5)

    interrupt_runs()
    assert held_model.kills == []
    held_model.killed.set()
    thread.join(5)

    assert outcome[0].returncode == 0
    assert run_process(["opencode", "models"], timeout=5).returncode == 0


def test_run_process_reads_the_models_reply_as_utf8():
    reply = "\u201cLooks good\u201d \u2014 caf\u00e9"
    code = f"import sys; sys.stdout.buffer.write({reply!a}.encode('utf-8'))"

    assert run_process([sys.executable, "-c", code], timeout=30).stdout == reply


_LOG = "timestamp=2026-12-11T12:03:34.429Z level={level} run=4290402a message={rest}"
_GO_LIMIT = _LOG.format(
    level="ERROR",
    rest='"stream error" providerID=opencode-go small=false agent=build '
    'error.error="AI_APICallError: OpenCode Go usage limit reached (weekly, resets in 2d 12h)."',
)
_TITLE_LIMIT = _GO_LIMIT.replace("small=false agent=build", "small=true agent=title")
_INFO = _LOG.format(level="INFO", rest="stream providerID=opencode-go small=false")


def _prints(stderr, then="import time; time.sleep(60)"):
    return [
        sys.executable,
        "-c",
        f"import sys; print({stderr!r}, file=sys.stderr, flush=True); {then}",
    ]


@pytest.mark.skipif(os.name != "nt", reason="stopping a run uses taskkill")
def test_a_usage_limit_ends_the_run_at_once():
    result = run_opencode(_prints(f"{_INFO}\n{_GO_LIMIT}"), timeout_s=30)

    assert result.error_kind == "limit"
    assert result.raw_error == (
        "AI_APICallError: OpenCode Go usage limit reached (weekly, resets in 2d 12h)."
    )


@pytest.mark.skipif(os.name != "nt", reason="stopping a run uses taskkill")
def test_run_process_stops_on_the_rule_it_is_given_and_only_then():
    argv = _prints("one\nplease stop", then="import time; time.sleep(4); print('ended')")

    stopped = run_process(argv, timeout=30, stop_when=lambda line: "please stop" in line)
    left_alone = run_process(_prints(_GO_LIMIT, then="print('ended')"), timeout=30)

    assert "please stop" in stopped.stderr and "ended" not in stopped.stdout
    assert left_alone.stdout == "ended\n"


def test_run_process_sends_the_input_and_closes_stdin():
    prompt = "Line one\n\u201cLine two\u201d\n" * 20_000
    code = (
        "import sys; text = sys.stdin.buffer.read().decode('utf-8'); "
        "print(text.count('\\n'), text.count('\\u201c'))"
    )

    result = run_process([sys.executable, "-c", code], timeout=30, input=prompt)

    assert result.stdout.split() == ["40000", "20000"]


def test_a_command_without_input_does_not_wait_for_gitkeepers_own():
    """`opencode run` reads its input to the end before it starts (#1059)."""
    reader = [sys.executable, "-c", "import sys; sys.stdin.read(); print('started')"]
    app = (
        "from gitkeeper.relay.opencode import run_process; "
        f"print(run_process({reader!r}, timeout=60).stdout)"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(gitkeeper.__file__).parents[1])}
    pipe = subprocess.PIPE
    with subprocess.Popen([sys.executable, "-c", app], env=env, stdin=pipe, stdout=pipe) as started:
        kill = threading.Timer(20, started.kill)  # Its input stays open all that time.
        kill.start()
        printed = started.stdout.readline()
        kill.cancel()

    assert printed.strip() == b"started"


def test_a_command_that_ignores_its_input_still_gives_its_result():
    result = run_process([sys.executable, "-c", "print('done')"], timeout=30, input="x" * 500_000)

    assert (result.returncode, result.stdout) == (0, "done\n")


@pytest.mark.skipif(os.name != "nt", reason="stopping a run uses taskkill")
def test_a_command_that_never_reads_its_input_still_times_out():
    argv = [sys.executable, "-c", "import time; time.sleep(60)"]
    started = time.monotonic()

    with pytest.raises(subprocess.TimeoutExpired):
        run_process(argv, timeout=2, input="x" * 500_000)

    assert time.monotonic() - started < 20


def test_the_run_types_live_in_the_engine_module():
    from gitkeeper.relay import engine, opencode

    assert opencode.RunResult is engine.RunResult and opencode.RunUsage is engine.RunUsage
    run = engine.Run(model="p/m", message="Hi", directory=Path("work"))
    assert (run.files, run.read_only, run.timeout_s, run.limit_patterns) == ((), False, 900, ())


def test_log_lines_and_the_title_models_errors_are_not_the_runs_error():
    reply = json.dumps({"type": "text", "part": {"text": "done"}})
    argv = _prints(f"{_INFO}\n{_TITLE_LIMIT}", then=f"print({reply!r})")

    result = run_opencode(argv, timeout_s=30)

    assert (result.text, result.error_kind, result.raw_error) == ("done", "none", "")


def test_a_failed_run_reports_its_own_error_without_the_log():
    argv = _prints(f"{_INFO}\n{_TITLE_LIMIT}\nError: no such agent", then="sys.exit(1)")

    result = run_process(argv, timeout=30)

    parsed = parse_events(result.stdout, result.stderr, result.returncode, ("429", "usage limit"))
    assert (parsed.error_kind, parsed.raw_error) == ("other", "Error: no such agent")


def test_a_model_opencode_does_not_know_is_named_without_the_stack():
    reason = "ProviderModelNotFoundError: Model not found: opencode-go/gone."
    logged = f'failed ref=err_1 error="{reason}" cause="{reason}\\n    at run (a.js:1)"'
    log = _LOG.format(level="ERROR", rest=logged)
    generic = "Unexpected server error. Check server logs for details."
    event = {"type": "error", "error": {"name": "UnknownError", "data": {"message": generic}}}

    parsed = parse_events(json.dumps(event), log, 1, ("model not found",))

    assert (parsed.error_kind, parsed.raw_error) == ("limit", reason)


@pytest.mark.parametrize(
    ("logged", "events", "shown"),
    [
        (
            'error="Error: request failed" cause="AI_APICallError: Too Many Requests 429"',
            [],
            "Error: request failed",
        ),
        ('error="request failed" status=429', [], "request failed"),
        ('error="outer" error.error="Go usage limit reached"', [], "outer"),
        (
            'error="request failed"',
            ["Unexpected server error. Check server logs.", "Usage limit reached"],
            "request failed",
        ),
    ],
)
def test_a_limit_beside_the_shown_reason_still_counts(logged, events, shown):
    log = _LOG.format(level="ERROR", rest=f"failed {logged}")
    stdout = "\n".join(_error_event(message) for message in events)

    parsed = parse_events(stdout, log, 1, ("429", "usage limit"))

    assert (parsed.error_kind, parsed.raw_error) == ("limit", shown)


def test_run_process_calls_on_line_before_the_child_ends(caplog):
    first, seen, outcome = threading.Event(), [], []
    code = "import time; [print(x, flush=True) or time.sleep(1) for x in ('one','two','three')]"

    def on_line(line):
        seen.append(line)
        first.set()
        raise ValueError("callback broke")

    def work():
        outcome.append(run_process([sys.executable, "-c", code], timeout=30, on_line=on_line))

    thread = threading.Thread(target=work)
    thread.start()
    assert first.wait(5) and thread.is_alive()
    thread.join(30)
    assert outcome[0].stdout.splitlines() == ["one", "two", "three"]
    assert seen == ["one\n", "two\n", "three\n"]
    assert len(caplog.records) == 1


def test_a_descendant_holding_stdout_open_does_not_outlive_the_timeout(monkeypatch):
    c = "import subprocess,sys;subprocess.Popen([sys.executable,'-c','import time;time.sleep(6)'])"
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.run", lambda argv, **kw: completed())
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        run_process(_prints("", then=c), timeout=2)
    assert time.monotonic() - started < 5


def test_run_opencode_sends_step_texts_from_json_lines():
    lines = event_lines("denied_edit.jsonl").splitlines()
    texts = []

    def run(argv, *, on_line, **kwargs):
        for line in lines:
            on_line(line)
        return completed('{"type":"text","part":{"text":"done"}}')

    result = run_opencode(
        ["opencode", "run"], timeout_s=5, run=run, on_step=lambda text, **_: texts.append(text)
    )
    assert result.text == "done" and {"Thinking", "Reading x.txt", "Asking a helper"} <= set(texts)


# Captured from OpenCode 1.19.6 while a local stand-in model ran `sleep 12`: OpenCode's JSON says
# nothing until the tool has ended.
_ASKED = (
    "timestamp=2026-12-30T17:00:09.617Z level=INFO run=f360b78b message=evaluated permission=bash "
    'pattern="sleep 12" action.permission=* action.action={} action.pattern=*\n'
)
_ENDED = '{"type":"tool_use","part":{"tool":"bash","state":{"input":{"command":"sleep 12"}}}}'


def test_a_tool_counts_as_running_from_opencodes_log_until_its_step_ends():
    seen = []

    def run(argv, *, on_line, on_log, on_exit, **kwargs):
        on_line('{"type":"step_start"}')
        on_log(_ASKED.format("deny"))
        on_log(_ASKED.format("allow"))
        on_line(_ENDED)
        on_line('{"type":"step_finish","part":{}}')
        on_exit()
        return completed('{"type":"text","part":{"text":"done"}}')

    def on_step(text, running=None):
        seen.append((text, running))

    run_opencode(["opencode", "run"], timeout_s=5, run=run, on_step=on_step)
    assert seen == [
        ("Thinking", None),
        ("Running a tool", True),
        ("Running a command", None),
        ("", False),
        ("", False),
    ]


def test_run_process_hands_over_its_log_and_says_when_the_process_has_gone():
    seen = []
    code = "import sys; print('a log line', file=sys.stderr)"
    run_process(
        [sys.executable, "-c", code],
        timeout=30,
        on_log=seen.append,
        on_exit=lambda: seen.append("gone"),
    )
    assert sorted(seen) == ["a log line\n", "gone"]


def test_a_failing_on_step_callback_does_not_stop_the_run(caplog):
    def run(argv, *, on_line, **kwargs):
        for _ in range(2):
            on_line('{"type":"step_start"}')
        return completed('{"type":"text","part":{"text":"done"}}')

    result = run_opencode(["opencode", "run"], timeout_s=5, run=run, on_step=lambda text: 1 / 0)
    assert result.text == "done" and len(caplog.records) == 1


def test_a_result_keeps_the_raw_output_of_a_finished_run():
    out = event_lines("success.jsonl")
    fake = FakeRun(result=completed(out, "log line\n"))
    result = run_opencode(["opencode", "run"], timeout_s=5, run=fake)
    assert (result.stdout, result.stderr) == (out, "log line\n")


def test_a_timed_out_run_keeps_what_it_printed_before_it_was_killed(monkeypatch):
    def never_finishes(timeout=None):
        raise subprocess.TimeoutExpired(["opencode"], timeout)

    process = _fake_process(4242, never_finishes, "half an answer\n")
    process.stderr = io.StringIO("slow model\n")
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed())
    result = run_opencode(["opencode", "run"], timeout_s=5)
    assert result == RunResult("", "other", "timeout")
    assert (result.stdout, result.stderr) == ("half an answer\n", "slow model\n")


def _engine_run(monkeypatch, **request):
    """Run the engine with a fake OpenCode; return its result, the argv and the other options."""
    from gitkeeper.relay import opencode
    from gitkeeper.relay.engine import Run

    calls = []

    def fake(argv, **options):
        calls.append((argv, options))
        options["on_step"]("Thinking")
        return RunResult("done", "none", "")

    monkeypatch.setattr(opencode, "run_opencode", fake)
    steps = []
    result = opencode.OpenCodeEngine().run(Run(model="p/m", message="Hi", **request), steps.append)
    assert steps == ["Thinking"]
    ((argv, options),) = calls
    assert result == RunResult("done", "none", "") and result.argv == tuple(argv)
    return argv, options


def test_the_review_permission_table_denies_all_before_allowing_only_reads():
    permission = review_agent_config()["agent"]["gitkeeper-review"]["permission"]
    assert list(permission.items()) == [
        ("*", "deny"),
        ("edit", "deny"),
        ("bash", "deny"),
        ("task", "deny"),
        ("webfetch", "deny"),
        ("websearch", "deny"),
        ("skill", "deny"),
        ("external_directory", "deny"),
        ("read", "allow"),
        ("glob", "allow"),
        ("grep", "allow"),
    ]


def test_the_engine_reviews_with_todays_command_and_read_only_agent(monkeypatch, tmp_path):
    packet = str(tmp_path / "packet.md")

    argv, options = _engine_run(
        monkeypatch,
        directory=tmp_path,
        files=(packet,),
        read_only=True,
        timeout_s=7,
        limit_patterns=("429",),
    )

    start = ["opencode", "run", "-m", "p/m", "--format", "json", "--pure", "--print-logs"]
    agent = ["--agent", "gitkeeper-review"]
    assert argv == [*start, "--dir", str(tmp_path), *agent, "Hi", "-f", packet]
    assert (options["timeout_s"], options["limit_patterns"]) == (7, ("429",))
    assert json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8")) == {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            "gitkeeper-review": {
                "description": "GitKeeper autopilot reviewer: reads the packet, changes nothing.",
                "mode": "primary",
                "permission": {
                    "*": "deny",
                    "edit": "deny",
                    "bash": "deny",
                    "task": "deny",
                    "webfetch": "deny",
                    "websearch": "deny",
                    "skill": "deny",
                    "external_directory": "deny",
                    "read": "allow",
                    "glob": "allow",
                    "grep": "allow",
                },
            }
        },
    }


def test_the_engine_works_with_todays_command_and_writes_no_agent(monkeypatch, tmp_path):
    argv, _options = _engine_run(monkeypatch, directory=tmp_path)

    start = ["opencode", "run", "-m", "p/m", "--format", "json", "--pure", "--print-logs"]
    assert argv == [*start, "--dir", str(tmp_path), "--auto", "Hi"]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("installed", "problem"), [("1.19.6", ""), ("2.0.0", "found 2.0.0")])
def test_the_engine_says_why_the_installed_opencode_cannot_run(monkeypatch, installed, problem):
    from gitkeeper.relay import opencode

    monkeypatch.setattr(opencode, "run_process", FakeRun(result=completed(installed)))
    engine = opencode.OpenCodeEngine()

    assert (engine.name, engine.label) == ("opencode", "OpenCode")
    error = engine.version_error()
    assert problem in error and bool(error) == bool(problem)


def test_only_the_opencode_module_starts_opencode():
    source = Path(gitkeeper.__file__).parent
    users = {
        path.name
        for path in source.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        for name in ("id", "attr", "name")
        if getattr(node, name, None) in ("build_argv", "run_opencode")
    }
    assert users == {"opencode.py"}


def test_a_run_passes_its_environment_on_and_never_shows_it(monkeypatch, tmp_path):
    from gitkeeper.relay.engine import Run

    env = {"GH_TOKEN": "secret"}
    _argv, options = _engine_run(monkeypatch, directory=tmp_path, env=env)

    assert options["env"] == env
    assert "secret" not in repr(Run("p/m", "Hi", tmp_path, env=env))
