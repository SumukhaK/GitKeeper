import json
from pathlib import Path

import pytest

from gitkeeper.relay import engines
from gitkeeper.relay.engine import EngineStatus, Run
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.sarvam_code import SarvamCodeEngine
from tests.relay.test_cli_engine import completed, stub_process

RECORDINGS = Path(__file__).parent / "fixtures" / "sarvam-code"
WSL = ["wsl.exe", "-d", "Ubuntu", "--cd", "/", "--exec"]
SHELL = ["bash", "-lc", 'exec "$@"', "bash"]
START = [*WSL, *SHELL, "systemd-run", "--user", "--scope", "--quiet"]
START += ["-p", "MemoryMax=600M", "-p", "MemorySwapMax=200M", "sarvam-code"]
OPTIONS = [
    'tools.allow=["finish_task"]',
    "tools.file_write=false",
    "tools.tool_search=false",
    "tools.analyse_image=false",
    "tools.view_image=false",
    "tools.web_search=false",
    "web.enabled=false",
    "shell.enabled=false",
    "agents.enabled=false",
    "workflows.enabled=false",
    "memories.enabled=false",
    "mcp.connector_tools=false",
    "rlm.enabled=false",
    "hooks.enabled=false",
    "tasks.enabled=false",
    "skills.tool=false",
]
FREE = """\
               total        used        free      shared  buff/cache   available
Mem:            3915        2807         310           3         1018         {}
Swap:           1024           0        1024
"""


def recorded(name):
    return (RECORDINGS / name).read_text(encoding="utf-8")


def free(megabytes=840):
    return completed(FREE.format(megabytes))


def review(**changes):
    values = dict(model="glm-5.3", message="Review it.", directory=Path("C:/Temp/x"))
    return Run(**{**values, "read_only": True, **changes})


def test_the_exact_command_of_a_review(monkeypatch):
    calls = stub_process(monkeypatch, free(), completed(recorded("success.jsonl")))
    result = SarvamCodeEngine().run(review())
    argv = [*START, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules"]
    argv += ["--skip-git-repo-check", "-s", "read-only", "--permission-mode", "ask"]
    argv += ["-C", "/mnt/c/Temp/x", "-m", "glm-5.3"]
    for option in OPTIONS:
        argv += ["-c", option]
    assert [call[0] for call in calls] == [[*WSL, "free", "-m"], [*argv, "-"]]
    assert calls[0][1]["cut"] is calls[1][1]["cut"] is not None
    assert result.text.endswith("VERDICT: CHANGES_REQUESTED")


def test_a_review_is_read_only():
    argv = SarvamCodeEngine().argv(review())
    assert argv[argv.index("-s") + 1] == "read-only"
    assert {"tools.file_write=false", "shell.enabled=false", OPTIONS[0]} <= set(argv)
    assert not any(word in " ".join(argv) for word in ("dangerously", "yolo", "bypass", "cloud"))
    events = map(json.loads, recorded("denied_write.jsonl").splitlines())
    ended = [event["item"] for event in events if event["type"] == "item.completed"]
    assert [
        (item["type"], item["status"])
        for item in ended
        if item["type"] in ("file_change", "command_execution")
    ] == [("file_change", "failed")] * 2 + [("command_execution", "declined")]


def test_only_sarvam_code_is_kept_out_of_build_and_fix():
    assert SarvamCodeEngine().review_only is True
    assert OpenCodeEngine().review_only is False


def test_the_prompt_holds_the_message_and_the_packet(monkeypatch, tmp_path):
    packet = tmp_path / "packet.md"
    packet.write_text("Packet \u201cone\u201d", encoding="utf-8")
    calls = stub_process(monkeypatch, free(), completed(recorded("success.jsonl")))
    SarvamCodeEngine().run(review(files=(str(packet),)))
    assert calls[1][1]["input"] == "Review it.\n\nPacket \u201cone\u201d"


@pytest.mark.parametrize("env", [None, {"PATH": "p", "WSLENV": "GH_TOKEN"}])
def test_no_process_gets_the_github_token(monkeypatch, env):
    monkeypatch.setenv("PATH", "p")
    monkeypatch.setenv("GH_TOKEN", "t")
    monkeypatch.setenv("WSLENV", "GH_TOKEN")
    calls = stub_process(monkeypatch, free(), completed(), completed("cli 0.69.1"))
    SarvamCodeEngine().run(review(env=env))
    assert len(calls) == 3  # The memory, the review and, as it said nothing, the version.
    for _, options in calls:
        assert options["env"]["PATH"] == "p"
        assert not {"GH_TOKEN", "WSLENV"} & set(options["env"])


def test_a_build_starts_nothing(monkeypatch):
    calls = stub_process(monkeypatch)
    result = SarvamCodeEngine().run(review(read_only=False))
    assert (calls, result.text, result.error_kind) == ([], "", "other")
    assert "only review" in result.raw_error


@pytest.mark.parametrize(
    ("memory", "reason"),
    [
        (free(599), "599 MB"),
        (completed("no table"), "could not be read"),
        (completed(FREE.format(900), returncode=1), "could not be read"),
        (FileNotFoundError("wsl.exe"), "could not be read"),
    ],
)
def test_too_little_memory_gives_the_next_model_its_turn(monkeypatch, memory, reason):
    calls = stub_process(monkeypatch, memory)
    result = SarvamCodeEngine().run(review())
    assert (len(calls), result.text, result.error_kind) == (1, "", "limit")
    assert reason in result.raw_error


def test_closing_during_the_memory_check_is_not_a_usage_limit(monkeypatch):
    stub_process(monkeypatch, InterruptedError("GitKeeper is closing."))
    with pytest.raises(InterruptedError):
        SarvamCodeEngine().run(review())


@pytest.mark.parametrize(
    "output",
    [
        completed(recorded("connector_call.jsonl")),
        completed("", recorded("unknown_model.stderr.txt"), 1),
    ],
)
def test_the_recorded_failures_move_on_to_the_next_model(monkeypatch, output):
    engine = SarvamCodeEngine()
    stub_process(monkeypatch, free(600), output)
    result = engine.run(review(limit_patterns=engine.extra_limit_patterns))
    assert (result.text, result.error_kind) == ("", "limit")


@pytest.mark.parametrize(
    ("outcome", "status", "state"),
    [
        (completed("cli 0.69.1"), EngineStatus(True, "0.69.1", ""), "ready"),
        (completed("cli 0.68.0"), None, "update"),
        (completed("cli"), None, "repair"),
        (completed(returncode=1), None, "missing"),  # No Ubuntu, or no Sarvam Code in it.
        (FileNotFoundError("wsl.exe"), None, "missing"),
    ],
)
def test_the_version_is_read_inside_wsl(monkeypatch, outcome, status, state):
    calls = stub_process(monkeypatch, outcome)
    engine, model = engines.engine_for("sarvam-code:glm-5.3")
    found = engine.detect()
    assert (type(engine), model, found.state) == (SarvamCodeEngine, "glm-5.3", state)
    assert calls[0][0] == [*START, "--version"]
    assert status is None or found == status
    assert (engine.label, engine.login_hint) == (
        "Sarvam Code",
        "wsl -d Ubuntu --exec bash -lc 'sarvam-code login'",
    )
