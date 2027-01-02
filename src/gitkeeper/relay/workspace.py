"""Git workspace: one clone per repository, one git worktree per pull request."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

from gitkeeper.relay import process
from gitkeeper.relay.config import data_dir
from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.worker_token import worker_environment

# GitHub owner names have no underscore, so the first "__" ends the owner.
_PR_WORKTREE = re.compile(r"(?P<owner>[^_]+)__(?P<name>.+)__pr(?P<number>\d+)")

# Called with the arguments, and with `env` for a push that has an environment of its own.
GitCommand = Callable[..., subprocess.CompletedProcess[str]]
# The worker's token works only here. Git may rewrite the address to SSH, where the owner's key is.
_WORKER_PROTOCOLS = "https"


def _without_config_hooks(folder: Sequence[str], env: Mapping[str, str] | None) -> dict[str, str]:
    """The environment that switches off each hook in git's settings (Git 2.54 and newer)."""
    found = process.run(
        ["git", *folder, "config", "-z", "--name-only", "--get-regexp", r"^hook\."],
        capture_output=True,
        text=True,
        env=env,
    )
    changed = dict(os.environ if env is None else env)
    count = int(changed.get("GIT_CONFIG_COUNT") or 0)
    # Not with `-c`: a name with "=" in it would end up as another setting.
    for name in {key.rpartition(".")[0] for key in found.stdout.split("\0") if key}:
        changed[f"GIT_CONFIG_KEY_{count}"] = f"{name}.enabled"
        changed[f"GIT_CONFIG_VALUE_{count}"] = "false"
        count += 1
    changed["GIT_CONFIG_COUNT"] = str(count)
    return changed


def _git(
    argv: Sequence[str], env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    # Gradle and npm write paths past Windows' 260 characters; git can't delete them without this.
    # A worker can write to the clone, so a hook in it is the worker's code: none may run.
    options = ("-c", "core.longpaths=true", "-c", "core.hooksPath=/dev/null")
    env = _without_config_hooks(argv[1:3] if argv[1] == "-C" else (), env)
    argv = [argv[0], *options, *argv[1:]]
    return process.run(argv, capture_output=True, text=True, shell=False, env=env)


def _clone_name(repository: str) -> str:
    return repository.replace("/", "__")


class WorkspaceError(ValueError):
    """A git command failed, or the requested head is not on the PR branch."""


class BranchMovedOn(WorkspaceError):
    """The remote branch has commits the push would overwrite."""


class PushRefused(WorkspaceError):
    """The pushing account may not push this; the message is safe for a public comment."""


class Workspace:
    """One clone per repository plus one git worktree per pull request.

    Every git invocation is passed to `run` as an argument list, keeping the
    calls non-shell and letting tests inject a fake. Only a push uses `environment`, the
    worker account's; everything else keeps the owner's login.
    """

    def __init__(
        self,
        root: Path | None = None,
        *,
        run: GitCommand | None = None,
        environment: Callable[[], dict[str, str] | None] = worker_environment,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        resolved = (data_dir() / "work" if root is None else Path(root)).expanduser().resolve()
        if any((path / ".git").exists() for path in (resolved, *resolved.parents)):
            raise ValueError("Workspace root must be outside a git checkout.")
        resolved.mkdir(parents=True, exist_ok=True)
        self.root = resolved
        self._run = _git if run is None else run
        self._environment = environment
        self._progress = progress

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

    def prepare_new(
        self,
        repository: str,
        branch: str,
        base: str,
        *,
        resume: bool = True,
        progress: Callable[[str], None] = lambda _: None,
    ) -> tuple[Path, str, bool]:
        """Return the builder worktree as (path, base sha, resumed).

        Unfinished work on `branch` is kept when `resume` allows it. Any other unfinished
        work is saved to a local branch before the folder starts again from `origin/<base>`.
        """
        clone = self.root / _clone_name(repository)
        if clone.exists():
            # Prune, so that a branch deleted on GitHub doesn't count as pushed.
            self._git(["git", "-C", str(clone), "fetch", "--prune", "origin"])
        else:
            self._git(["git", "clone", f"https://github.com/{repository}.git", str(clone)])
        base_sha = self._git(
            ["git", "-C", str(clone), "rev-parse", f"origin/{base}"]
        ).stdout.strip()
        worktree = self.root / f"{_clone_name(repository)}__build"
        if worktree.exists():
            started_from = self._git(
                ["git", "-C", str(worktree), "merge-base", "HEAD", f"origin/{base}"]
            ).stdout.strip()
            unfinished = self._unfinished_branch(worktree, started_from)
            if unfinished == branch and resume and not self._is_pushed(clone, branch):
                return worktree, started_from, True
            if unfinished:
                saved = self._save(worktree, unfinished)
                progress(f"unfinished work saved on local branch {saved}")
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
        return worktree, base_sha, False

    def _unfinished_branch(self, worktree: Path, started_from: str) -> str:
        """The branch whose work never got a PR, or "". `push` detaches a finished build."""
        name = self._run(["git", "-C", str(worktree), "symbolic-ref", "--short", "-q", "HEAD"])
        if name.returncode != 0:
            return ""
        changed = self._git(["git", "-C", str(worktree), "status", "--porcelain"]).stdout
        if not changed and self.head(worktree) == started_from:
            return ""
        return name.stdout.strip()

    def _is_pushed(self, clone: Path, branch: str) -> bool:
        ref = f"refs/remotes/origin/{branch}"
        return self._run(["git", "-C", str(clone), "show-ref", "-q", ref]).returncode == 0

    def _save(self, worktree: Path, branch: str) -> str:
        """Commit everything to a new local branch and let go of `branch`."""
        git = ["git", "-C", str(worktree)]
        saved = f"saved/{branch}-{datetime.now():%Y%m%d-%H%M%S}"
        if self._git([*git, "status", "--porcelain"]).stdout:
            self._git([*git, "add", "--all"])
            identity = ["-c", "user.name=GitKeeper", "-c", "user.email=gitkeeper@localhost"]
            options = ["-c", "commit.gpgsign=false", "commit", "--no-verify", "--allow-empty"]
            self._git([*git, *identity, *options, "-m", f"Unfinished work on {branch}"])
        self._git([*git, "branch", saved])
        self._git([*git, "checkout", "--detach"])
        return saved

    def head(self, worktree: Path) -> str:
        return self._git(["git", "-C", str(worktree), "rev-parse", "HEAD"]).stdout.strip()

    def on_branch(self, worktree: Path, branch: str, sha: str) -> bool:
        """True when `sha` is already an ancestor of the remote branch."""
        self._git(["git", "-C", str(worktree), "fetch", "origin", branch])
        check = self._run(
            ["git", "-C", str(worktree), "merge-base", "--is-ancestor", sha, "FETCH_HEAD"]
        )
        return check.returncode == 0

    def push(self, worktree: Path, branch: str) -> None:
        """Push without force, then let go of the branch: git allows it in one worktree."""
        try:
            env = self._environment()
        except CredentialStoreUnavailable as error:
            raise PushRefused(f"Not pushed, the worker token can't be read: {error}") from error
        if env is None:
            self._progress("no worker token saved; GitKeeper pushes with your own GitHub login")
        else:
            env = {**env, "GIT_ALLOW_PROTOCOL": _WORKER_PROTOCOLS}
        try:
            self._git(["git", "-C", str(worktree), "push", "origin", f"HEAD:{branch}"], env)
        except WorkspaceError as error:
            if env is not None and "not allowed" in str(error) and "transport '" in str(error):
                raise PushRefused(
                    "Not pushed: a git setting sends the push over another protocol than https, "
                    "such as SSH with your own key. The worker account pushes only over https."
                ) from error
            if "refusing to allow" in str(error) and "workflow" in str(error):
                raise PushRefused(
                    "GitHub refused the push: it changes a workflow, and the account that "
                    "pushes may not do that. The commits are still in the folder."
                ) from error
            reasons = ("non-fast-forward", "fetch first", "stale info")
            if any(reason in str(error) for reason in reasons):
                raise BranchMovedOn("the branch moved on") from error
            raise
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

    def _git(
        self, argv: Sequence[str], env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        completed = self._run(list(argv)) if env is None else self._run(list(argv), env=env)
        if completed.returncode != 0:
            message = f"git failed with exit {completed.returncode}: {' '.join(argv)}"
            detail = completed.stderr.strip()[-500:]
            raise WorkspaceError(f"{message}\n{detail}" if detail else message)
        return completed
