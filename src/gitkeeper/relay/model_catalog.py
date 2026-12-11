"""The models of every provider OpenCode is signed in to."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from gitkeeper.relay.config import is_model_id
from gitkeeper.relay.opencode import installed_version_error, run_process

DEFAULT_TIMEOUT_S = 30


@dataclass(frozen=True)
class Catalog:
    models: tuple[str, ...] = ()
    error: str = ""

    def providers(self) -> tuple[str, ...]:
        """The distinct provider prefixes, in first-seen order."""
        return tuple(dict.fromkeys(model.partition("/")[0] for model in self.models))


def list_models(
    *,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> Catalog:
    """Every signed-in model ID in CLI order; on failure, no models and the error text."""
    execute = run_process if run is None else run
    unsupported = installed_version_error(execute, timeout_s=timeout_s)
    if unsupported:
        return Catalog((), unsupported)
    try:
        completed = execute(
            ["opencode", "models"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return Catalog((), "timeout")
    if completed.returncode != 0:
        error = completed.stderr.strip() if isinstance(completed.stderr, str) else ""
        return Catalog((), error or f"exit code {completed.returncode}")
    models = tuple(
        line
        for line in (raw.strip() for raw in completed.stdout.splitlines())
        if is_model_id(line) and "claude-fable" not in line.lower()
    )
    return Catalog(models, "")
