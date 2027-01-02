"""Model ladders and the pause switch for the autopilot."""

import json
import re
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta, timezone

from gitkeeper.relay.config import Config, ConfigError, validate_models
from gitkeeper.relay.engines import REGISTRY, label, split
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import OpenCodeEngine, RunResult
from gitkeeper.relay.store import RelayStore

PICK_MODELS = "waiting: pick models in Settings"
BUILDS_OFF = "waiting: builds are off"

_RESET_WINDOW = re.compile(
    r"resets?\s+in\s+((?:\d+\s*(?:days?|d|hours?|h|minutes?|m|seconds?|s)\b\s*)+)",
    re.IGNORECASE,
)
_RESET_PART = re.compile(r"(\d+)\s*(days?|d|hours?|h|minutes?|m|seconds?|s)\b", re.IGNORECASE)
_RESET_AT = re.compile(r"resets?\s+(\d{4}-\d\d-\d\d \d\d:\d\d) UTC\b", re.IGNORECASE)


def _time_until(moment: str, now: datetime) -> timedelta | None:
    try:
        reset = datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return reset - now if reset > now else None


def _reset_window(text: str, now: datetime) -> timedelta | None:
    if moment := _RESET_AT.search(text):
        return _time_until(moment[1], now)
    match = _RESET_WINDOW.search(text)
    if match is None:
        return None
    window = timedelta()
    for amount, unit in _RESET_PART.findall(match.group(1)):
        value = int(amount)
        key = unit.lower()[0]
        if key == "d":
            window += timedelta(days=value)
        elif key == "h":
            window += timedelta(hours=value)
        elif key == "m":
            window += timedelta(minutes=value)
        else:
            window += timedelta(seconds=value)
    return window if window > timedelta(0) else None


def next_model(models: Sequence[str], resting: Mapping[str, datetime], now: datetime) -> str | None:
    for model in models:
        until = resting.get(model)
        if until is None or until <= now:
            return model
    return None


def short_name(model: str) -> str:
    """The model as the owner reads it, with its engine when that is not OpenCode."""
    engine, name = split(model)
    if engine == OpenCodeEngine.name:
        return name.split("/", 1)[-1]
    return f"{name} ({label(model)})" if engine in REGISTRY else model


def name_in(model: str, models: Sequence[str]) -> str:
    """The short name, with the provider when another model in the list has the same one."""
    name = short_name(model)
    if any(other != model and short_name(other) == name for other in models):
        return f"{name} ({split(model)[1].partition('/')[0]})"
    return name


def waiting(role: str, store: RelayStore, models: Sequence[str], now: datetime) -> str:
    """The status line when every model in a ladder is resting."""
    resting = store.resting_models(now)
    until = min(resting[model] for model in models if model in resting)
    return f"waiting: all {role} models resting until {until.astimezone():%H:%M}"


def on_result(
    store: RelayStore,
    model: str,
    result: RunResult,
    now: datetime,
    retry_after_minutes: int,
) -> None:
    """Rest a limited model until the reset its engine reports, or the retry window."""
    if result.error_kind == "limit":
        window = _reset_window(result.raw_error, now)
        if window is None:
            window = timedelta(minutes=retry_after_minutes)
        store.rest_model(model, now + window)


def is_paused(store: RelayStore) -> bool:
    return store.get_setting("autopilot_paused", "false") == "true"


def set_paused(store: RelayStore, paused: bool) -> None:
    store.set_setting("autopilot_paused", "true" if paused else "false")


def is_on(config: Config, store: RelayStore) -> bool:
    paused = store.get_setting("autopilot_paused", "")
    if not paused:
        return config.autopilot.enabled
    return paused != "true"


def set_on(store: RelayStore, enabled: bool) -> None:
    set_paused(store, not enabled)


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
    for models in (review, worker):
        if twice := next((model for model in models if models.count(model) > 1), ""):
            raise ConfigError(
                f"{twice} is in the list twice. Remove one of them.",
                key="config.modelTwice",
                values={"model": twice},
            )
    review_validated = validate_models("review_models", list(review))
    worker_validated = validate_models("worker_models", list(worker))
    _check_plan("review_models", review_validated, catalog)
    _check_plan("worker_models", worker_validated, catalog)
    store.set_setting(
        "autopilot_ladders",
        json.dumps({"review": list(review_validated), "worker": list(worker_validated)}),
    )


def _check_plan(field: str, models: tuple[str, ...], catalog: Catalog) -> None:
    missing = [m for m in models if not _names_engine(m) and m not in catalog.models]
    if missing:
        raise ConfigError(
            f"{field} has {missing[0]}, which is not in your model list. Sign in to its "
            f"provider with `{OpenCodeEngine.login_hint}`, then Refresh models."
        )


def unavailable(
    models: Sequence[str], catalog: Catalog, blocked: Collection[str] = ()
) -> tuple[str, ...]:
    """Entries of a `blocked` engine, and OpenCode ones missing from a catalog that was read."""
    return tuple(
        model
        for model in models
        if split(model)[0] in blocked
        or not (catalog.error or _names_engine(model) or model in catalog.models)
    )


def _names_engine(entry: str) -> bool:
    """Whether the entry is `engine:model`; OpenCode's catalog says nothing about those."""
    return split(entry)[1] != entry


def model_notices(
    review: Sequence[str],
    worker: Sequence[str],
    catalog: Catalog,
    blocked: Collection[str] = (),
) -> list[tuple[str, tuple[str, ...]]]:
    """`no_review` / `no_worker` for a ladder with nothing to run, then the `skipped` rest."""
    notices: list[tuple[str, tuple[str, ...]]] = []
    skipped: list[str] = []
    for role, models in (("review", review), ("worker", worker)):
        missing = unavailable(models, catalog, blocked)
        if missing and len(missing) == len(models):
            notices.append((f"no_{role}", missing))
        else:
            skipped.extend(model for model in missing if model not in skipped)
    if skipped:
        notices.append(("skipped", tuple(skipped)))
    return notices


def save_catalog(store: RelayStore, catalog: Catalog) -> None:
    """Keep the last catalog that was read without an error, for the relay thread."""
    if not catalog.error:
        store.set_setting("model_catalog", json.dumps(list(catalog.models)))


def saved_catalog(store: RelayStore) -> Catalog | None:
    try:
        value = json.loads(store.get_setting("model_catalog", ""))
    except ValueError:
        return None
    if not isinstance(value, list) or not all(isinstance(model, str) for model in value):
        return None
    return Catalog(tuple(value))


def save_tested_model(store, entry, role, version, ok, now=None) -> None:
    """Keep one record per entry and role; a new test replaces the old one."""
    records = [r for r in tested_models(store) if (r["entry"], r["role"]) != (entry, role)]
    records.append(
        {
            "entry": entry,
            "role": role,
            "engine_version": version,
            "tested_at": (now or datetime.now(timezone.utc)).isoformat(),
            "ok": bool(ok),
        }
    )
    store.set_setting("tested_models", json.dumps(records))


def tested_models(store: RelayStore) -> list[dict]:
    """The saved test records; a corrupt or unexpected value saves none of them."""
    try:
        value = json.loads(store.get_setting("tested_models", ""))
    except ValueError:
        return []
    strings = ("entry", "role", "engine_version", "tested_at")
    if not isinstance(value, list) or not all(
        isinstance(r, dict)
        and all(field in r for field in (*strings, "ok"))
        and all(isinstance(r[field], str) for field in strings)
        and isinstance(r["ok"], bool)
        and r["role"] in ("review", "worker")
        for r in value
    ):
        return []
    return value


def tested_entries(store: RelayStore, version: str, role: str | None = None) -> set[str]:
    """The different entries that passed on the installed version, for one or both roles."""
    return {
        r["entry"]
        for r in tested_models(store)
        if r["ok"] and r["engine_version"] == version and (role is None or r["role"] == role)
    }


def all_unavailable(models: Sequence[str], store: RelayStore) -> bool:
    """True only when a saved catalog shows that no entry of the ladder can run."""
    catalog = saved_catalog(store)
    return catalog is not None and len(unavailable(models, catalog)) == len(models)


def save_engines_off(store: RelayStore, reasons: Mapping[str, str]) -> None:
    """Keep why an engine can't run ("missing" or "signedOut"), for the relay thread and Home."""
    store.set_setting("engines_off", json.dumps(dict(reasons)))


def builds_off(models: Sequence[str], store: RelayStore) -> tuple[str, str] | None:
    """The first build model's engine and why it can't run, when no build model can."""
    reasons = json.loads(store.get_setting("engines_off", "{}"))
    names = [split(model)[0] for model in models]
    if not names or any(name not in reasons for name in names):
        return None
    return label(models[0]), reasons[names[0]]


def no_builds(models: Sequence[str], store: RelayStore) -> str:
    """The status line when no build model can run at all; empty when one can."""
    if builds_off(models, store):
        return BUILDS_OFF
    return PICK_MODELS if all_unavailable(models, store) else ""


def reset_ladders(store: RelayStore) -> None:
    store.set_setting("autopilot_ladders", "")
