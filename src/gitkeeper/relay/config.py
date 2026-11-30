"""Validated local configuration for the review relay."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import tomllib

EXAMPLE = """owner = "SumukhaK"
repositories = ["SumukhaK/Setu-mobile"]

[required_checks]
"SumukhaK/Setu-mobile" = ["build", "test"]
"""
_REPOSITORY_NAME = re.compile(r"[A-Za-z0-9_.-]+")
_LOGIN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


class ConfigError(ValueError):
    """A friendly local configuration failure."""


@dataclass(frozen=True)
class Config:
    owner: str
    repositories: tuple[str, ...]
    required_checks: dict[str, tuple[str, ...]]


def _names(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(name, str) and bool(name) and name == name.strip() for name in value)
        and len(set(value)) == len(value)
    )


def _repository(value: str) -> bool:
    if value.count("/") != 1:
        return False
    owner, name = value.split("/")
    return (
        len(owner) <= 39
        and _LOGIN.fullmatch(owner) is not None
        and _REPOSITORY_NAME.fullmatch(name) is not None
    )


def data_dir(*, windows: bool | None = None) -> Path:
    windows = sys.platform == "win32" if windows is None else windows
    local = os.environ.get("LOCALAPPDATA") if windows else None
    if windows and not local:
        raise ConfigError("LOCALAPPDATA is not set; cannot locate GitKeeper settings.")
    return Path(local) / "GitKeeper" if windows else Path.home() / ".gitkeeper"


def store_path(*, windows: bool | None = None) -> Path:
    return data_dir(windows=windows) / "relay.sqlite3"


def load_config(path: str | Path | None = None) -> Config:
    path = data_dir() / "config.toml" if path is None else Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(
            f"GitKeeper config not found: {path}\nCreate it with:\n{EXAMPLE}"
        ) from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Invalid TOML in {path}: {error}") from None
    except (OSError, UnicodeError) as error:
        raise ConfigError(f"Cannot read GitKeeper config at {path}: {error}") from None
    if set(raw) != {"owner", "repositories", "required_checks"}:
        raise ConfigError(
            "unknown config key; use exactly owner, repositories and required_checks."
        )
    owner, repositories, checks = raw["owner"], raw["repositories"], raw["required_checks"]
    if not isinstance(owner, str) or len(owner) > 39 or not _LOGIN.fullmatch(owner):
        raise ConfigError("owner must be a valid GitHub login without surrounding whitespace.")
    if not _names(repositories) or any(not _repository(repo) for repo in repositories):
        raise ConfigError("repositories must be unique, non-empty owner/repository values.")
    if (
        not isinstance(checks, dict)
        or set(checks) != set(repositories)
        or not all(_names(checks[repo]) for repo in repositories)
    ):
        raise ConfigError("required_checks must contain non-empty names for every repository.")
    return Config(owner, tuple(repositories), {repo: tuple(checks[repo]) for repo in repositories})
