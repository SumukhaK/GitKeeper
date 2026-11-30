from pathlib import Path

import pytest

from gitkeeper.relay.config import (
    EXAMPLE,
    ConfigError,
    data_dir,
    load_config,
    store_path,
)

REPO = "SumukhaK/Setu-mobile"
OWNER = "SumukhaK"


def write_config(path, text=EXAMPLE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_data_paths_follow_the_platform(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert data_dir(windows=True) == tmp_path / "local" / "GitKeeper"
    assert data_dir(windows=False) == tmp_path / "home" / ".gitkeeper"
    assert store_path(windows=False) == tmp_path / "home" / ".gitkeeper" / "relay.sqlite3"


def test_load_config_reads_the_pilot_shape(tmp_path):
    config = load_config(write_config(tmp_path / "config.toml"))
    assert config.owner == OWNER
    assert config.repositories == (REPO,)
    assert config.required_checks == {REPO: ("build", "test")}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (EXAMPLE.replace("\n[required_checks]", "\nunknown = true\n[required_checks]"), "unknown"),
        ('owner = "SumukhaK"\nrepositories = []\n[required_checks]\n', "repositories"),
        (EXAMPLE.replace(' = ["build", "test"]', " = []"), "required_checks"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile" = ["build", "test"]\n', ""), "required_checks"),
        (EXAMPLE + '\n[required_checks."SumukhaK/other"]\nbuild = ["build"]\n', "required_checks"),
        (EXAMPLE.replace('["build", "test"]', '"build"'), "required_checks"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile"', '"not-a-repository"', 1), "repository"),
        ("not = [valid", "TOML"),
    ],
)
def test_load_config_rejects_invalid_settings(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path / "config.toml", text))


def test_missing_config_names_the_path_and_shows_an_example(tmp_path):
    path = tmp_path / "missing" / "config.toml"
    with pytest.raises(ConfigError) as caught:
        load_config(path)
    assert str(path) in str(caught.value)
    assert EXAMPLE in str(caught.value)
