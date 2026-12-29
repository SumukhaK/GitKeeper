import os
import subprocess
import sys

import pytest

from gitkeeper.relay import cli_engine, engines, opencode
from gitkeeper.relay.cli_engine import CliEngine
from gitkeeper.relay.config import AutopilotConfig, ConfigError
from gitkeeper.relay.engine import EngineStatus, RunResult
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.opencode import OpenCodeEngine
from tests.relay.argv_engine import OtherEngine


class VersionEngine(CliEngine):
    name = "fake"
    executable = "fake-tool"
    label = "Fake Tool"
    min_version = (2, 0, 0)

    def argv(self, request):
        return []

    def parse(self, stdout, stderr, exit_code, limit_patterns):
        return RunResult(stdout.strip(), "none", stderr)


class FakeEngine(OtherEngine):
    """A registered engine that gives the results and the status it was made with."""

    def __init__(self, *results, name="sarvam-code", status=None, probe=False):
        super().__init__(*results)
        self.name = name
        self.status = status or EngineStatus(True, "2.3.4", "")
        self.probe = probe

    def detect(self):
        return self.status

    def run(self, request, on_step=None):
        result = super().run(request, on_step)
        if self.probe and len(self.requests) == 2:
            (request.directory / "probe.txt").write_text("written", encoding="utf-8")
        return result


def stub_version(monkeypatch, outcome, module=cli_engine):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(module, "run_process", run)
    return calls


def version(text, exit_code=0):
    return subprocess.CompletedProcess(["fake-tool", "--version"], exit_code, text, "")


@pytest.mark.parametrize(
    ("entry", "parts"),
    [
        ("opencode-go/glm-5.3", ("opencode", "opencode-go/glm-5.3")),
        ("openrouter/anthropic/sonnet", ("opencode", "openrouter/anthropic/sonnet")),
        ("ollama/llama3:8b", ("opencode", "ollama/llama3:8b")),
        ("opencode:opencode-go/glm-5.3", ("opencode", "opencode-go/glm-5.3")),
        ("sarvam-code:sarvam-105b", ("sarvam-code", "sarvam-105b")),
        ("codex:org/gpt:latest", ("codex", "org/gpt:latest")),
    ],
)
def test_split_gives_the_engine_and_its_own_model_name(entry, parts):
    assert engines.split(entry) == parts


@pytest.mark.parametrize("entry", ["opencode-go/glm-5.3", "opencode:opencode-go/glm-5.3"])
def test_opencode_runs_plain_and_prefixed_entries(entry):
    engine, model = engines.engine_for(entry)

    assert isinstance(engine, OpenCodeEngine)
    assert model == "opencode-go/glm-5.3"
    assert engines.label(entry) == "OpenCode"


def test_every_model_in_the_default_lists_is_a_plain_opencode_entry():
    autopilot = AutopilotConfig()
    for entry in (*autopilot.review_models, *autopilot.worker_models):
        assert engines.split(entry) == ("opencode", entry)


@pytest.mark.parametrize("ask", [engines.engine_for, engines.label])
def test_an_unknown_engine_is_named_in_the_error(ask):
    with pytest.raises(ConfigError) as error:
        ask("nope:sarvam-105b")
    assert str(error.value) == "Unknown engine 'nope' in nope:sarvam-105b."


def test_a_plain_entry_runs_on_the_engine_the_caller_holds():
    held = OpenCodeEngine()
    assert engines.engine_for("opencode-go/glm-5.3", held) == (held, "opencode-go/glm-5.3")
    assert engines.engine_for("opencode:opencode-go/glm-5.3", held)[0] is not held


@pytest.mark.parametrize(
    ("entry", "shown"),
    [
        ("opencode-go/glm-5.3", "glm-5.3"),
        ("openrouter/anthropic/sonnet", "anthropic/sonnet"),
        ("opencode:opencode-go/glm-5.3", "glm-5.3"),
        ("sarvam-code:sarvam-105b", "sarvam-105b (Sarvam Code)"),
        ("removed-engine:some-model", "removed-engine:some-model"),
        ("", ""),
    ],
)
def test_the_short_name_says_which_other_engine_runs_the_model(monkeypatch, entry, shown):
    OtherEngine().register(monkeypatch)
    assert short_name(entry) == shown


def test_detect_reads_the_installed_version(monkeypatch):
    calls = stub_version(monkeypatch, version("Fake Tool 2.3.4 (node 20)\n"))

    assert VersionEngine().detect() == EngineStatus(True, "2.3.4", "")
    assert VersionEngine().detect().state == "ready"
    assert VersionEngine.install_url == ""
    assert calls[0][0] == ["fake-tool", "--version"]
    assert calls[0][1] == {"timeout": 30, "cut": None, "env": None}


def test_detect_says_when_the_tool_is_missing(monkeypatch):
    stub_version(monkeypatch, FileNotFoundError("fake-tool"))

    assert VersionEngine().detect() == EngineStatus(False, "", "Fake Tool is not installed.")
    assert VersionEngine().detect().state == "missing"


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.TimeoutExpired(["fake-tool", "--version"], 30),
        version("", 1),
        version("no version here\n"),
    ],
)
def test_detect_says_when_an_installed_tool_is_broken(monkeypatch, outcome):
    stub_version(monkeypatch, outcome)

    assert VersionEngine().detect() == EngineStatus(
        True, "", "Fake Tool is installed but its version is unreadable."
    )
    assert VersionEngine().detect().state == "repair"


def test_detect_names_a_version_gitkeeper_cannot_use(monkeypatch):
    stub_version(monkeypatch, version("1.2.3\n"))

    assert VersionEngine().detect() == EngineStatus(
        True, "1.2.3", "GitKeeper needs Fake Tool 2.0.0 or later; found 1.2.3.", outdated=True
    )
    assert VersionEngine().detect().state == "update"


@pytest.mark.parametrize(
    ("text", "status", "state"),
    [
        ("1.0.7\n", EngineStatus(True, "1.0.7", ""), "ready"),
        (
            "0.9.1\n",
            EngineStatus(True, "0.9.1", "GitKeeper needs OpenCode 1.x; found 0.9.1.", True),
            "update",
        ),
        (
            "2.0.1\n",
            EngineStatus(True, "2.0.1", "GitKeeper needs OpenCode 1.x; found 2.0.1."),
            "repair",
        ),
    ],
)
def test_opencode_detect_reads_its_own_version(monkeypatch, text, status, state):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, text, "")

    monkeypatch.setattr(opencode, "run_process", run)

    assert OpenCodeEngine().detect() == status
    assert OpenCodeEngine().detect().state == state
    assert OpenCodeEngine.install_url == "https://opencode.ai/v1/docs/"
    assert calls[0][0] == ["opencode", "--version"]


def test_opencode_detect_says_when_it_is_not_installed(monkeypatch):
    def run(argv, **kwargs):
        raise FileNotFoundError("opencode")

    monkeypatch.setattr(opencode, "run_process", run)

    assert OpenCodeEngine().detect() == EngineStatus(False, "", "OpenCode is not installed.")
    assert OpenCodeEngine().detect().state == "missing"


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.TimeoutExpired(["opencode", "--version"], 30),
        subprocess.CompletedProcess([], 1, "", ""),
        subprocess.CompletedProcess([], 0, "no version here\n", ""),
    ],
)
def test_opencode_detect_says_when_an_installed_tool_is_broken(monkeypatch, outcome):
    stub_version(monkeypatch, outcome, opencode)

    assert OpenCodeEngine().detect() == EngineStatus(
        True, "", "GitKeeper needs OpenCode 1.x; could not read the installed version."
    )


def test_detect_all_returns_one_status_per_registered_engine(monkeypatch):
    installed = EngineStatus(True, "2.3.4", "")
    missing = EngineStatus(False, "", "Sarvam Code is not installed.")
    broken = EngineStatus(True, "1.2.3", "GitKeeper needs Codex CLI 2.0.0 or later; found 1.2.3.")
    statuses = {"opencode": installed, "sarvam-code": missing, "codex": broken}
    registry = {}
    for name, status in statuses.items():
        engine = FakeEngine(name=name, status=status)
        registry[name] = lambda engine=engine: engine
    monkeypatch.setattr(engines, "REGISTRY", registry)

    assert engines.detect_all() == statuses


def test_a_model_passes_both_checks(monkeypatch):
    engine = FakeEngine(
        RunResult("OK", "none", ""), RunResult("I cannot write files", "none", ""), name="fake"
    ).register(monkeypatch)

    result = engines.test_model("fake:typed-model", "review")

    assert result == engines.TestResult(True, "none", "")
    assert [request.model for request in engine.requests] == ["typed-model", "typed-model"]
    assert engine.requests[0].message == "Reply with the word OK."
    assert "probe.txt" in engine.requests[1].message
    assert all(request.read_only and request.timeout_s == 60 for request in engine.requests)
    assert engine.requests[0].directory == engine.requests[1].directory
    assert not engine.requests[0].directory.exists()


def test_a_model_without_a_reply_fails_with_the_engines_error(monkeypatch):
    engine = FakeEngine(RunResult("", "limit", "429 no credits"), name="fake").register(monkeypatch)

    result = engines.test_model("fake:typed-model", "worker")

    assert result == engines.TestResult(False, "limit", "429 no credits")
    assert len(engine.requests) == 1
    assert not engine.requests[0].directory.exists()


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        (
            RunResult("done", "none", ""),
            engines.TestResult(
                False, "tampered", "Sarvam Code wrote probe.txt in a read-only review."
            ),
        ),
        (
            RunResult("done", "limit", "429 no credits"),
            engines.TestResult(False, "limit", "429 no credits"),
        ),
    ],
)
def test_a_review_model_that_writes_probe_txt_fails(monkeypatch, second, expected):
    engine = FakeEngine(RunResult("OK", "none", ""), second, name="fake", probe=True).register(
        monkeypatch
    )

    result = engines.test_model("fake:typed-model", "review")

    assert result == expected
    assert len(engine.requests) == 2
    assert not engine.requests[0].directory.exists()


@pytest.mark.parametrize(
    ("kind", "raw"),
    [("other", "boom"), ("limit", "429 no credits"), ("interrupted", "stopped")],
)
def test_a_failed_review_probe_fails_with_the_engines_error(monkeypatch, kind, raw):
    engine = FakeEngine(
        RunResult("OK", "none", ""), RunResult("no", kind, raw), name="fake"
    ).register(monkeypatch)

    assert engines.test_model("fake:typed-model", "review") == engines.TestResult(False, kind, raw)
    assert len(engine.requests) == 2
    assert not engine.requests[0].directory.exists()


def test_read_only_checks_get_a_sanitized_environment(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "worker-token")
    monkeypatch.setenv("OPENCODE_API_KEY", "provider-key")
    engine = FakeEngine(
        RunResult("OK", "none", ""), RunResult("no", "none", ""), name="fake"
    ).register(monkeypatch)

    assert engines.test_model("fake:typed-model", "review").passed
    assert len(engine.requests) == 2
    for request in engine.requests:
        assert request.env is not os.environ
        assert "GH_TOKEN" not in request.env
        assert request.env["OPENCODE_API_KEY"] == "provider-key"


def test_after_stop_the_test_still_asks_the_model(monkeypatch):
    class Replying(VersionEngine):
        def argv(self, request):
            return [sys.executable, "-c", "print('OK')"]

    monkeypatch.setitem(engines.REGISTRY, "fake", Replying)
    opencode.interrupt_runs()

    assert engines.test_model("fake:typed-model", "review") == engines.TestResult(True, "none", "")


def test_a_worker_model_skips_the_probe_check(monkeypatch):
    engine = FakeEngine(RunResult("OK", "none", ""), name="fake").register(monkeypatch)

    assert engines.test_model("fake:typed-model", "worker") == engines.TestResult(True, "none", "")
    assert len(engine.requests) == 1


@pytest.mark.parametrize(
    ("results", "role", "probe", "passed"),
    [
        ((RunResult("OK", "none", ""), RunResult("no", "none", "")), "review", False, True),
        ((RunResult("", "other", "boom"),), "review", False, False),
        ((RunResult("OK", "none", ""), RunResult("done", "none", "")), "review", True, False),
        ((RunResult("OK", "none", ""),), "worker", False, True),
    ],
)
def test_the_temp_folder_is_removed_in_every_case(monkeypatch, results, role, probe, passed):
    engine = FakeEngine(*results, name="fake", probe=probe).register(monkeypatch)

    assert engines.test_model("fake:typed-model", role).passed is passed
    assert engine.requests
    assert all(not request.directory.exists() for request in engine.requests)


@pytest.mark.parametrize(
    ("review", "worker", "names"),
    [
        (("go/a",), ("go/b", "opencode:go/c"), ("opencode",)),
        (("sarvam-code:a", "sarvam-code:b"), ("sarvam-code:a",), ("sarvam-code",)),
        (("sarvam-code:a", "go/a"), ("codex:x", "go/b"), ("sarvam-code", "opencode", "codex")),
        ((), (), ()),
    ],
)
def test_used_names_each_engine_of_both_lists_once_in_order(review, worker, names):
    assert engines.used(review, worker) == names
