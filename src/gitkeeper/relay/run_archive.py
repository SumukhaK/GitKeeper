"""What each model run printed, kept for a while in files on this computer (ADR 0005)."""

from __future__ import annotations

import json
import logging
import re
import secrets
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gitkeeper.relay.diagnostics import redact
from gitkeeper.relay.opencode import RunResult

_log = logging.getLogger(__name__)
_STAMP = "%Y%m%dT%H%M%S"
_RUN_ID = re.compile(r"(\d{8}T\d{6})-\w+-(?:pr|issue)\d+-[0-9a-f]{6}")


def _outcome(result: RunResult) -> str:
    if result.error_kind == "none":
        return "ok"
    if result.error_kind == "other":
        return "timeout" if result.raw_error == "timeout" else "failed"
    return result.error_kind


def _size(folder: Path) -> int:
    try:
        return sum(file.stat().st_size for file in folder.iterdir())
    except FileNotFoundError:  # A review and a build may clean up at the same time.
        return 0


def _without_prompt(argv: Sequence[str]) -> list[str]:
    """The prompt is the last argument before the attached files (see build_argv)."""
    shown = [redact(item) for item in argv]
    if len(shown) > 1:
        shown[(shown.index("-f") if "-f" in shown else len(shown)) - 1] = "<prompt>"
    return shown


@dataclass(frozen=True)
class RunArchive:
    root: Path
    keep_days: int = 14
    max_mb: int = 200
    enabled: bool = True

    def save(
        self,
        kind: str,
        repository: str,
        number: int,
        model: str,
        argv: Sequence[str],
        result: RunResult,
        started: datetime,
        finished: datetime,
    ) -> str:
        """Write one run and return its id; empty when it was not saved."""
        if not self.enabled:
            return ""
        stamp = started.astimezone(timezone.utc).strftime(_STAMP)
        target = f"{'issue' if kind == 'build' else 'pr'}{number}"
        run_id = f"{stamp}-{kind}-{target}-{secrets.token_hex(3)}"
        meta = {
            "kind": kind,
            "repository": repository,
            "number": number,
            "model": model,
            "outcome": _outcome(result),
            "error_kind": result.error_kind,
            "raw_error": redact(result.raw_error),
            "started": started.isoformat(),
            "finished": finished.isoformat(),
            "seconds": (finished - started).total_seconds(),
            "argv": _without_prompt(argv),
        }
        files = {
            "meta.json": json.dumps(meta, indent=2, ensure_ascii=False),
            "reply.md": redact(result.text),
            "events.jsonl": redact(result.stdout),
            "opencode.log": redact(result.stderr),
        }
        folder = self.root / "runs" / run_id
        try:
            folder.mkdir(parents=True)
            for name, text in files.items():
                (folder / name).write_text(text, encoding="utf-8", errors="replace", newline="")
        except OSError as error:  # A full disk must not end a review or a build.
            _log.warning("Could not save a model run: %s", error)
            return ""
        try:
            self.prune(finished)
        except OSError as error:  # Such as a file that another program has open.
            _log.warning("Could not delete old model runs: %s", error)
        return run_id

    def reply(self, run_id: str) -> str | None:
        """What the model answered in a run; None when the run was not kept."""
        if not _RUN_ID.fullmatch(run_id):
            return None
        try:
            return (self.root / "runs" / run_id / "reply.md").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def prune(self, now: datetime) -> None:
        """Delete runs that are too old, then the oldest until the archive fits."""
        runs = self.root / "runs"
        if not runs.is_dir():
            return
        oldest = (now - timedelta(days=self.keep_days)).astimezone(timezone.utc).strftime(_STAMP)
        kept = []
        for folder in sorted(runs.iterdir()):
            match = _RUN_ID.fullmatch(folder.name)
            if match and match[1] < oldest:
                shutil.rmtree(folder, ignore_errors=True)
            elif match:
                kept.append((folder, _size(folder)))
        size = sum(used for _, used in kept)
        for folder, used in kept:
            if size <= self.max_mb * 1_000_000:
                break
            shutil.rmtree(folder, ignore_errors=True)
            size -= used


def archive_for(store) -> RunArchive:
    """The archive beside the store, as the owner's settings want it."""
    days = store.get_setting("diagnostics.keep_days", "")
    return RunArchive(
        store.path.parent,
        keep_days=int(days) if days.isdecimal() else RunArchive.keep_days,
        enabled=store.get_setting("diagnostics.keep_runs", "true") == "true",
    )


def record_run(
    store,
    kind: str,
    repository: str,
    number: int,
    model: str,
    argv: Sequence[str],
    result: RunResult,
    started: datetime,
    finished: datetime,
) -> str:
    """Keep what a run printed and count its usage; the usage row names the saved folder."""
    run_id = archive_for(store).save(
        kind, repository, number, model, argv, result, started, finished
    )
    store.record_run_usage(
        finished, repository, number, kind, model, result.usage, result.error_kind, run_id
    )
    return run_id
