"""What GitKeeper asks of a coding tool that runs a model, and what it gets back."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class RunUsage:
    """Tokens and estimated cost the engine reported for one run."""

    input: int
    output: int
    reasoning: int
    cache_read: int
    cache_write: int
    cost: float | None


@dataclass(frozen=True)
class EngineStatus:
    """Whether an engine's CLI is installed, and the version it printed."""

    installed: bool
    version: str
    error: str
    outdated: bool = False

    @property
    def state(self) -> str:
        """missing, ready, update or repair; never decided from the error text."""
        if not self.installed:
            return "missing"
        if not self.error:
            return "ready"
        return "update" if self.outdated else "repair"


@dataclass(frozen=True)
class RunResult:
    text: str
    error_kind: str
    raw_error: str
    usage: RunUsage | None = None
    # The command and what it printed, for the run archive only; often long.
    stdout: str = field(default="", compare=False, repr=False)
    stderr: str = field(default="", compare=False, repr=False)
    argv: tuple[str, ...] = field(default=(), compare=False, repr=False)


@dataclass(frozen=True)
class Run:
    """One model run, in words that fit every engine."""

    model: str
    message: str
    directory: Path
    files: tuple[str, ...] = ()
    read_only: bool = False
    timeout_s: int = 900
    limit_patterns: tuple[str, ...] = ()
    env: Mapping[str, str] | None = field(default=None, repr=False)  # May hold a token.
    by_hand: bool = False  # The owner asked for this one run, so it may start after Stop.

    def __post_init__(self) -> None:
        if self.read_only and self.env and "GH_TOKEN" in self.env:
            raise ValueError("A read-only run must not receive the worker token.")


class Engine(Protocol):
    """A coding tool that can run a model."""

    name: str
    label: str
    extra_limit_patterns: tuple[str, ...]  # Joined with the config's for runs on this engine.
    review_only: bool  # It cannot build or fix.
    reports_steps: bool  # It says what the model does while it runs.

    def prepare(self, request: Run) -> None:
        """Write this engine's own config, before a review folder is fingerprinted."""
        ...

    def run(self, request: Run, on_step: Callable[..., None] | None = None) -> RunResult:
        """`on_step` gets a step's text, and `running` when a silent stretch begins or ends."""
        ...

    def version_error(self) -> str:
        """Why the installed tool cannot run, or an empty string."""
        ...

    def detect(self) -> EngineStatus:
        """What `--version` says about this engine, for a worker thread to show."""
        ...
