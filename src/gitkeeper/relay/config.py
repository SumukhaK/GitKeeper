"""Validated local configuration for the review relay."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import tomllib

EXAMPLE = """owner = "SumukhaK"
repositories = ["SumukhaK/Setu-mobile"]

[required_checks]
"SumukhaK/Setu-mobile" = ["build", "test"]

[autopilot]
enabled = true
merge = "auto"
review_models = ["opencode/claude-opus-5-5", "opencode/claude-sonnet-5-5"]
worker_models = [
    "opencode/beam-free",
    "opencode/deepseek-v4.1-flash-free",
    "opencode/deepseek-v4.1-flash",
    "opencode/deepseek-v4-pro",
    "opencode/glm-5.3",
    "opencode/glm-5.3-flash",
]
retry_after_minutes = 60
limit_patterns = [
    "rate limit",
    "quota",
    "429",
    "insufficient",
    "usage limit",
    "model not found",
    "deprecated",
    "410",
]
review_timeout_s = 900
fix_timeout_s = 1800
"""
_REPOSITORY_NAME = re.compile(r"[A-Za-z0-9_.-]+")
_LOGIN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


class ConfigError(ValueError):
    """A friendly local configuration failure."""


@dataclass(frozen=True)
class AutopilotConfig:
    enabled: bool = False
    merge: str = "auto"
    review_models: tuple[str, ...] = (
        "opencode/claude-opus-5-5",
        "opencode/claude-sonnet-5-5",
    )
    worker_models: tuple[str, ...] = (
        "opencode/beam-free",
        "opencode/deepseek-v4.1-flash-free",
        "opencode/deepseek-v4.1-flash",
        "opencode/deepseek-v4-pro",
        "opencode/glm-5.3",
        "opencode/glm-5.3-flash",
    )
    retry_after_minutes: int = 60
    limit_patterns: tuple[str, ...] = (
        "rate limit",
        "quota",
        "429",
        "insufficient",
        "usage limit",
        "model not found",
        "deprecated",
        "410",
    )
    review_timeout_s: int = 900
    fix_timeout_s: int = 1800


@dataclass(frozen=True)
class Config:
    owner: str
    repositories: tuple[str, ...]
    required_checks: dict[str, tuple[str, ...]]
    autopilot: AutopilotConfig = field(default_factory=AutopilotConfig)


def _names(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(name, str) and bool(name) and name == name.strip() for name in value)
        and len(set(value)) == len(value)
    )


def _models(value: object) -> bool:
    return _names(value) and all("claude-fable" not in name.lower() for name in value)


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
    allowed_top = {"owner", "repositories", "required_checks", "autopilot"}
    if not ({"owner", "repositories", "required_checks"} <= set(raw) <= allowed_top):
        raise ConfigError(
            "unknown config key; use exactly owner, repositories, required_checks and autopilot."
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

    autopilot = _parse_autopilot(raw.get("autopilot", {}))
    return Config(
        owner,
        tuple(repositories),
        {repo: tuple(checks[repo]) for repo in repositories},
        autopilot,
    )


def _parse_autopilot(ap_raw: object) -> AutopilotConfig:  # noqa: C901
    if not isinstance(ap_raw, dict):
        raise ConfigError("autopilot must be a table.")
    allowed_ap = {
        "enabled",
        "merge",
        "review_models",
        "worker_models",
        "retry_after_minutes",
        "limit_patterns",
        "review_timeout_s",
        "fix_timeout_s",
    }
    if set(ap_raw) - allowed_ap:
        raise ConfigError("unknown autopilot key.")
    enabled = ap_raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError("autopilot.enabled must be a bool.")
    merge = ap_raw.get("merge", "auto")
    if merge not in ("auto", "manual"):
        raise ConfigError("autopilot.merge must be auto or manual.")
    review_models_raw = ap_raw.get("review_models", list(AutopilotConfig.review_models))
    if not _models(review_models_raw):
        raise ConfigError(
            "autopilot.review_models must be non-empty unique provider/model strings."
        )
    worker_models_raw = ap_raw.get("worker_models", list(AutopilotConfig.worker_models))
    if not _models(worker_models_raw):
        raise ConfigError(
            "autopilot.worker_models must be non-empty unique provider/model strings."
        )
    retry_after_minutes = ap_raw.get("retry_after_minutes", 60)
    if (
        isinstance(retry_after_minutes, bool)
        or not isinstance(retry_after_minutes, int)
        or not (1 <= retry_after_minutes <= 1440)
    ):
        raise ConfigError("autopilot.retry_after_minutes must be an int 1-1440.")
    limit_patterns_raw = ap_raw.get("limit_patterns", list(AutopilotConfig.limit_patterns))
    if not _names(limit_patterns_raw):
        raise ConfigError("autopilot.limit_patterns must be non-empty unique strings.")
    review_timeout_s = ap_raw.get("review_timeout_s", 900)
    if (
        isinstance(review_timeout_s, bool)
        or not isinstance(review_timeout_s, int)
        or review_timeout_s < 1
    ):
        raise ConfigError("autopilot.review_timeout_s must be a positive int.")
    fix_timeout_s = ap_raw.get("fix_timeout_s", 1800)
    if isinstance(fix_timeout_s, bool) or not isinstance(fix_timeout_s, int) or fix_timeout_s < 1:
        raise ConfigError("autopilot.fix_timeout_s must be a positive int.")

    return AutopilotConfig(
        enabled=enabled,
        merge=merge,
        review_models=tuple(review_models_raw),
        worker_models=tuple(worker_models_raw),
        retry_after_minutes=retry_after_minutes,
        limit_patterns=tuple(limit_patterns_raw),
        review_timeout_s=review_timeout_s,
        fix_timeout_s=fix_timeout_s,
    )
