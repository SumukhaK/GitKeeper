"""The autopilot driver: after each poll, take at most one action across all active PRs."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from gitkeeper.queue.checks import CheckOutcome
from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder
from gitkeeper.relay.autopilot_fix import fix_once
from gitkeeper.relay.autopilot_review import review_once
from gitkeeper.relay.config import Config, data_dir
from gitkeeper.relay.opencode import RunResult, run_opencode
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.workspace import WorkspaceError

# Errors that become a status line instead of ending the relay thread.
_HANDLED = (QueueError, sqlite3.Error, WorkspaceError)
_ORDER = (
    (Phase.review_needed, "review"),
    (Phase.changes_requested, "fix"),
    (Phase.ci_failed, "fix"),
)


class Autopilot:
    def __init__(
        self,
        actions,
        store,
        workspace,
        github,
        config: Config,
        *,
        runner: Callable[..., RunResult] = run_opencode,
        review: Callable[..., str] = review_once,
        fix: Callable[..., str] = fix_once,
        review_root: Path | None = None,
        runtime=None,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.actions = actions
        self.store = store
        self.workspace = workspace
        self.github = github
        self.config = config
        self.runtime = runtime
        self.runner = runner
        self.review = review
        self.fix = fix
        self.review_root = review_root or data_dir() / "review"
        self._progress = progress or (lambda _: None)

    def step(self, now: datetime) -> str:
        if self.runtime is not None:
            if not self.runtime.is_set():
                return "autopilot stopped"
        elif not self.config.autopilot.enabled:
            return "autopilot off"
        try:
            if ladder.is_paused(self.store):
                return "autopilot paused"
            records = sorted(self.store.list_active(), key=lambda r: r.number)
            notice = self._clear_stale_focus(records)
            chosen = self._next_action(records)
        except _HANDLED as error:
            return f"autopilot error: {error}"
        if chosen is None:
            return f"{notice}idle: nothing to do"
        kind, record = chosen
        self._progress(f"#{record.number}: {kind} in progress")
        status = self._merge(record) if kind == "merge" else self._run(record, kind, now)
        return f"{notice}{status}"

    def _next_action(self, records: list[PrRecord]) -> tuple[str, PrRecord] | None:
        focus = self.store.focus_pr()
        if focus is not None:
            focused = [r for r in records if (r.repository, r.number) == focus]
            chosen = self._ordered_action(focused)
            if chosen is not None:
                return chosen
        return self._ordered_action(records)

    def _ordered_action(self, records: list[PrRecord]) -> tuple[str, PrRecord] | None:
        if self.config.autopilot.merge == "auto":
            for record in records:
                if self._mergeable(record):
                    return "merge", record
        for phase, kind in _ORDER:
            for record in records:
                if record.phase is phase:
                    return kind, record
        return None

    def _clear_stale_focus(self, records: list[PrRecord]) -> str:
        focus = self.store.focus_pr()
        if focus is None or any((r.repository, r.number) == focus for r in records):
            return ""
        self.store.clear_focus_pr()
        return f"focus {focus[0]}#{focus[1]} is no longer open; cleared. "

    def _mergeable(self, record: PrRecord) -> bool:
        if record.phase is not Phase.ready_to_merge or record.head_sha != record.reviewed_sha:
            return False
        checks = self.github.get_check_state(
            record.repository,
            record.number,
            record.head_sha,
            self.config.required_checks[record.repository],
        )
        return checks.outcome is CheckOutcome.passed

    def _merge(self, record: PrRecord) -> str:
        try:
            self.actions.merge(record.repository, record.number)
        except _HANDLED as error:
            return f"#{record.number}: merge failed: {error}"
        merged = f"merged #{record.number} at {record.reviewed_sha[:7]}"
        try:
            self.github.post_pr_comment(
                record.repository,
                record.number,
                f"Merged by GitKeeper autopilot at {record.reviewed_sha}",
            )
        except _HANDLED as error:
            return f"{merged} (comment failed: {error})"
        return merged

    def _run(self, record: PrRecord, kind: str, now: datetime) -> str:
        common = {
            "config": self.config,
            "runner": self.runner,
            "now": now,
            "progress": self._progress,
        }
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
                    **common,
                )
        except _HANDLED as error:
            return f"#{record.number}: {kind} failed: {error}"
        return f"#{record.number}: {status}"
