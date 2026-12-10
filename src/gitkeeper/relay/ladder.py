"""Model ladders and the pause switch for the autopilot."""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from gitkeeper.relay.config import Config, ConfigError, validate_models
from gitkeeper.relay.model_catalog import Catalog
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


def review_models(config: Config, store: RelayStore) -> tuple[str, ...]:
    return _saved_ladders(store).get("review", config.autopilot.review_models)


def worker_models(config: Config, store: RelayStore) -> tuple[str, ...]:
    return _saved_ladders(store).get("worker", config.autopilot.worker_models)


def has_saved_ladders(store: RelayStore) -> bool:
    return bool(_saved_ladders(store))


def _saved_ladders(store: RelayStore) -> dict[str, tuple[str, ...]]:
    """The saved ladders; a corrupt or unexpected value saves none of them."""
    try:
        value = json.loads(store.get_setting("autopilot_ladders", ""))
    except ValueError:
        return {}
    if not isinstance(value, dict):
        return {}
    try:
        return {
            "review": validate_models("review", value.get("review")),
            "worker": validate_models("worker", value.get("worker")),
        }
    except ConfigError:
        return {}


def save_ladders(
    store: RelayStore,
    review: Sequence[str],
    worker: Sequence[str],
    catalog: Catalog,
) -> None:
    """Store both ladders in one write; nothing is written unless both lists are valid."""
    review_validated = validate_models("review_models", list(review))
    worker_validated = validate_models("worker_models", list(worker))
    _check_plan("review_models", review_validated, catalog)
    _check_plan("worker_models", worker_validated, catalog)
    store.set_setting(
        "autopilot_ladders",
        json.dumps({"review": list(review_validated), "worker": list(worker_validated)}),
    )


def _check_plan(field: str, models: tuple[str, ...], catalog: Catalog) -> None:
    missing = [model for model in models if model not in catalog.models]
    if missing:
        raise ConfigError(
            f"{field} has {missing[0]}, which is not in your model list. Sign in to its "
            "provider with `opencode auth login`, then Refresh."
        )


def reset_ladders(store: RelayStore) -> None:
    store.set_setting("autopilot_ladders", "")
