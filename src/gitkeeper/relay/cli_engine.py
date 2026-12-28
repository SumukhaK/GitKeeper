"""The shared base for engines that run a coding-tool CLI (ADR 0004)."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Any

from gitkeeper.relay.engine import Run, RunResult
from gitkeeper.relay.opencode import run_process

_STATUS_BEFORE = r"(?<![\w.:/#-])(?<!line )"
_STATUS_AFTER = r"(?![\w./-])"
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_VERSION_TIMEOUT_S = 30


def json_lines(text: str) -> Iterable[dict[str, Any]]:
    for line in text.splitlines():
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

    def argv(self, request: Run) -> list[str]:
        raise NotImplementedError

    def parse(
        self, stdout: str, stderr: str, exit_code: int, limit_patterns: Sequence[str]
    ) -> RunResult:
        raise NotImplementedError

    def stop_when(self, line: str) -> bool:
        return False

    def prepare(self, request: Run) -> None:
        return None

    def run(self, request: Run, on_step: Callable[[str], None] | None = None) -> RunResult:
        argv = self.argv(request)
        try:
            done = run_process(
                argv,
                input=request.message,
                timeout=request.timeout_s,
                env=request.env,
                stop_when=self.stop_when,
            )
        except subprocess.TimeoutExpired:
            return RunResult("", "other", "timeout")
        result = self.parse(done.stdout, done.stderr, done.returncode, request.limit_patterns)
        result = replace(result, stdout=done.stdout, stderr=done.stderr, argv=tuple(argv))
        if result.error_kind != "other":
            return result
        unsupported = self.version_error()
        return replace(result, text="", raw_error=unsupported) if unsupported else result

    def version_error(self) -> str:
        """Why the installed tool cannot run, or an empty string."""
        missing = f"{self.label} is not installed."
        try:
            done = run_process([self.executable, "--version"], timeout=_VERSION_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired):
            return missing
        if done.returncode != 0:
            return missing
        found = _VERSION.search(done.stdout)
        if found is None:
            return missing
        if tuple(map(int, found.groups())) < self.min_version:
            minimum = ".".join(str(part) for part in self.min_version)
            return f"GitKeeper needs {self.label} {minimum} or later; found {found.group(0)}."
        return ""
