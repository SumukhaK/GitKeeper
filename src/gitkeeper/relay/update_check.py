"""Check a source checkout for updates and fast-forward it."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

TIMEOUT_S = 20


@dataclass(frozen=True)
class UpdateStatus:
    state: str
    message: str
    detail: str = ""
    behind: int = 0


@dataclass(frozen=True)
class UpdateResult:
    state: str
    message: str
    detail: str = ""


class UpdateChecker:
    """Run git against the checkout that owns this package."""

    def __init__(self, root: Path | str | None = None, run=subprocess.run) -> None:
        self._root = Path(root) if root is not None else Path(__file__).resolve().parents[3]
        self._run = run

    def _git(self, *args: str, timeout: int = TIMEOUT_S):
        return self._run(
            ["git", "-C", str(self._root), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    def _short(self, ref: str) -> str:
        return self._git("rev-parse", "--short", ref).stdout.strip()

    def check(self) -> UpdateStatus:
        if not (self._root / ".git").exists():
            return UpdateStatus(
                "error", "This build is not a git checkout; update it from the repository."
            )
        try:
            dirty = self._git("status", "--porcelain", "--untracked-files=no")
            if dirty.returncode != 0:
                return self._error(dirty.stderr.strip() or "git status failed")
            if dirty.stdout.strip():
                return UpdateStatus("dirty", "Local changes — update manually.")

            fetched = self._git("fetch", "--quiet", "origin")
            if fetched.returncode != 0:
                return self._error(fetched.stderr.strip() or "git fetch failed")

            branch = self._git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            upstream = self._git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
            if upstream.returncode != 0:
                return UpdateStatus("error", "This checkout has no upstream branch.")
            upstream_name = upstream.stdout.strip()
            current = self._short("HEAD")
            latest = self._short(upstream_name)
            counts = self._git("rev-list", "--left-right", "--count", f"HEAD...{upstream_name}")
            ahead, behind = (int(value) for value in counts.stdout.split())
            detail = f"{branch} @ {current} · {upstream_name} @ {latest}"
            if behind == 0 and ahead == 0:
                return UpdateStatus("current", f"Up to date with {upstream_name}.", detail)
            if behind:
                noun = "commit" if behind == 1 else "commits"
                return UpdateStatus(
                    "behind",
                    f"{behind} {noun} behind {upstream_name}. Update, then restart.",
                    detail,
                    behind,
                )
            return UpdateStatus("ahead", f"Local build is ahead of {upstream_name}.", detail)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            return self._error(str(error))

    def update(self) -> UpdateResult:
        if not (self._root / ".git").exists():
            return UpdateResult("error", "This build is not a git checkout.")
        try:
            dirty = self._git("status", "--porcelain", "--untracked-files=no")
            if dirty.returncode != 0:
                return UpdateResult("error", f"Could not update: {dirty.stderr.strip()}")
            if dirty.stdout.strip():
                return UpdateResult("dirty", "Local changes — update manually.")
            pulled = self._git("pull", "--ff-only", "--quiet", timeout=60)
            if pulled.returncode != 0:
                return UpdateResult(
                    "error", f"Could not update: {pulled.stderr.strip() or 'git pull failed'}"
                )
            new = self._short("HEAD")
            return UpdateResult(
                "updated", f"Updated to {new} — restart GitKeeper.", f"Now at {new}."
            )
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            return UpdateResult("error", f"Could not update: {error}")

    @staticmethod
    def _error(message: str) -> UpdateStatus:
        return UpdateStatus("error", f"Could not check for updates: {message}")
