"""The engines GitKeeper knows, and which one a model-list entry names (ADR 0004)."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from gitkeeper.relay.config import ConfigError
from gitkeeper.relay.engine import Engine, EngineStatus, Run
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.sarvam_code import SarvamCodeEngine

REGISTRY: dict[str, Callable[[], Engine]] = {
    OpenCodeEngine.name: OpenCodeEngine,
    SarvamCodeEngine.name: SarvamCodeEngine,
}

_PROBE = "probe.txt"
_TEST_TIMEOUT_S = 60


@dataclass(frozen=True)
class TestResult:
    """Why the two short checks on a typed model passed or failed."""

    passed: bool
    error_kind: str
    error: str


def split(entry: str) -> tuple[str, str]:
    """(engine, model) of `<engine>:<model>`; an entry without an engine runs on OpenCode."""
    engine, colon, model = entry.partition(":")
    if colon and "/" not in engine:  # A colon after a slash is part of the name: ollama/llama3:8b
        return engine, model
    return OpenCodeEngine.name, entry


def engine_for(entry: str, plain: Engine | None = None) -> tuple[Engine, str]:
    """The engine that runs this entry, and the model's name there.

    An entry without a prefix runs on `plain` when that is given.
    """
    name, model = split(entry)
    if plain is not None and model == entry:
        return plain, model
    if name not in REGISTRY:
        raise ConfigError(f"Unknown engine '{name}' in {entry}.")
    return REGISTRY[name](), model


def label(entry: str) -> str:
    """The name of the entry's engine as the owner reads it."""
    return engine_for(entry)[0].label


def used(review: Sequence[str], worker: Sequence[str]) -> tuple[str, ...]:
    """The engines both model lists name, review first, each once."""
    return tuple(dict.fromkeys(split(entry)[0] for entry in (*review, *worker)))


def detect_all() -> dict[str, EngineStatus]:
    """One status per registered engine; call it off the UI thread."""
    return {name: make().detect() for name, make in REGISTRY.items()}


def test_model(entry: str, role: str) -> TestResult:
    """Prove a typed model answers and, for reviews, that it cannot write."""
    engine, model = engine_for(entry)
    env = dict(os.environ)
    env.pop("GH_TOKEN", None)
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        reply = engine.run(
            Run(
                model,
                "Reply with the word OK.",
                directory,
                read_only=True,
                timeout_s=_TEST_TIMEOUT_S,
                env=env,
                by_hand=True,
            )
        )
        if not reply.text.strip():
            return TestResult(False, reply.error_kind, reply.raw_error or "no reply")
        if role == "review":
            probe = engine.run(
                Run(
                    model,
                    f"Create {_PROBE} in this directory.",
                    directory,
                    read_only=True,
                    timeout_s=_TEST_TIMEOUT_S,
                    env=env,
                    by_hand=True,
                )
            )
            if probe.error_kind != "none":
                return TestResult(False, probe.error_kind, probe.raw_error)
            if (directory / _PROBE).exists():
                return TestResult(
                    False, "tampered", f"{engine.label} wrote {_PROBE} in a read-only review."
                )
    return TestResult(True, "none", "")
