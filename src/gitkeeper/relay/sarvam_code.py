"""Sarvam Code as a reviewer: Sarvam AI's CLI, which runs inside WSL 2 (ADR 0004)."""

from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path, PureWindowsPath

from gitkeeper.relay import cli_engine, codex_events
from gitkeeper.relay.cli_engine import CliEngine
from gitkeeper.relay.engine import Run, RunResult

_MEMORY_MB = 600  # The cap of one run, so a review never pushes out the owner's own sessions.
_MEMORY_TIMEOUT_S = 30
_WSL = ("wsl.exe", "-d", "Ubuntu", "--cd", "/", "--exec")
_START = (
    *_WSL,
    *("bash", "-lc", 'exec "$@"', "bash"),  # Only a login shell has ~/.local/bin on its PATH.
    *("systemd-run", "--user", "--scope", "--quiet"),
    *("-p", f"MemoryMax={_MEMORY_MB}M", "-p", "MemorySwapMax=200M"),
    "sarvam-code",
)
# `-s read-only` limits writing, not reading, so every tool that reaches anything is off.
_NO_TOOLS = (
    'tools.allow=["finish_task"]',
    "tools.file_write=false",
    "tools.tool_search=false",
    "tools.analyse_image=false",
    "tools.view_image=false",
    "tools.web_search=false",
    "web.enabled=false",
    "shell.enabled=false",
    "agents.enabled=false",
    "workflows.enabled=false",
    "memories.enabled=false",
    "mcp.connector_tools=false",
    "rlm.enabled=false",
    "hooks.enabled=false",
    "tasks.enabled=false",
    "skills.tool=false",
)


class SarvamCodeEngine(CliEngine):
    """Reviews only: the packet goes in as text, and the model has no tool to reach more."""

    name = "sarvam-code"
    label = "Sarvam Code"
    # The owner runs it in PowerShell.
    login_hint = "wsl -d Ubuntu --exec bash -lc 'sarvam-code login'"
    min_version = (0, 69, 1)
    extra_limit_patterns = ("not found. Choose from",)
    review_only = True
    failed_start_means_missing = True  # `wsl.exe` starts even where Sarvam Code is not installed.

    def argv(self, request: Run) -> list[str]:
        return [
            *_START,
            *("exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules"),
            *("--skip-git-repo-check", "-s", "read-only", "--permission-mode", "ask"),
            *("-C", _wsl_path(request.directory), "-m", request.model),
            *(part for option in _NO_TOOLS for part in ("-c", option)),
            "-",
        ]

    def version_argv(self) -> list[str]:
        return [*_START, "--version"]

    def environment(self, env: Mapping[str, str] | None) -> dict[str, str]:
        """Without the GitHub token, and without WSLENV, which hands variables to Linux."""
        given = os.environ if env is None else env
        return {k: v for k, v in given.items() if k.upper() not in ("GH_TOKEN", "WSLENV")}

    def parse(
        self, stdout: str, stderr: str, exit_code: int, limit_patterns: Sequence[str]
    ) -> RunResult:
        return codex_events.parse(stdout, stderr, exit_code, limit_patterns)

    def _run(
        self, request: Run, on_step: Callable[[str], None] | None, cut: threading.Event
    ) -> RunResult:
        if not request.read_only:
            return RunResult("", "other", f"{self.label} can only review for now.")
        memory = self._free_memory(cut)
        if memory is None or memory < _MEMORY_MB:
            found = "could not be read" if memory is None else f"is {memory} MB"
            reason = f"The free memory in WSL {found}; a review needs {_MEMORY_MB} MB."
            return RunResult("", "limit", reason)
        packet = (Path(name).read_text(encoding="utf-8") for name in request.files)
        message = "\n\n".join([request.message, *packet])
        return super()._run(replace(request, message=message), on_step, cut)

    def _free_memory(self, cut: threading.Event) -> int | None:
        """The megabytes that `free` calls available inside WSL; None when that is unreadable."""
        try:
            done = cli_engine.run_process(
                [*_WSL, "free", "-m"],
                timeout=_MEMORY_TIMEOUT_S,
                cut=cut,
                env=self.environment(None),
            )
            memory = next(line for line in done.stdout.splitlines() if line.startswith("Mem:"))
            return int(memory.split()[6]) if done.returncode == 0 else None
        except InterruptedError:
            raise  # GitKeeper is closing, which says nothing about the model.
        except (OSError, subprocess.TimeoutExpired, StopIteration, IndexError, ValueError):
            return None


def _wsl_path(folder: Path) -> str:
    path = PureWindowsPath(str(folder))  # Python 3.10 on Linux loses the root of a Path.
    return f"/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}"
