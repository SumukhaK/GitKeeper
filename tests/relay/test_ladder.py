import json
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay.config import AutopilotConfig, Config, ConfigError
from gitkeeper.relay.ladder import (
    is_paused,
    next_model,
    on_result,
    reset_ladders,
    review_models,
    save_ladders,
    set_paused,
    worker_models,
)
from gitkeeper.relay.model_catalog import Catalog
from gitkeeper.relay.opencode import RunResult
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


def test_ladders_default_to_the_config_lists(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


def test_save_ladders_stores_both_ladders_under_one_key_as_json(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        expected = json.dumps({"review": [PRO], "worker": [PRO, KIMI]})
        assert store.get_setting("autopilot_ladders", "") == expected
        assert store.get_setting("review_models", "absent") == "absent"
        assert store.get_setting("worker_models", "absent") == "absent"
        assert review_models(LADDER_CONFIG, store) == (PRO,)
        assert worker_models(LADDER_CONFIG, store) == (PRO, KIMI)
    finally:
        store.close()


def test_save_ladders_rejects_a_model_outside_the_go_plan_without_writing(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        with pytest.raises(ConfigError, match="not in your Go plan"):
            save_ladders(store, (KIMI,), (FLASH, "opencode-go/gpt-6-luna"), GO_PLAN)
        assert store.get_setting("autopilot_ladders", "") == ""
    finally:
        store.close()


def test_save_ladders_rejects_an_invalid_list_without_writing(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        with pytest.raises(ConfigError, match="worker_models"):
            save_ladders(store, (KIMI,), (FLASH, FLASH), GO_PLAN)
        assert store.get_setting("autopilot_ladders", "") == ""
    finally:
        store.close()


def test_reset_ladders_clears_the_single_key_and_returns_the_config_lists(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (KIMI,), GO_PLAN)
        reset_ladders(store)
        assert store.get_setting("autopilot_ladders", "") == ""
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


def test_a_non_json_stored_value_falls_back_to_the_config_ladders(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        store.set_setting("autopilot_ladders", "{not json")
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


@pytest.mark.parametrize(
    "raw",
    [
        '["opencode-go/kimi-k3.1-pro"]',
        '{"review": "opencode-go/kimi-k3.1-pro", "worker": 7}',
    ],
)
def test_a_wrong_shape_stored_value_falls_back_to_the_config_ladders(tmp_path, raw) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        save_ladders(store, (PRO,), (PRO, KIMI), GO_PLAN)
        store.set_setting("autopilot_ladders", raw)
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()


def test_one_saved_ladder_is_used_even_when_the_other_is_missing(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        store.set_setting("autopilot_ladders", json.dumps({"worker": [KIMI]}))
        assert review_models(LADDER_CONFIG, store) == (KIMI,)
        assert worker_models(LADDER_CONFIG, store) == (KIMI,)
    finally:
        store.close()


def test_a_stored_ladder_failing_validation_falls_back_for_that_ladder(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        raw = json.dumps({"review": [PRO], "worker": ["opencode-go/claude-fable-x"]})
        store.set_setting("autopilot_ladders", raw)
        assert review_models(LADDER_CONFIG, store) == (PRO,)
        assert worker_models(LADDER_CONFIG, store) == (FLASH, PRO)
    finally:
        store.close()
