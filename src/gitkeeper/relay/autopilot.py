"""The autopilot driver: after each poll, take at most one action across all active PRs."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder
from gitkeeper.relay.autopilot_fix import fix_once
from gitkeeper.relay.autopilot_review import review_once
from gitkeeper.relay.config import Config, data_dir
from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.engine import Engine
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.state import Phase, PrRecord, infra_rerun_due
from gitkeeper.relay.workspace import WorkspaceError

# Errors that become a status line instead of ending the autopilot thread.
_HANDLED = (QueueError, sqlite3.Error, OSError, ValueError, CredentialStoreUnavailable)
_ORDER = (
    (Phase.review_needed, "review"),
    (Phase.awaiting_verdict, "review"),
    (Phase.changes_requested, "fix"),
    (Phase.ci_failed, "fix"),
)
_REMOVE_RETRY_DELAYS = (timedelta(seconds=30), timedelta(minutes=2))


def _one_line(error: Exception) -> str:
    lines = str(error).strip().splitlines()
    return lines[-1] if lines else ""


def off_status(records: Iterable[PrRecord]) -> str:
    for record in sorted(records, key=lambda r: r.number):
        if record.phase in (Phase.review_needed, Phase.awaiting_verdict):
            return f"#{record.number} waits for review; autopilot is off"
        if record.phase in (Phase.changes_requested, Phase.ci_failed):
            return f"#{record.number} waits for a fix; autopilot is off"
    return ""


class Autopilot:
    def __init__(
        self,
        actions,
        store,
        workspace,
        github,
        config: Config,
        *,
        engine: Engine | None = None,
        review: Callable[..., str] = review_once,
        fix: Callable[..., str] = fix_once,
        review_root: Path | None = None,
        runtime=None,
        progress: Callable[[str], None] | None = None,
        clock: Callable[[], datetime] | None = None,
        wake: threading.Event | None = None,
        problems: ProblemRecorder | None = None,
    ) -> None:
        self.actions = actions
        self.store = store
        self.workspace = workspace
        self.github = github
        self.config = config
        self.runtime = runtime
        self.engine = engine or OpenCodeEngine()
        self.review = review
        self.fix = fix
        self.review_root = review_root or data_dir() / "review"
        self._progress = progress or (lambda _: None)
        self.clock = clock
        self._problems = problems or ProblemRecorder(store)
        self.wake = wake
        self._on_push = wake.set if wake is not None else (lambda: None)
        self._removals: dict[tuple[str, int], tuple[int, datetime | None]] = {}
        self._reviews_in_progress: set[tuple[str, int]] = set()
        self._review_lock = threading.Lock()

    def step(self, now: datetime) -> str:
        reserved: tuple[str, int] | None = None
        try:
            if (self.runtime is not None and not self.runtime.is_set()) or not ladder.is_on(
                self.config, self.store
            ):
                return off_status(self.store.list_active()) or "autopilot off"
            records = sorted(self.store.list_active(), key=lambda r: r.number)
            removal = self._remove_finished(records, now)
            rerun = self._rerun_infra(records)
            if rerun:
                return f"{removal}{rerun}"
            notice = self._clear_stale_focus(records)
            blocked, resting = self._blocked_kinds(), self._resting_kinds(now)
            chosen, reserved = self._reserve_review(records, blocked, resting)
            waiting = self._next_action(records, set())
            builds_off = ladder.builds_off(self._ladders()["fix"], self.store)
        except _HANDLED as error:
            if reserved is not None:
                self._reviews_in_progress.discard(reserved)
            self._problems.record("autopilot", error, severity="warning")
            return f"autopilot error: {error}"
        if chosen is None:
            status = ladder.PICK_MODELS if waiting else self._waiting_status(records)
            if builds_off and waiting and waiting[0] == "fix":
                status = f"#{waiting[1].number} waits for a build model"
            return f"{removal}{notice}{status}"
        kind, record = chosen
        try:
            self._progress(f"#{record.number}: {kind} in progress")
            return f"{removal}{notice}{self._run(record, kind, now)}"
        finally:
            if reserved is not None:
                self._reviews_in_progress.discard(reserved)

    def _remove_finished(self, records: list[PrRecord], now: datetime) -> str:
        """Delete the worktrees of merged or closed PRs, retrying locked ones with backoff."""
        active = {(record.repository, record.number) for record in records}
        present = {(repository, number) for repository, number in self.workspace.pull_requests()}
        for key in list(self._removals):
            if key not in present or key in active:
                self._removals.pop(key)
        notice = ""
        for repository, number in sorted(present):
            key = (repository, number)
            if key in active:
                continue
            state = self._removals.get(key)
            if state is not None:
                failures, retry_at = state
                if retry_at is None or now < retry_at:
                    continue
            else:
                failures = 0
            try:
                self.workspace.remove(repository, number)
            except WorkspaceError as error:
                failures += 1
                if failures > len(_REMOVE_RETRY_DELAYS):
                    self._removals[key] = (failures, None)
                    line = _one_line(error)
                    notice += f"#{number}: could not remove the old worktree: {line}. "
                else:
                    retry_at = now + _REMOVE_RETRY_DELAYS[failures - 1]
                    self._removals[key] = (failures, retry_at)
            else:
                self._removals.pop(key, None)
        return notice

    def _rerun_infra(self, records: list[PrRecord]) -> str:
        """Re-run CI once per head for an infrastructure block; needs no model."""
        for record in records:
            key = f"infra_rerun:{record.repository}#{record.number}"
            if not infra_rerun_due(record, rerun_sha=self.store.get_setting(key, "")):
                continue
            runs = self.actions.infra_rerun_runs(record.repository, record.number)
            if runs is None:
                continue  # CI still running: wait, without using the head's one try.
            # Record before the call, so a refused re-run is not repeated every poll.
            self.store.set_setting(key, record.head_sha)
            self.actions.rerun_runs(record.repository, runs)
            plural = "run" if len(runs) == 1 else "runs"
            return (
                f"#{record.number}: re-ran the failed jobs of {len(runs)} CI {plural} "
                "(infrastructure)"
            )
        return ""

    def _ladders(self) -> dict[str, tuple[str, ...]]:
        return {
            "review": ladder.review_models(self.config, self.store),
            "fix": ladder.worker_models(self.config, self.store),
        }

    def _blocked_kinds(self) -> set[str]:
        return {
            kind
            for kind, models in self._ladders().items()
            if ladder.all_unavailable(models, self.store)
            or (kind == "fix" and ladder.builds_off(models, self.store))
        }

    def _resting_kinds(self, now: datetime) -> set[str]:
        resting = self.store.resting_models(now)
        return {
            kind
            for kind, models in self._ladders().items()
            if ladder.next_model(models, resting, now) is None
        }

    def _reserve_review(
        self, records: list[PrRecord], blocked: set[str], resting: set[str]
    ) -> tuple[tuple[str, PrRecord] | None, tuple[str, int] | None]:
        with self._review_lock:
            # Work that can run first; else a resting kind, whose run says until when it waits.
            chosen = self._next_action(records, blocked | resting) or self._next_action(
                records, blocked
            )
            if chosen is None or chosen[0] != "review":
                return chosen, None
            record = chosen[1]
            key = (record.repository, record.number)
            self._reviews_in_progress.add(key)
            return chosen, key

    def _next_action(
        self, records: list[PrRecord], blocked: set[str]
    ) -> tuple[str, PrRecord] | None:
        focus = self.store.focus_pr()
        if focus is not None:
            focused = [r for r in records if (r.repository, r.number) == focus]
            chosen = self._ordered_action(focused, blocked)
            if chosen is not None:
                return chosen
        return self._ordered_action(records, blocked)

    def _ordered_action(
        self, records: list[PrRecord], blocked: set[str]
    ) -> tuple[str, PrRecord] | None:
        for phase, kind in _ORDER:
            for record in records:
                if record.phase is phase and kind not in blocked:
                    key = (record.repository, record.number)
                    if kind == "review" and key in self._reviews_in_progress:
                        continue
                    return kind, record
        return None

    def _waiting_status(self, records: list[PrRecord]) -> str:
        for record in records:
            if record.phase is Phase.ci_pending:
                return f"waiting for CI on #{record.number}"
            if record.phase is Phase.awaiting_verdict:
                return f"#{record.number} waits for a pasted verdict"
        return "idle: nothing to do"

    def _clear_stale_focus(self, records: list[PrRecord]) -> str:
        focus = self.store.focus_pr()
        if focus is None or any((r.repository, r.number) == focus for r in records):
            return ""
        self.store.clear_focus_pr()
        return f"focus {focus[0]}#{focus[1]} is no longer open; cleared. "

    def _run(self, record: PrRecord, kind: str, now: datetime) -> str:
        common = {
            "config": self.config,
            "engine": self.engine,
            "now": now,
            "progress": self._progress,
            "problems": self._problems,
        }
        if self.clock is not None:
            common["clock"] = self.clock
        repository, number = record.repository, record.number
        try:
            if kind == "review":
                status = self.review(
                    self.actions,
                    self.store,
                    repository,
                    number,
                    folder_root=self.review_root,
                    **common,
                )
            else:
                status = self.fix(
                    self.actions,
                    self.store,
                    self.workspace,
                    self.github,
                    repository,
                    number,
                    on_push=self._on_push,
                    **common,
                )
        except _HANDLED as error:
            self._problems.record(
                kind, error, repository=repository, number=number, severity="warning", since=now
            )
            return f"#{record.number}: {kind} failed: {error}"
        return f"#{record.number}: {status}"
