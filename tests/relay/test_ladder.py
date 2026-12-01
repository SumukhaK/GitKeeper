from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay.ladder import is_paused, next_model, on_result, set_paused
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
