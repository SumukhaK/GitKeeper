"""The shared base for engines that run a coding-tool CLI (ADR 0004)."""

from __future__ import annotations

import re
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial

from gitkeeper.relay.engine import EngineStatus, Run, RunResult
from gitkeeper.relay.opencode import _safe, run_model, run_process

_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_VERSION_TIMEOUT_S = 30


class CliEngine:
    """Runs a model through a CLI that reads the prompt on stdin and prints lines."""

    name = ""
    executable = ""
    label = ""
    min_version: tuple[int, ...] = ()
    extra_limit_patterns: tuple[str, ...] = ()
    login_hint = ""
    install_url = ""
    review_only = False
    reports_steps = False  # Set it when `step` returns texts.
    failed_start_means_missing = False  # For a tool that another program starts.

    def argv(self, request: Run) -> list[str]:
        raise NotImplementedError

    def parse(
        self, stdout: str, stderr: str, exit_code: int, limit_patterns: Sequence[str]
    ) -> RunResult:
        raise NotImplementedError

    def version_argv(self) -> list[str]:
        return [self.executable, "--version"]

    def environment(self, env: Mapping[str, str] | None) -> Mapping[str, str] | None:
        """What every process of this engine gets; None is GitKeeper's own environment."""
        return env

    def stop_when(self, line: str) -> bool:
        return False

    def step(self, line: str) -> str:
        """Turn an output line into a live step, or an empty string."""
        return ""

    def prepare(self, request: Run) -> None:
        return None

    def run(self, request: Run, on_step: Callable[..., None] | None = None) -> RunResult:
        return run_model(partial(self._run, request, on_step), by_hand=request.by_hand)

    def _run(
        self, request: Run, on_step: Callable[..., None] | None, cut: threading.Event
    ) -> RunResult:
        return self._execute(request, self.argv(request), on_step, cut)

    def _execute(
        self,
        request: Run,
        argv: list[str],
        on_step: Callable[..., None] | None,
        cut: threading.Event,
    ) -> RunResult:
        warned = [False]

        def send_step(line: str) -> None:
            if text := self.step(line):
                _safe(on_step, text, warned)

        def send_running(running: bool) -> None:
            if on_step is not None and not self.reports_steps:
                _safe(partial(on_step, running=running), "", warned)

        send_running(True)
        try:
            done = run_process(
                argv,
                input=request.message,
                timeout=request.timeout_s,
                env=self.environment(request.env),
                cut=cut,
                on_line=send_step if on_step is not None else None,
                stop_when=self.stop_when,
                on_exit=partial(send_running, False),
            )
        except subprocess.TimeoutExpired as expired:
            stdout, stderr = expired.output or "", expired.stderr or ""
            usage = self.parse(stdout, stderr, 1, ()).usage  # The tokens were used all the same.
            return RunResult("", "other", "timeout", usage, stdout, stderr, tuple(argv))
        result = self.parse(done.stdout, done.stderr, done.returncode, request.limit_patterns)
        result = replace(result, stdout=done.stdout, stderr=done.stderr, argv=tuple(argv))
        if result.error_kind != "other" or cut.is_set():
            return result
        unsupported = self.version_error(cut=cut)
        return replace(result, text="", raw_error=unsupported) if unsupported else result

    def _version_status(
        self, cut: threading.Event | None = None, broken: EngineStatus | None = None
    ) -> EngineStatus:
        missing = EngineStatus(False, "", f"{self.label} is not installed.")
        unreadable = broken or missing
        try:
            done = run_process(
                self.version_argv(),
                timeout=_VERSION_TIMEOUT_S,
                cut=cut,
                env=self.environment(None),
            )
        except OSError:
            return missing
        except subprocess.TimeoutExpired:
            return unreadable
        if done.returncode != 0:
            return missing if self.failed_start_means_missing else unreadable
        found = _VERSION.search(done.stdout)
        if found is None:
            return unreadable
        version = found.group(0)
        if tuple(map(int, found.groups())) < self.min_version:
            minimum = ".".join(str(part) for part in self.min_version)
            return EngineStatus(
                True,
                version,
                f"GitKeeper needs {self.label} {minimum} or later; found {version}.",
                outdated=True,
            )
        return EngineStatus(True, version, "")

    def detect(self) -> EngineStatus:
        broken = EngineStatus(True, "", f"{self.label} is installed but its version is unreadable.")
        return self._version_status(broken=broken)

    def version_error(self, cut: threading.Event | None = None) -> str:
        """Why the installed tool cannot run, or an empty string."""
        return self._version_status(cut).error
