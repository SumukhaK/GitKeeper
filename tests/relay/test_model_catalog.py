import subprocess
from pathlib import Path

import pytest

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.model_catalog import Catalog, list_models

# Recorded from `opencode models opencode-go` (OpenCode CLI 1.19.6, 2026-12-02):
# exit 0, empty stderr, one model ID per line, the CLI's order kept as-is.
# `opencode models` with no provider prints every signed-in provider the same way.
FIXTURE = Path(__file__).parent / "fixtures" / "opencode" / "models_go.txt"


class FakeRun:
    def __init__(
        self, stdout="", stderr="", exit_code=0, error=None, version="1.19.6", version_exit=0
    ):
        self.argv = None
        self.timeout = None
        self.completed = subprocess.CompletedProcess([], exit_code, stdout, stderr)
        self.version = version
        self.version_exit = version_exit
        self.error = error

    def __call__(self, argv, **kwargs):
        self.argv = argv
        self.timeout = kwargs["timeout"]
        if argv[-1] == "--version":
            return subprocess.CompletedProcess(argv, self.version_exit, self.version, "")
        if self.error is not None:
            raise self.error
        return self.completed


def test_runs_the_argument_list_with_the_timeout() -> None:
    run = FakeRun(stdout="opencode-go/a-x\n")
    list_models(run=run, timeout_s=7)
    assert run.argv == ["opencode", "models"]
    assert isinstance(run.argv, list)
    assert run.timeout == 7


def test_the_recorded_go_plan_fixture_becomes_the_catalog() -> None:
    catalog = list_models(run=FakeRun(stdout=FIXTURE.read_text(encoding="utf-8")))
    assert catalog.error == ""
    assert catalog.models[0] == "opencode-go/beam-contributor"
    assert catalog.models[-1] == "opencode-go/step-5"
    assert len(catalog.models) == 29
    for model in AutopilotConfig.review_models + AutopilotConfig.worker_models:
        assert model in catalog.models


def test_keeps_every_provider_and_drops_claude_fable_and_non_id_lines_in_cli_order() -> None:
    stdout = (
        "Available models\n\n"
        "opencode-go/b-x\n"
        "anthropic/claude-sonnet-4-5\n"
        "opencode-go/claude-fable-x\n"
        "openrouter/anthropic/claude-sonnet-4.5\n"
        "ollama/qwen3-coder:30b\n"
        "opencode-go/a-x\n"
        "opencode-go/\n"
        "/orphan\n"
    )
    catalog = list_models(run=FakeRun(stdout=stdout))
    assert catalog.models == (
        "opencode-go/b-x",
        "anthropic/claude-sonnet-4-5",
        "openrouter/anthropic/claude-sonnet-4.5",
        "ollama/qwen3-coder:30b",
        "opencode-go/a-x",
    )


def test_providers_are_the_distinct_prefixes_in_first_seen_order() -> None:
    catalog = Catalog(
        (
            "opencode-go/b-x",
            "anthropic/claude-sonnet-4-5",
            "openrouter/anthropic/claude-sonnet-4.5",
            "opencode-go/a-x",
            "ollama/qwen3-coder:30b",
        )
    )
    assert catalog.providers() == ("opencode-go", "anthropic", "openrouter", "ollama")
    assert Catalog().providers() == ()


@pytest.mark.parametrize(
    "stderr,expected",
    [
        ("You are not logged in to OpenCode Go.", "You are not logged in to OpenCode Go."),
        ("", "exit code 2"),
    ],
)
def test_a_failed_run_returns_no_models_and_the_error_text(stderr, expected) -> None:
    catalog = list_models(run=FakeRun(stdout="opencode-go/a-x\n", stderr=stderr, exit_code=2))
    assert catalog == Catalog((), expected)


def test_a_timeout_returns_no_models_and_the_timeout_error() -> None:
    catalog = list_models(run=FakeRun(error=subprocess.TimeoutExpired("opencode", 30)))
    assert catalog == Catalog((), "timeout")


def test_opencode_2_is_rejected_before_the_models_command() -> None:
    run = FakeRun(stdout="opencode-go/a-x\n", version="2.0.22")

    catalog = list_models(run=run)

    assert catalog == Catalog((), "GitKeeper needs OpenCode 1.x; found 2.0.22.")
    assert run.argv == ["opencode", "--version"]


def test_an_unreadable_version_is_rejected_before_the_models_command() -> None:
    run = FakeRun(stdout="opencode-go/a-x\n", version="not a version")

    catalog = list_models(run=run)

    assert catalog == Catalog(
        (), "GitKeeper needs OpenCode 1.x; could not read the installed version."
    )
    assert run.argv == ["opencode", "--version"]


def test_a_failing_version_command_is_not_read_as_a_version() -> None:
    run = FakeRun(stdout="opencode-go/a-x\n", version="1.19.6", version_exit=1)

    catalog = list_models(run=run)

    assert catalog == Catalog(
        (), "GitKeeper needs OpenCode 1.x; could not read the installed version."
    )
