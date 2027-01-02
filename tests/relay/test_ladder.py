import json
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay import engines
from gitkeeper.relay.config import AutopilotConfig, Config, ConfigError
from gitkeeper.relay.ladder import (
    all_unavailable,
    has_saved_ladders,
    is_on,
    is_paused,
    model_notices,
    next_model,
    on_result,
    reset_ladders,
    review_models,
    save_catalog,
    save_ladders,
    save_tested_model,
    saved_catalog,
    set_on,
    set_paused,
    unavailable,
    worker_models,
)
from gitkeeper.relay.ladder import (
    tested_entries as entries_tested,
)
from gitkeeper.relay.ladder import (
    tested_models as records_tested,
)
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import OpenCodeEngine, RunResult
from gitkeeper.relay.store import RelayStore

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def test_next_model_returns_the_first_model_when_nothing_is_resting() -> None:
    assert next_model(["a/model", "b/model"], {}, NOW) == "a/model"


def test_next_model_skips_a_model_resting_now_and_returns_the_next_one() -> None:
    resting = {"a/model": NOW + timedelta(minutes=30)}
    assert next_model(["a/model", "b/model"], resting, NOW) == "b/model"


def test_next_model_returns_a_model_again_once_its_rest_is_over() -> None:
    resting = {"a/model": NOW + timedelta(minutes=30)}
    assert next_model(["a/model"], resting, NOW + timedelta(minutes=30)) == "a/model"


def test_next_model_returns_none_when_every_model_is_resting() -> None:
    resting = {
        "a/model": NOW + timedelta(minutes=30),
        "b/model": NOW + timedelta(minutes=60),
    }
    assert next_model(["a/model", "b/model"], resting, NOW) is None


@pytest.mark.parametrize("error_kind", ["none", "other"])
def test_on_result_ignores_results_that_are_not_limits(tmp_path, error_kind: str) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        on_result(store, "a/model", RunResult("", error_kind, "raw"), NOW, 60)
        assert store.resting_models(NOW) == {}
    finally:
        store.close()


def test_on_result_rests_a_limited_model_for_the_retry_after_minutes(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        on_result(store, "a/model", RunResult("", "limit", "quota exceeded"), NOW, 60)
        expected = NOW + timedelta(minutes=60)
        assert store.resting_models(NOW) == {"a/model": expected}
        assert store.resting_models(expected + timedelta(minutes=1)) == {}
    finally:
        store.close()


@pytest.mark.parametrize(
    ("message", "until"),
    [
        (
            "Seat spend budget exhausted. Resets 2026-12-02 15:27 UTC. Still available: week",
            datetime(2026, 12, 2, 15, 27, tzinfo=timezone.utc),
        ),
        ("Resets 2026-12-02 11:59 UTC.", NOW + timedelta(minutes=60)),  # Already past.
        ("Resets 2026-13-45 99:99 UTC.", NOW + timedelta(minutes=60)),
    ],
)
def test_a_limited_model_rests_until_the_moment_the_limit_names(tmp_path, message, until) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        on_result(store, "a/model", RunResult("", "limit", message), NOW, 60)
        assert store.resting_models(NOW) == {"a/model": until}
    finally:
        store.close()


def test_a_limited_model_comes_back_after_its_rest(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        on_result(store, "a/model", RunResult("", "limit", "429"), NOW, 30)
        models = ["a/model", "b/model"]
        assert next_model(models, store.resting_models(NOW), NOW) == "b/model"
        later = NOW + timedelta(minutes=31)
        assert next_model(models, store.resting_models(later), later) == "a/model"
    finally:
        store.close()


def test_pause_is_off_by_default_and_survives_a_restart(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    assert is_paused(store) is False
    set_paused(store, True)
    assert is_paused(store) is True
    store.close()

    reopened = RelayStore(path)
    try:
        assert is_paused(reopened) is True
        set_paused(reopened, False)
        assert is_paused(reopened) is False
    finally:
        reopened.close()


KIMI, FLASH, PRO = (
    "opencode-go/kimi-k3.1-pro",
    "opencode-go/deepseek-v4.1-flash",
    "opencode-go/deepseek-v4-pro",
)
LADDER_CONFIG = Config(
    owner="o",
    repositories=("o/r",),
    required_checks={"o/r": ("ci",)},
    autopilot=AutopilotConfig(review_models=(KIMI,), worker_models=(FLASH, PRO)),
)
GO_PLAN = Catalog(models=(KIMI, FLASH, PRO))


def test_the_switch_falls_back_to_config_until_a_control_saves_it(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    enabled = Config(
        owner="o",
        repositories=("o/r",),
        required_checks={"o/r": ("ci",)},
        autopilot=AutopilotConfig(enabled=True),
    )
    try:
        assert is_on(LADDER_CONFIG, store) is False
        set_on(store, True)
        assert is_on(LADDER_CONFIG, store) is True
        assert is_on(enabled, store) is True
        set_on(store, False)
        assert is_on(LADDER_CONFIG, store) is False
        assert is_on(enabled, store) is False
    finally:
        store.close()


def test_ladders_default_to_the_config_lists(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


def test_saved_ladders_live_under_one_key_until_reset(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        expected = json.dumps({"review": [PRO], "worker": [PRO, KIMI]})
        assert store.get_setting("autopilot_ladders", "") == expected
        assert review_models(LADDER_CONFIG, store) == (PRO,)
        assert worker_models(LADDER_CONFIG, store) == (PRO, KIMI)
        reset_ladders(store)
        assert store.get_setting("autopilot_ladders", "") == ""
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


@pytest.mark.parametrize(
    "review, worker, match",
    [
        ((KIMI,), (FLASH, "opencode-go/gpt-6-luna"), "not in your model list"),
        ((KIMI,), (FLASH, FLASH), f"{FLASH} is in the list twice"),
    ],
)
def test_invalid_ladders_are_rejected_without_saving(tmp_path, review, worker, match) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        with pytest.raises(ConfigError, match=match):
            save_ladders(store, review, worker, GO_PLAN)
        assert store.get_setting("autopilot_ladders", "") == ""
    finally:
        store.close()


@pytest.mark.parametrize(
    "raw",
    [
        "{not json",
        '["opencode-go/kimi-k3.1-pro"]',
        '{"review": "opencode-go/kimi-k3.1-pro", "worker": 7}',
        '{"worker": ["opencode-go/kimi-k3.1-pro"]}',
        '{"review": ["opencode-go/deepseek-v4-pro"], "worker": ["opencode-go/claude-fable-x"]}',
    ],
)
def test_a_corrupt_or_invalid_stored_value_falls_back_to_the_config_ladders(tmp_path, raw) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        store.set_setting("autopilot_ladders", raw)
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


def test_has_saved_ladders_reports_whether_a_valid_pair_is_saved(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert has_saved_ladders(store) is False
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        assert has_saved_ladders(store) is True
        store.set_setting("autopilot_ladders", "{not json")
        assert has_saved_ladders(store) is False
    finally:
        store.close()


ANTHROPIC = "anthropic/claude-sonnet-4-5"
ROUTER = "openrouter/anthropic/claude-sonnet-4.5"


def test_a_list_with_another_engine_is_saved_without_asking_opencodes_catalog(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setitem(engines.REGISTRY, "sarvam-code", OpenCodeEngine)
    sarvam = "sarvam-code:sarvam-105b"
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        save_ladders(store, (sarvam, KIMI), (KIMI, sarvam), Catalog((KIMI,)))
        assert review_models(LADDER_CONFIG, store) == (sarvam, KIMI)
        assert worker_models(LADDER_CONFIG, store) == (KIMI, sarvam)

        with pytest.raises(ConfigError, match="not in your model list"):
            save_ladders(store, (sarvam, "opencode-go/gone"), (KIMI,), Catalog((KIMI,)))


def test_an_unregistered_engine_cannot_be_saved(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        with pytest.raises(ConfigError):
            save_ladders(store, ("codex:gpt-5-codex",), (KIMI,), Catalog((KIMI,)))
        assert not has_saved_ladders(store)


def test_unavailable_lists_entries_missing_from_the_catalog_in_ladder_order() -> None:
    catalog = Catalog((ANTHROPIC,))
    assert unavailable((ROUTER, ANTHROPIC, KIMI), catalog) == (ROUTER, KIMI)
    assert unavailable((ANTHROPIC,), catalog) == ()


def test_unavailable_skips_entries_for_another_engine() -> None:
    assert unavailable(("claude-code:sonnet", KIMI), Catalog((ANTHROPIC,))) == (KIMI,)


def test_a_failed_catalog_read_makes_nothing_unavailable() -> None:
    assert unavailable((KIMI, ANTHROPIC), Catalog((), "timeout")) == ()


def test_the_last_good_catalog_is_kept_and_an_error_does_not_replace_it(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert saved_catalog(store) is None
        save_catalog(store, Catalog((ANTHROPIC, ROUTER)))
        save_catalog(store, Catalog((), "timeout"))
        assert saved_catalog(store) == Catalog((ANTHROPIC, ROUTER))
        save_catalog(store, Catalog(()))
        assert saved_catalog(store) == Catalog(())
    finally:
        store.close()


def test_all_unavailable_needs_a_saved_catalog_and_every_entry_missing(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert all_unavailable((KIMI,), store) is False
        save_catalog(store, Catalog((ANTHROPIC,)))
        assert all_unavailable((KIMI, FLASH), store) is True
        assert all_unavailable((KIMI, ANTHROPIC), store) is False
        store.set_setting("model_catalog", "not json")
        assert all_unavailable((KIMI,), store) is False
    finally:
        store.close()


TYPED = "sarvam-code:sarvam-105b"


def test_tested_models_keep_one_record_per_entry_and_role(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        save_tested_model(store, TYPED, "review", "2.3.4", True, NOW)
        save_tested_model(store, TYPED, "worker", "2.3.4", False, NOW)
        save_tested_model(store, TYPED, "review", "2.4.0", False, NOW)
        records = records_tested(store)
        assert [(r["entry"], r["role"]) for r in records] == [(TYPED, "worker"), (TYPED, "review")]
        assert records[1]["engine_version"] == "2.4.0"
        assert records[1]["tested_at"] == NOW.isoformat()
        store.set_setting("tested_models", "not json")
        assert (records_tested(store), entries_tested(store, "2.4.0")) == ([], set())
        store.set_setting("tested_models", "")
        for entry, ok in ((TYPED, True), ("sarvam-code:failed", False)):
            save_tested_model(store, entry, "review", "2.3.4", ok, NOW)
        assert entries_tested(store, "2.3.4", "review") == {TYPED}


@pytest.mark.parametrize(
    "wrong",
    [
        {"ok": "false"},
        {"entry": [TYPED]},
        {"role": "watcher"},
    ],
)
def test_tested_models_reject_a_wrong_type_or_role(wrong, tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        record = {
            "entry": TYPED,
            "role": "review",
            "engine_version": "2.3.4",
            "tested_at": NOW.isoformat(),
            "ok": True,
        }
        record.update(wrong)
        store.set_setting("tested_models", json.dumps([record]))
        assert (records_tested(store), entries_tested(store, "2.3.4")) == ([], set())


def test_model_notices_name_an_empty_ladder_and_the_skipped_entries() -> None:
    catalog = Catalog((ANTHROPIC, FLASH))
    assert model_notices((KIMI, PRO), (FLASH, ROUTER), catalog) == [
        ("no_review", (KIMI, PRO)),
        ("skipped", (ROUTER,)),
    ]
    assert model_notices((ANTHROPIC,), (KIMI,), catalog) == [("no_worker", (KIMI,))]
    assert model_notices((ANTHROPIC,), (FLASH,), catalog) == []
    assert model_notices((KIMI,), (PRO,), Catalog((), "timeout")) == []


@pytest.mark.parametrize("catalog", [Catalog((FLASH,)), Catalog((), "timeout")])
def test_model_notices_name_the_entries_of_an_engine_that_cannot_run(catalog) -> None:
    blocked = {"sarvam-code"}
    assert unavailable((TYPED, FLASH), catalog) == ()
    assert unavailable((TYPED, FLASH), catalog, blocked) == (TYPED,)
    assert model_notices((TYPED, FLASH), (FLASH,), catalog, blocked) == [("skipped", (TYPED,))]
    assert model_notices((TYPED,), (TYPED,), catalog, blocked) == [
        ("no_review", (TYPED,)),
        ("no_worker", (TYPED,)),
    ]
    assert unavailable((TYPED, FLASH), catalog, {"opencode"}) == (FLASH,)
