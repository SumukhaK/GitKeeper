"""The models of every provider OpenCode is signed in to."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from gitkeeper.relay.config import is_model_id
from gitkeeper.relay.opencode import installed_version_error, run_process

DEFAULT_TIMEOUT_S = 30
_DETAILS = re.compile(r"^(\S+/\S+)\s*\n(?=\{)", re.MULTILINE)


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


def seeing_models(
    *, run: Callable[..., subprocess.CompletedProcess[str]] = run_process
) -> frozenset[str]:
    """The signed-in models that OpenCode says can look at pictures; none when it can't say."""
    command = ["opencode", "models", "--verbose"]
    try:
        completed = run(
            command, capture_output=True, text=True, shell=False, timeout=DEFAULT_TIMEOUT_S
        )
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    seeing = set()
    for match in _DETAILS.finditer(completed.stdout or ""):
        try:
            details, _ = json.JSONDecoder().raw_decode(completed.stdout, match.end())
            if details["capabilities"]["input"]["image"] is True:
                seeing.add(match[1])
        except (ValueError, KeyError, TypeError):
            continue
    return frozenset(seeing)
