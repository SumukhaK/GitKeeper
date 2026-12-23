"""What Home shows from the store, read in one go off the UI thread."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder
from gitkeeper.relay.store import RelayStore


@dataclass(frozen=True)
class HomeSnapshot:
    active: tuple = ()
    focus: tuple[str, int] | None = None
    review: tuple[str, ...] = ()
    worker: tuple[str, ...] = ()
    no_models: bool = False
    resting: dict[str, datetime] = field(default_factory=dict)
    failure: tuple[str, int, str] | None = None
    usage: dict = field(default_factory=dict)


def read_snapshot(store, ladders, since: datetime, now: datetime) -> HomeSnapshot | None:
    """The store's side of Home; None when it can't be read, so the last answer stays."""
    try:
        review, worker = (*(ladders(store) if ladders else ()), (), ())[:2]
        if store is None:
            return HomeSnapshot(review=review, worker=worker)
        return HomeSnapshot(
            active=tuple(store.list_active()),
            focus=store.focus_pr(),
            review=review,
            worker=worker,
            no_models=any(m and ladder.all_unavailable(m, store) for m in (review, worker)),
            resting=store.resting_models(now),
            failure=store.last_build_failure(),
            usage={row.model: row for row in store.usage_since(since)},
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
