"""The shared base for engines that run a coding-tool CLI (ADR 0004)."""

from __future__ import annotations

import json
import re
import subprocess
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from typing import Any

from gitkeeper.relay.engine import EngineStatus, Run, RunResult
from gitkeeper.relay.opencode import _safe, run_model, run_process

_STATUS_BEFORE = r"(?<![\w.:/#-])(?<!line )"
_STATUS_AFTER = r"(?![\w./-])"
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_VERSION_TIMEOUT_S = 30


def json_lines(text: str) -> Iterable[dict[str, Any]]:
    for line in text.split("\n"):  # splitlines() also cuts at U+2028, which JSON may hold.
        try:
            value = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict):
            yield value


def matches_limit(pattern: str, text: str, status_codes: set[int]) -> bool:
    """A status pattern matches a structured code or a standalone number; words match whole."""
    if pattern.isdigit():
        if int(pattern) in status_codes:
            return True
        regex = _STATUS_BEFORE + re.escape(pattern) + _STATUS_AFTER
    else:
        regex = r"(?<!\w)" + re.escape(pattern) + r"(?!\w)"
    return re.search(regex, text, re.IGNORECASE) is not None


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

    def run(self, request: Run, on_step: Callable[[str], None] | None = None) -> RunResult:
        return run_model(partial(self._run, request, on_step))

    def _run(
        self, request: Run, on_step: Callable[[str], None] | None, cut: threading.Event
    ) -> RunResult:
        argv = self.argv(request)
        warned = [False]

        def send_step(line: str) -> None:
            if text := self.step(line):
                _safe(on_step, text, warned)

        try:
            done = run_process(
                argv,
                input=request.message,
                timeout=request.timeout_s,
                env=self.environment(request.env),
                cut=cut,
                on_line=send_step if on_step is not None else None,
                stop_when=self.stop_when,
            )
        except subprocess.TimeoutExpired:
            return RunResult("", "other", "timeout")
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
