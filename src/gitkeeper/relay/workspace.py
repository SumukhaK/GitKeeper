"""Git workspace: one clone per repository, one git worktree per pull request."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from gitkeeper.relay import process
from gitkeeper.relay.config import data_dir

# GitHub owner names have no underscore, so the first "__" ends the owner.
_PR_WORKTREE = re.compile(r"(?P<owner>[^_]+)__(?P<name>.+)__pr(?P<number>\d+)")

GitCommand = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def _git(argv: Sequence[str]) -> subprocess.CompletedProcess[str]:
    # Gradle and npm write paths past Windows' 260 characters; git can't delete them without this.
    argv = [argv[0], "-c", "core.longpaths=true", *argv[1:]]
    return process.run(argv, capture_output=True, text=True, shell=False)


def _clone_name(repository: str) -> str:
    return repository.replace("/", "__")


class WorkspaceError(ValueError):
    """A git command failed, or the requested head is not on the PR branch."""


class Workspace:
    """One clone per repository plus one git worktree per pull request.

    Every git invocation is passed to `run` as an argument list, keeping the
    calls non-shell and letting tests inject a fake.
    """

    def __init__(self, root: Path | None = None, *, run: GitCommand | None = None) -> None:
        resolved = (data_dir() / "work" if root is None else Path(root)).expanduser().resolve()
        if any((path / ".git").exists() for path in (resolved, *resolved.parents)):
            raise ValueError("Workspace root must be outside a git checkout.")
        resolved.mkdir(parents=True, exist_ok=True)
        self.root = resolved
        self._run = _git if run is None else run

    def prepare(self, repository: str, number: int, branch: str, head_sha: str) -> Path:
        """Check out `head_sha` of `branch` in the PR's worktree and return its path."""
        clone = self.root / _clone_name(repository)
        worktree = self.root / f"{_clone_name(repository)}__pr{number}"
        if clone.exists():
            self._git(["git", "-C", str(clone), "fetch", "origin"])
        else:
            self._git(["git", "clone", f"https://github.com/{repository}.git", str(clone)])
        on_branch = self._run(
            ["git", "-C", str(clone), "merge-base", "--is-ancestor", head_sha, f"origin/{branch}"]
        )
        if on_branch.returncode != 0:
            raise WorkspaceError(f"{head_sha} is not on origin/{branch}.")
        if not worktree.exists():
            self._git(
                [
                    "git",
                    "-C",
                    str(clone),
                    "worktree",
                    "add",
                    "-B",
                    branch,
                    str(worktree),
                    f"origin/{branch}",
                ]
            )
        self._git(["git", "-C", str(worktree), "reset", "--hard", head_sha])
        self._git(["git", "-C", str(worktree), "clean", "-fdx"])
        return worktree

    def prepare_new(self, repository: str, branch: str, base: str) -> tuple[Path, str]:
        """Create a builder worktree from `origin/<base>` and return (path, base sha)."""
        clone = self.root / _clone_name(repository)
        if clone.exists():
            self._git(["git", "-C", str(clone), "fetch", "origin"])
        else:
            self._git(["git", "clone", f"https://github.com/{repository}.git", str(clone)])
        base_sha = self._git(
            ["git", "-C", str(clone), "rev-parse", f"origin/{base}"]
        ).stdout.strip()
        worktree = self.root / f"{_clone_name(repository)}__build"
        if worktree.exists():
            self._git(["git", "-C", str(clone), "worktree", "remove", "--force", str(worktree)])
        self._git(
            [
                "git",
                "-C",
                str(clone),
                "worktree",
                "add",
                "--force",
                "-B",
                branch,
                str(worktree),
                f"origin/{base}",
            ]
        )
        return worktree, base_sha

    def head(self, worktree: Path) -> str:
        return self._git(["git", "-C", str(worktree), "rev-parse", "HEAD"]).stdout.strip()

    def push(self, worktree: Path, branch: str) -> None:
        """Push, then let go of the branch: git allows it in one worktree, and fixes need it."""
        self._git(["git", "-C", str(worktree), "push", "origin", f"HEAD:{branch}"])
        self._git(["git", "-C", str(worktree), "checkout", "--detach"])

    def pull_requests(self) -> list[tuple[str, int]]:
        """Every (repository, number) that has a worktree on disk."""
        found = (_PR_WORKTREE.fullmatch(path.name) for path in sorted(self.root.iterdir()))
        return [(f"{m['owner']}/{m['name']}", int(m["number"])) for m in found if m]

    def remove(self, repository: str, number: int) -> None:
        """Remove the PR's worktree and prune; safe to call more than once."""
        clone = self.root / _clone_name(repository)
        worktree = self.root / f"{_clone_name(repository)}__pr{number}"
        if not clone.exists():
            return
        if worktree.exists() and worktree.resolve() not in self._worktrees(clone):
            prefix = "\\\\?\\" if os.name == "nt" else ""
            try:
                shutil.rmtree(prefix + str(worktree))
            except OSError as exc:
                raise WorkspaceError(str(exc)) from exc
        if worktree.exists():
            self._git(["git", "-C", str(clone), "worktree", "remove", "--force", str(worktree)])
        self._git(["git", "-C", str(clone), "worktree", "prune"])

    def _worktrees(self, clone: Path) -> set[Path]:
        listing = self._git(["git", "-C", str(clone), "worktree", "list", "--porcelain", "-z"])
        return {
            Path(line.removeprefix("worktree ")).resolve()
            for line in listing.stdout.split("\0")
            if line.startswith("worktree ")
        }

    def _git(self, argv: Sequence[str]) -> subprocess.CompletedProcess[str]:
        completed = self._run(list(argv))
        if completed.returncode != 0:
            message = f"git failed with exit {completed.returncode}: {' '.join(argv)}"
            detail = completed.stderr.strip()[-500:]
            raise WorkspaceError(f"{message}\n{detail}" if detail else message)
        return completed
