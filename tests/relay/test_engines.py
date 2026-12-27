import pytest

from gitkeeper.relay import engines
from gitkeeper.relay.config import AutopilotConfig, ConfigError
from gitkeeper.relay.opencode import OpenCodeEngine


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
