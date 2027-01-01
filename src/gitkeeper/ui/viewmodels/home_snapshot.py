"""What Home shows from the store, read in one go off the UI thread."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder
from gitkeeper.relay.prompts import asked_points
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import Problem, RelayStore
from gitkeeper.ui.viewmodels.kitsune import HOUSEHOLD


@dataclass(frozen=True)
class HomeSnapshot:
    active: tuple = ()
    points: dict[tuple[str, int], list[str]] = field(default_factory=dict)
    asked_by: dict[tuple[str, int], str] = field(default_factory=dict)
    approved_by: dict[tuple[str, int], str] = field(default_factory=dict)
    focus: tuple[str, int] | None = None
    review: tuple[str, ...] = ()
    worker: tuple[str, ...] = ()
    no_models: bool = False
    no_build_models: bool = False
    builds_off: tuple[str, str] | None = None  # the engine that builds need, and why it can't run
    resting: dict[str, datetime] = field(default_factory=dict)
    failure: tuple[str, int, str] | None = None
    failure_problem: Problem | None = None
    offline: bool = False  # the last look at the pull requests didn't reach GitHub
    # The newest open problem of each blocked pull request that has one.
    blocked_problems: dict[tuple[str, int], int] = field(default_factory=dict)
    usage: dict = field(default_factory=dict)
    merges: int = 0  # how many merges GitKeeper has ever seen
    steps: dict[str, int] = field(default_factory=dict)  # the finished steps of each repository
    queued: tuple[str, ...] = ()  # the repositories with an issue in the queue
    household: str = ""  # the saved Kitsunes
    notify_windows: bool = False
    notify_limits: bool = False


def _build_problem(store, failure) -> Problem | None:
    """The open problem that a failed build left."""
    if failure is None:
        return None
    problems = store.problems(repository=failure[0], number=failure[1])
    return next((problem for problem in problems if problem.source == "build"), None)


def _offline(store) -> bool:
    """Whether watching GitHub left an open problem; the next look that works closes it."""
    problems = store.problems(repository="", number=0)
    return any(problem.code == "github.unavailable" for problem in problems)


def read_snapshot(
    store, ladders, since: datetime, now: datetime, templates=None
) -> HomeSnapshot | None:
    """The store's side of Home; None when it can't be read, so the last answer stays."""
    try:
        review, worker = (*(ladders(store) if ladders else ()), (), ())[:2]
        if store is None:
            return HomeSnapshot(review=review, worker=worker)
        active = tuple(store.list_active())
        failure = store.last_build_failure()
        no_review, no_build = (
            bool(m) and ladder.all_unavailable(m, store) for m in (review, worker)
        )
        builds_off = ladder.builds_off(worker, store)
        by_pr = {(pr.repository, pr.number): pr for pr in active}
        return HomeSnapshot(
            active=active,
            points={
                key: asked_points(store.get_prompt(*key) or "", (templates or {}).get(key[0], {}))
                for key, pr in by_pr.items()
                if pr.phase is Phase.changes_requested
            },
            asked_by={
                key: store.asked_by(*key)
                for key, pr in by_pr.items()
                if pr.phase is Phase.changes_requested
            },
            approved_by={
                key: store.last_model(*key)
                for key, pr in by_pr.items()
                if pr.phase is Phase.ready_to_merge
            },
            focus=store.focus_pr(),
            review=review,
            worker=worker,
            no_models=no_review or (no_build and not builds_off),
            no_build_models=no_build,
            builds_off=builds_off,
            resting=store.resting_models(now),
            failure=failure,
            failure_problem=_build_problem(store, failure),
            offline=_offline(store),
            blocked_problems={
                (repository, number): problem.id
                for (repository, number), pr in by_pr.items()
                if pr.phase is Phase.blocked
                for problem in store.problems(repository=repository, number=number)[:1]
            },
            usage={row.model: row for row in store.usage_since(since)},
            merges=store.merge_count(),
            steps=store.finished_steps(),
            queued=tuple(dict.fromkeys(key[0] for key in store.load_queue().sequence)),
            household=store.get_setting(HOUSEHOLD, ""),
            notify_windows=store.get_setting("notify.windows", "true") == "true",
            notify_limits=store.get_setting("notify.limits", "false") == "true",
        )
    except (sqlite3.Error, QueueError, ValueError):
        return None


def read_snapshot_from(path, *args) -> HomeSnapshot | None:
    """The same on a worker thread, over its own connection."""
    try:
        store = RelayStore(path)
    except (sqlite3.Error, QueueError, ValueError, OSError):
        return None
    try:
        return read_snapshot(store, *args)
    finally:
        store.close()
