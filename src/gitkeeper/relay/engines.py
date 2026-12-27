"""The engines GitKeeper knows, and which one a model-list entry names (ADR 0004)."""

from __future__ import annotations

from collections.abc import Callable

from gitkeeper.relay.config import ConfigError
from gitkeeper.relay.engine import Engine
from gitkeeper.relay.opencode import OpenCodeEngine

REGISTRY: dict[str, Callable[[], Engine]] = {OpenCodeEngine.name: OpenCodeEngine}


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
