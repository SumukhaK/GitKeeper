import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.opencode import (
    RunResult,
    build_argv,
    log_unmatched,
    parse_events,
    run_opencode,
    run_process,
)

FIXTURES = Path(__file__).parent / "fixtures" / "opencode"
LIMIT_PATTERNS = AutopilotConfig().limit_patterns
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


def _fake_process(pid, communicate):
    process = subprocess.Popen.__new__(subprocess.Popen)
    process.pid = pid
    process.returncode = 0
    process.communicate = communicate
    return process


def test_build_argv_returns_argument_list_without_a_shell():
    expected = "opencode run -m opencode/beam-free --format json --pure --dir C:\\work\\pr"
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
    assert result == RunResult("PONG", "none", "")


def test_parse_events_with_file_fixture_yields_its_final_text():
    result = parse_events(event_lines("with_file.jsonl"), "", 0, LIMIT_PATTERNS)
    assert result == RunResult("GitKeeper is piloting an integration with OpenCode.", "none", "")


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
    assert result == RunResult("PONG", "none", "")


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
    assert result == RunResult("PONG", "none", "")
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
    process = _fake_process(4242, lambda timeout=None: (event_lines("success.jsonl"), ""))
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **kw: process)
    result = run_opencode(["opencode", "run"], timeout_s=5, run=None)
    assert result == RunResult("PONG", "none", "")


def test_default_runner_kills_process_tree_on_timeout(monkeypatch):
    def never_finishes(timeout=None):
        raise subprocess.TimeoutExpired(["opencode"], timeout)

    process = _fake_process(4242, never_finishes)
    kills = []

    def fake_kill(argv, **kwargs):
        kills.append(argv)
        return completed()

    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.Popen", lambda argv, **kw: process)
    monkeypatch.setattr("gitkeeper.relay.opencode.subprocess.run", fake_kill)
    result = run_opencode(["opencode", "run"], timeout_s=5, run=None)
    assert result == RunResult("", "other", "timeout")
    assert kills == [["taskkill", "/T", "/F", "/PID", "4242"]]


def test_run_opencode_forwards_limit_error_from_parser():
    content = json.dumps(
        {"type": "error", "error": {"name": "UnknownError", "data": {"message": GO_ERROR}}}
    )
    fake = FakeRun(result=completed(content, "", 1))
    result = run_opencode(["opencode"], timeout_s=5, run=fake, limit_patterns=("410",))
    assert result.error_kind == "limit"


def test_log_unmatched_appends_other_errors_with_a_timestamp(tmp_path):
    path = tmp_path / "opencode-errors.log"
    first = RunResult("", "other", "boom")
    second = RunResult("", "other", "kaput")
    log_unmatched(first, path, now=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
    log_unmatched(second, path, now=lambda: datetime(2026, 12, 2, tzinfo=timezone.utc))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "2026-12-01" in lines[0] and "boom" in lines[0]
    assert "2026-12-02" in lines[1] and "kaput" in lines[1]


def test_log_unmatched_ignores_none_and_limit_results(tmp_path):
    path = tmp_path / "opencode-errors.log"
    log_unmatched(RunResult("PONG", "none", ""), path)
    log_unmatched(RunResult("", "limit", GO_ERROR), path)
    assert not path.exists()


@pytest.mark.parametrize("name", ["success", "unknown_model", "denied_edit", "with_file"])
def test_all_a1_fixtures_are_used(name):
    assert (FIXTURES / f"{name}.jsonl").exists()


def test_run_process_resolves_the_command_shim(monkeypatch):
    seen = {}

    class Process:
        pid = 1
        returncode = 0

        def communicate(self, timeout=None):
            return "ok", ""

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
