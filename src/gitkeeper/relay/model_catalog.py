"""The OpenCode Go plan's model list."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from gitkeeper.relay.opencode import run_process, version_error

DEFAULT_TIMEOUT_S = 30
_PREFIX = "opencode-go/"


@dataclass(frozen=True)
class Catalog:
    models: tuple[str, ...] = ()
    error: str = ""


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def list_models(
    *,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> Catalog:
    """The Go plan's model IDs in CLI order; on failure, no models and the error text."""
    execute = run_process if run is None else run
    try:
        version = execute(
            ["opencode", "--version"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_s,
        )
        unsupported = version_error(_text(version.stdout) + " " + _text(version.stderr))
        if unsupported:
            return Catalog((), unsupported)
        completed = execute(
            ["opencode", "models", "opencode-go"],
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
        if line.startswith(_PREFIX)
        and len(line) > len(_PREFIX)
        and "claude-fable" not in line.lower()
    )
    return Catalog(models, "")
