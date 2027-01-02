"""Sarvam Code as a reviewer or worker: Sarvam AI's CLI, which runs inside WSL 2 (ADR 0004)."""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path, PureWindowsPath

from gitkeeper.relay import cli_engine, codex_events
from gitkeeper.relay.cli_engine import CliEngine
from gitkeeper.relay.engine import Run, RunResult

_MEMORY_MB = 600  # The cap of one review, so it never pushes out the owner's own sessions.
_BUILD_MEMORY_MB = 1200  # A build runs tools, tests and package installs, so it needs more.
_MEMORY_TIMEOUT_S = 30
_SETUP_TIMEOUT_S = 300
_SECRETS = ("GH_TOKEN", "GITHUB_TOKEN", "WSLENV")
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
# The reviewer's off-switches without file, shell and tool setup, plus network for installs.
_BUILD_OPTIONS = (
    "sandbox_workspace_write.network_access=true",
    *_NO_TOOLS[5:7],
    *_NO_TOOLS[8:],
)
_HOOKS_OFF = ("-c", "core.hooksPath=/dev/null")
_COMMIT_ARGS = (
    *_HOOKS_OFF,
    *("-c", "commit.gpgsign=false", "-c", "user.name=GitKeeper"),
    *("-c", "user.email=gitkeeper@localhost", "commit", "--no-verify", "-m"),
)
_BUILD_SHELL = 'export UV_CACHE_DIR="$1/.cache/uv"; shift; exec "$@"'
_WORKSPACE_NOTE = (
    "`.git` in this clone is read-only. Do not commit or push; GitKeeper commits your changes. "
    "Put a virtual environment in `.venv`.\n\n"
    "While you work and at the end, run only the tests of the files you change, and only after "
    "you have changed them. Never run the whole test suite here, whatever the text above says: it "
    "can hang in this clone. Under `## Verification`, say that the full suite is left to CI."
)


class _WorkspaceError(RuntimeError):
    pass


_SETUP_ERRORS = (OSError, subprocess.TimeoutExpired, _WorkspaceError)


class SarvamCodeEngine(CliEngine):
    """Reviews without tools, and builds or fixes in a workspace-write Ubuntu clone."""

    name = "sarvam-code"
    label = "Sarvam Code"
    login_hint = (
        "wsl -d Ubuntu --exec bash -lc 'sarvam-code login'"  # The owner runs it in PowerShell.
    )
    # Sarvam has no public page for it (30 Dec 2026), and it has to be inside Ubuntu.
    install_url = "https://github.com/SumukhaK/GitKeeper#path-b-another-engine-sarvam-code"
    min_version = (0, 69, 1)
    extra_limit_patterns = ("not found. Choose from", "Seat spend budget exhausted")
    review_only = False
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
        """Without the GitHub tokens, and without WSLENV, which hands variables to Linux."""
        given = os.environ if env is None else env
        return {k: v for k, v in given.items() if k.upper() not in _SECRETS}

    def parse(self, stdout, stderr, exit_code, limit_patterns) -> RunResult:
        return codex_events.parse(stdout, stderr, exit_code, limit_patterns)

    def _run(self, request, on_step, cut):
        return (self._review if request.read_only else self._build)(request, on_step, cut)

    def _review(self, request, on_step, cut):
        memory = self._free_memory(cut)
        if memory is None or memory < _MEMORY_MB:
            found = "could not be read" if memory is None else f"is {memory} MB"
            return RunResult(
                "", "limit", f"The free memory in WSL {found}; a review needs {_MEMORY_MB} MB."
            )
        packet = (Path(name).read_text(encoding="utf-8") for name in request.files)
        message = "\n\n".join([request.message, *packet])
        return super()._run(replace(request, message=message), on_step, cut)

    def _build(self, request, on_step, cut):
        memory = self._free_memory(cut)
        if memory is None or memory < _BUILD_MEMORY_MB:
            found = "could not be read" if memory is None else f"is {memory} MB"
            return RunResult(
                "", "limit", f"The free memory in WSL {found}; a build needs {_BUILD_MEMORY_MB} MB."
            )
        env = self.environment(request.env)
        try:
            return self._build_in_clone(request, on_step, cut, env)
        except InterruptedError:
            raise
        except _SETUP_ERRORS as error:
            return RunResult("", "other", _reason(error))

    def _build_in_clone(self, request, on_step, cut, env):
        worktree = request.directory
        status = self._git(worktree, "status", "--porcelain", cut=cut, env=env)
        if status:
            raise _WorkspaceError("The worktree has uncommitted changes; commit or discard them.")
        head = self._git(worktree, "rev-parse", "HEAD", cut=cut, env=env)
        common = self._git(
            worktree, "rev-parse", "--path-format=absolute", "--git-common-dir", cut=cut, env=env
        )
        home = self._wsl_home(cut, env)
        clone = f"{home}/.cache/gitkeeper/{worktree.name}"
        self._refresh_clone(clone, _wsl_path(Path(common).parent), head, cut, env)
        build = replace(request, message=f"{request.message}\n\n{_WORKSPACE_NOTE}")
        result = self._execute(build, self._build_argv(build, clone), on_step, cut)
        if result.error_kind != "none" or cut.is_set():
            return result
        try:
            return self._commit_and_merge(build, result, clone, worktree, head, cut, env)
        except InterruptedError:
            raise
        except _SETUP_ERRORS as error:  # The model did run: keep what it printed and used.
            return replace(result, text="", error_kind="other", raw_error=_reason(error))

    def _wsl_home(self, cut, env):
        done = self._wsl_run("bash", "-lc", 'printf %s "$HOME"', cut=cut, env=env)
        home = done.stdout.strip()
        if done.returncode != 0 or not home:
            raise _WorkspaceError("Could not read the Ubuntu home folder.")
        return home

    def _refresh_clone(self, clone, source, head, cut, env):
        exists = self._wsl_run("bash", "-lc", 'test -d "$1"', "bash", clone, cut=cut, env=env)
        if exists.returncode != 0:
            self._wsl("mkdir", "-p", clone.rsplit("/", 1)[0], cut=cut, env=env)
            self._wsl("git", "clone", "--no-checkout", source, clone, cut=cut, env=env)
        self._wsl_git(clone, "fetch", source, head, cut=cut, env=env)
        self._wsl_git(clone, "checkout", "--force", "--detach", head, cut=cut, env=env)
        self._wsl_git(clone, "clean", "-ffdx", "-e", ".venv", cut=cut, env=env)
        exclude = 'printf ".venv/\\n.cache/\\n" > "$1/.git/info/exclude"'
        self._wsl("bash", "-lc", exclude, "bash", clone, cut=cut, env=env)

    def _build_argv(self, request, clone):
        return [
            *_WSL,
            *("bash", "-lc", _BUILD_SHELL, "bash", clone),
            *("systemd-run", "--user", "--scope", "--quiet"),
            *("-p", f"MemoryMax={_BUILD_MEMORY_MB}M", "-p", "MemorySwapMax=200M", "sarvam-code"),
            *("exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules"),
            *("--skip-git-repo-check", "-s", "workspace-write", "--permission-mode", "ask"),
            *("-C", clone, "-m", request.model),
            *(part for option in _BUILD_OPTIONS for part in ("-c", option)),
            "-",
        ]

    def _commit_and_merge(self, request, result, clone, worktree, base, cut, env):
        self._wsl_git(clone, "add", "--all", cut=cut, env=env)
        changed = self._wsl_run("git", "-C", clone, "diff", "--cached", "--quiet", cut=cut, env=env)
        if changed.returncode == 0:
            return result
        if changed.returncode != 1:
            raise _WorkspaceError("Could not check the changes in the Ubuntu clone.")
        commit = (*_COMMIT_ARGS, f"Changes by {self.label} ({request.model})")
        self._wsl_git(clone, *commit, cut=cut, env=env)
        with tempfile.TemporaryDirectory(prefix="gitkeeper-sarvam-") as folder:
            bundle = Path(folder) / "changes.bundle"
            bundle_args = ("bundle", "create", _wsl_path(bundle), "HEAD", f"^{base}")
            self._wsl_git(clone, *bundle_args, cut=cut, env=env)
            fetch = ("fetch", "--no-tags", str(bundle), "HEAD")
            self._git(worktree, *fetch, cut=cut, env=env)
            merge = (*_HOOKS_OFF, "merge", "--ff-only", "FETCH_HEAD")
            self._git(worktree, *merge, cut=cut, env=env)
        return result

    def _checked(self, argv, cut, env):
        done = cli_engine.run_process(argv, timeout=_SETUP_TIMEOUT_S, cut=cut, env=env)
        if done.returncode != 0:
            detail = (done.stderr or done.stdout).strip()
            raise _WorkspaceError(detail or f"{argv[0]} exited with {done.returncode}.")
        return done.stdout.strip()

    def _wsl_run(self, *args, cut, env, timeout=_SETUP_TIMEOUT_S):
        return cli_engine.run_process([*_WSL, *args], timeout=timeout, cut=cut, env=env)

    def _wsl(self, *args, cut, env):
        return self._checked([*_WSL, *args], cut, env)

    def _git(self, folder, *args, cut, env):
        return self._checked(["git", "-C", str(folder), *args], cut, env)

    def _wsl_git(self, folder, *args, cut, env):
        return self._wsl("git", "-C", folder, *args, cut=cut, env=env)

    def _free_memory(self, cut: threading.Event) -> int | None:
        """The megabytes that `free` calls available inside WSL; None when that is unreadable."""
        try:
            done = self._wsl_run(
                "free", "-m", timeout=_MEMORY_TIMEOUT_S, cut=cut, env=self.environment(None)
            )
            memory = next(line for line in done.stdout.splitlines() if line.startswith("Mem:"))
            return int(memory.split()[6]) if done.returncode == 0 else None
        except InterruptedError:
            raise  # GitKeeper is closing, which says nothing about the model.
        except (OSError, subprocess.TimeoutExpired, StopIteration, IndexError, ValueError):
            return None


def _reason(error: Exception) -> str:
    if isinstance(error, subprocess.TimeoutExpired):
        return "timeout"
    return str(error) or "Sarvam Code setup failed."


def _wsl_path(folder: Path) -> str:
    path = PureWindowsPath(str(folder))  # Python 3.10 on Linux loses the root of a Path.
    if not path.drive:
        return path.as_posix()
    return f"/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}"
