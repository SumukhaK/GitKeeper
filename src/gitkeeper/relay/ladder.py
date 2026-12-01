"""Model ladders and the pause switch for the autopilot."""

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.store import RelayStore


def next_model(models: Sequence[str], resting: Mapping[str, datetime], now: datetime) -> str | None:
    for model in models:
        until = resting.get(model)
        if until is None or until <= now:
            return model
    return None


def on_result(
    store: RelayStore,
    model: str,
    result: RunResult,
    now: datetime,
    retry_after_minutes: int,
) -> None:
    """Rest a limited model for the retry window; any other result changes nothing."""
    if result.error_kind == "limit":
        store.rest_model(model, now + timedelta(minutes=retry_after_minutes))


def is_paused(store: RelayStore) -> bool:
    return store.get_setting("autopilot_paused", "false") == "true"


def set_paused(store: RelayStore, paused: bool) -> None:
    store.set_setting("autopilot_paused", "true" if paused else "false")
