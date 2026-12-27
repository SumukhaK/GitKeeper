import pytest

from gitkeeper.relay import engines
from gitkeeper.relay.config import AutopilotConfig, ConfigError
from gitkeeper.relay.ladder import short_name
from gitkeeper.relay.opencode import OpenCodeEngine
from tests.relay.argv_engine import OtherEngine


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
        ask("sarvam-code:sarvam-105b")
    assert str(error.value) == "Unknown engine 'sarvam-code' in sarvam-code:sarvam-105b."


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
