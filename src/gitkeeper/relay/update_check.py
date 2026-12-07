"""Check a source checkout or packaged build for updates."""

from __future__ import annotations

import importlib.metadata
import json
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

TIMEOUT_S = 20
RELEASES = "https://api.github.com/repos/SumukhaK/GitKeeper/releases/latest"


@dataclass(frozen=True)
class UpdateStatus:
    state: str
    message: str
    detail: str = ""
    behind: int = 0
    url: str = ""


@dataclass(frozen=True)
class UpdateResult:
    state: str
    message: str
    detail: str = ""


class UpdateChecker:
    """Run git against the checkout that owns this package."""

    def __init__(
        self,
        root: Path | str | None = None,
        run=subprocess.run,
        release=None,
        version: str | None = None,
    ) -> None:
        self._root = Path(root) if root is not None else Path(__file__).resolve().parents[3]
        self._run = run
        self._release = release or _latest_release
        self._version = version or _installed_version()

    @property
    def mode(self) -> str:
        return "source" if (self._root / ".git").exists() else "packaged"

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
        if self.mode == "packaged":
            return self._check_packaged()
        return self._check_source()

    def _check_packaged(self) -> UpdateStatus:
        try:
            release = self._release()
        except (OSError, ValueError, urllib.error.URLError) as error:
            return self._error(str(error))
        if not release:
            return UpdateStatus(
                "current", f"No release published yet (v{self._version}).", f"v{self._version}"
            )
        tag = str(release.get("tag_name") or "").strip()
        url = str(release.get("html_url") or "").strip()
        if not tag:
            return self._error("The latest release has no tag.")
        if _newer(tag, self._version):
            return UpdateStatus(
                "behind", f"{tag} is available.", f"v{self._version} -> {tag}", 1, url
            )
        return UpdateStatus(
            "current", f"Up to date (v{self._version}).", f"v{self._version} · latest {tag}"
        )

    def _check_source(self) -> UpdateStatus:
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
        if self.mode == "packaged":
            return UpdateResult(
                "error", "Download the release from GitHub; this build cannot update itself."
            )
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


def _newer(tag: str, version: str) -> bool:
    def numbers(value: str) -> tuple[int, ...]:
        return tuple(int(part) for part in re.findall(r"\d+", value))

    return numbers(tag) > numbers(version)


def _installed_version() -> str:
    try:
        return importlib.metadata.version("gitkeeper")
    except importlib.metadata.PackageNotFoundError:
        return "0.1.0"


def _latest_release():
    request = urllib.request.Request(
        RELEASES, headers={"Accept": "application/vnd.github+json", "User-Agent": "GitKeeper"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
