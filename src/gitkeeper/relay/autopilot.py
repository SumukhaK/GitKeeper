"""The autopilot driver: after each poll, take at most one action across all active PRs."""

from __future__ import annotations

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

_FIX_PHASES = (Phase.changes_requested, Phase.ci_failed)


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
    ) -> None:
        self.actions = actions
        self.store = store
        self.workspace = workspace
        self.github = github
        self.config = config
        self.runner = runner
        self.review = review
        self.fix = fix
        self.review_root = review_root or data_dir() / "review"

    def step(self, now: datetime) -> str:
        if not self.config.autopilot.enabled:
            return "autopilot off"
        if ladder.is_paused(self.store):
            return "autopilot paused"
        records = sorted(self.store.list_active(), key=lambda record: record.number)
        if self.config.autopilot.merge == "auto":
            for record in records:
                if self._mergeable(record):
                    return self._merge(record)
        for record in records:
            if record.phase is Phase.review_needed:
                return self._run(record, "review", now)
        for phase in _FIX_PHASES:
            for record in records:
                if record.phase is phase:
                    return self._run(record, "fix", now)
        return "idle: nothing to do"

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
            self.github.post_pr_comment(
                record.repository,
                record.number,
                f"Merged by GitKeeper autopilot at {record.reviewed_sha}",
            )
        except QueueError as error:
            return f"#{record.number}: merge failed: {error}"
        return f"merged #{record.number} at {record.reviewed_sha[:7]}"

    def _run(self, record: PrRecord, kind: str, now: datetime) -> str:
        try:
            if kind == "review":
                status = self.review(
                    self.actions,
                    self.store,
                    record.repository,
                    record.number,
                    config=self.config,
                    runner=self.runner,
                    now=now,
                    folder_root=self.review_root,
                )
            else:
                status = self.fix(
                    self.actions,
                    self.store,
                    self.workspace,
                    self.github,
                    record.repository,
                    record.number,
                    config=self.config,
                    runner=self.runner,
                    now=now,
                )
        except QueueError as error:
            return f"#{record.number}: {kind} failed: {error}"
        return f"#{record.number}: {status}"
