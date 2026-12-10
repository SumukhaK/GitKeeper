"""Validated local configuration for the review relay."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

EXAMPLE = """owner = "SumukhaK"
repositories = ["SumukhaK/Setu-mobile"]

[required_checks]
"SumukhaK/Setu-mobile" = ["build", "test"]

[autopilot]
enabled = true
review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]
worker_models = [
    "opencode-go/deepseek-v4.1-flash",
    "opencode-go/deepseek-v4-pro",
    "opencode-go/glm-5.3",
    "opencode-go/glm-5.3-flash",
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
    "402",
]
review_timeout_s = 900
fix_timeout_s = 1800
"""
_REPOSITORY_NAME = re.compile(r"[A-Za-z0-9_.-]+")
_LOGIN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


class ConfigError(ValueError):
    """A friendly local configuration failure."""

    def __init__(self, message: str, key: str = "", values: dict | None = None) -> None:
        super().__init__(message)
        self.key = key
        self.values = dict(values or {})


@dataclass(frozen=True)
class AutopilotConfig:
    enabled: bool = False
    review_models: tuple[str, ...] = (
        "opencode-go/kimi-k3.1-pro",
        "opencode-go/deepseek-v4-pro",
    )
    worker_models: tuple[str, ...] = (
        "opencode-go/deepseek-v4.1-flash",
        "opencode-go/deepseek-v4-pro",
        "opencode-go/glm-5.3",
        "opencode-go/glm-5.3-flash",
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
        "402",
    )
    review_timeout_s: int = 900
    fix_timeout_s: int = 1800


@dataclass(frozen=True)
class Config:
    owner: str
    repositories: tuple[str, ...]
    required_checks: dict[str, tuple[str, ...]]
    autopilot: AutopilotConfig = field(default_factory=AutopilotConfig)
    review_status: frozenset[str] = frozenset()


def _names(value: object, *, allow_empty: bool = False) -> bool:
    return (
        isinstance(value, list)
        and (allow_empty or bool(value))
        and all(isinstance(name, str) and bool(name) and name == name.strip() for name in value)
        and len(set(value)) == len(value)
    )


def is_model_id(name: str) -> bool:
    """`provider/model`, where the model part may hold more slashes."""
    provider, slash, model = name.partition("/")
    return bool(slash) and bool(provider) and bool(model) and name == name.strip()


def _models(value: object) -> bool:
    return (
        _names(value)
        and all("claude-fable" not in name.lower() for name in value)
        and all(is_model_id(name) for name in value)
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


def config_path(*, windows: bool | None = None) -> Path:
    return data_dir(windows=windows) / "config.toml"


def set_autopilot_enabled(path: str | Path, enabled: bool) -> None:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    section = None
    enabled_at = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section is not None:
                break
            if stripped == "[autopilot]":
                section = index
        elif section is not None and re.match(r"^\s*enabled\s*=", line):
            enabled_at = index
            break
    value = "true" if enabled else "false"
    if section is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(["[autopilot]", f"enabled = {value}"])
    elif enabled_at is not None:
        indent = lines[enabled_at][: len(lines[enabled_at]) - len(lines[enabled_at].lstrip())]
        lines[enabled_at] = f"{indent}enabled = {value}"
    else:
        lines.insert(section + 1, f"enabled = {value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    load_config(path)


def set_owner(path: str | Path, owner: str) -> None:
    """Rewrite the top-level owner login and keep the rest of the file."""
    if not isinstance(owner, str) or len(owner) > 39 or not _LOGIN.fullmatch(owner):
        raise ConfigError("owner must be a valid GitHub login.", key="config.ownerLogin")
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith("["):
            lines.insert(index, f'owner = "{owner}"')
            break
        if re.match(r"^\s*owner\s*=", line):
            lines[index] = f'owner = "{owner}"'
            break
    else:
        lines.insert(0, f'owner = "{owner}"')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    load_config(path)


@dataclass(frozen=True)
class RepositoryInput:
    repository: str
    pr_number: int | None = None


def _parse_repository_url(value: str) -> tuple[str, str, int | None]:
    parsed = urlsplit(value)
    host = parsed.netloc.lower()
    if parsed.scheme != "https" or host not in ("github.com", "www.github.com"):
        raise ConfigError(
            "Only github.com repository or pull request URLs are accepted.",
            key="config.githubUrlsOnly",
        )
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ConfigError(
            "The URL must name a repository: https://github.com/owner/repo",
            key="config.urlNeedsRepository",
        )
    owner, name, rest = parts[0], parts[1], parts[2:]
    if not rest or rest[0] == "tree":
        return owner, name, None
    if rest[0] != "pull":
        raise ConfigError(
            "Only repository, tree or pull request URLs are accepted.",
            key="config.urlKinds",
        )
    if len(rest) < 2 or not rest[1].isdigit() or int(rest[1]) < 1:
        raise ConfigError(
            "The pull request number is missing or invalid.",
            key="config.prNumber",
        )
    return owner, name, int(rest[1])


def parse_repository_input(text: str) -> RepositoryInput:
    value = text.strip()
    if not value:
        raise ConfigError(
            "Enter a repository such as owner/repo or a GitHub URL.",
            key="config.enterRepository",
        )
    if "://" in value:
        owner, name, pr_number = _parse_repository_url(value)
    else:
        owner, _, name = value.partition("/")
        if not owner or not name or "/" in name:
            raise ConfigError("Enter owner/repo.", key="config.enterOwnerRepo")
        pr_number = None
    if name.endswith(".git"):
        name = name[:-4]
    repository = f"{owner}/{name}"
    if not _repository(repository):
        raise ConfigError(
            f"{repository} is not a valid GitHub owner/repository.",
            key="config.invalidRepository",
            values={"repository": repository},
        )
    return RepositoryInput(repository, pr_number)


def _toml_array(values: Sequence[str]) -> str:
    quoted = ('"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"' for value in values)
    return "[" + ", ".join(quoted) + "]"


def save_repositories(
    path: str | Path,
    repositories: Sequence[str],
    required_checks: dict[str, Sequence[str]],
) -> None:
    path = Path(path)
    original = path.read_text(encoding="utf-8")
    if set(required_checks) != set(repositories):
        raise ConfigError(
            "required_checks must contain non-empty names for every repository.",
            key="config.checksPerRepository",
        )
    entries = [f'"{repo}" = {_toml_array(required_checks[repo])}' for repo in repositories]
    text = re.sub(
        r"(?m)^repositories\s*=\s*\[[^\]]*\]",
        f"repositories = {_toml_array(repositories)}",
        original,
        count=1,
    )
    opted_in = load_config(path).review_status
    kept = [repo for repo in repositories if repo in opted_in]
    lines = re.sub(
        r"(?m)^review_status\s*=\s*\[[^\]]*\]",
        f"review_status = {_toml_array(kept)}",
        text,
        count=1,
    ).splitlines()
    out: list[str] = []
    inside = inserted = False
    for line in lines:
        header = line.strip()
        if header.startswith("["):
            inside = header == "[required_checks]" or header.startswith("[required_checks.")
            if inside:
                if not inserted:
                    out += ["[required_checks]", *entries]
                    inserted = True
                continue
        if inside and re.match(r"^\s*[^#\s][^=]*=", line):
            if "#" in line:
                out.append("#" + line.split("#", 1)[1])
            continue
        out.append(line)
    if not inserted:
        at = next((n for n, line in enumerate(out) if line.startswith("repositories")), 0) + 1
        out[at:at] = ["", "[required_checks]", *entries]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    try:
        load_config(path)
    except ConfigError:
        path.write_text(original, encoding="utf-8")
        raise


def create_config(
    path: str | Path,
    owner: str,
    repositories: Sequence[str],
    required_checks: dict[str, Sequence[str]],
) -> None:
    """Write a first-run config with autopilot off, leaving no file on error."""
    path = Path(path)
    repositories = tuple(repositories)
    if not isinstance(owner, str) or not _LOGIN.fullmatch(owner):
        raise ConfigError("owner must be a valid GitHub login.", key="config.ownerLogin")
    if set(required_checks) != set(repositories):
        raise ConfigError(
            "required_checks must contain non-empty names for every repository.",
            key="config.checksPerRepository",
        )
    text = (
        "\n".join(
            [
                f'owner = "{owner}"',
                f"repositories = {_toml_array(repositories)}",
                "",
                "[required_checks]",
                *(f'"{repo}" = {_toml_array(required_checks[repo])}' for repo in repositories),
                "",
                "[autopilot]",
                "enabled = false",
            ]
        )
        + "\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.exists() else None
    path.write_text(text, encoding="utf-8")
    try:
        load_config(path)
    except ConfigError:
        if existing is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(existing, encoding="utf-8")
        raise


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
    allowed_top = {"owner", "repositories", "required_checks", "autopilot", "review_status"}
    if not ({"owner", "repositories", "required_checks"} <= set(raw) <= allowed_top):
        raise ConfigError(
            "unknown config key; use exactly owner, repositories, required_checks, "
            "review_status and autopilot."
        )
    owner, repositories, checks = raw["owner"], raw["repositories"], raw["required_checks"]
    if not isinstance(owner, str) or len(owner) > 39 or not _LOGIN.fullmatch(owner):
        raise ConfigError("owner must be a valid GitHub login without surrounding whitespace.")
    if not _names(repositories) or any(not _repository(repo) for repo in repositories):
        raise ConfigError("repositories must be unique, non-empty owner/repository values.")
    if (
        not isinstance(checks, dict)
        or set(checks) != set(repositories)
        or not all(_names(checks[repo], allow_empty=True) for repo in repositories)
    ):
        raise ConfigError(
            "required_checks must contain non-empty names for every repository.",
            key="config.checksPerRepository",
        )

    review_status = raw.get("review_status", [])
    if not _names(review_status, allow_empty=True) or not set(review_status) <= set(repositories):
        raise ConfigError("review_status must list configured repositories, each once.")

    autopilot = _parse_autopilot(raw.get("autopilot", {}))
    return Config(
        owner,
        tuple(repositories),
        {repo: tuple(checks[repo]) for repo in repositories},
        autopilot,
        frozenset(review_status),
    )


def _require_bool(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{label} must be a bool.")
    return value


def validate_models(field: str, models: object) -> tuple[str, ...]:
    """The rules every model ladder follows; raises ConfigError naming the field."""
    if not _models(models):
        raise ConfigError(
            f"{field} must be non-empty unique provider/model strings.",
            key="config.models",
            values={"field": field},
        )
    return tuple(models)


def _require_int_range(value: object, lo: int, hi: int, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (lo <= value <= hi):
        raise ConfigError(f"{label} must be an int {lo}-{hi}.")
    return value


def _require_positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{label} must be a positive int.")
    return value


def _parse_autopilot(ap_raw: object) -> AutopilotConfig:
    if not isinstance(ap_raw, dict):
        raise ConfigError("autopilot must be a table.")
    allowed_ap = {
        "enabled",
        "merge",  # retired; still accepted so an older config.toml keeps loading
        "review_models",
        "worker_models",
        "retry_after_minutes",
        "limit_patterns",
        "review_timeout_s",
        "fix_timeout_s",
    }
    if set(ap_raw) - allowed_ap:
        raise ConfigError("unknown autopilot key.")
    enabled = _require_bool(ap_raw.get("enabled", False), "autopilot.enabled")
    review_models_raw = ap_raw.get("review_models", list(AutopilotConfig.review_models))
    review_models = validate_models("autopilot.review_models", review_models_raw)
    worker_models_raw = ap_raw.get("worker_models", list(AutopilotConfig.worker_models))
    worker_models = validate_models("autopilot.worker_models", worker_models_raw)
    retry_after_minutes = _require_int_range(
        ap_raw.get("retry_after_minutes", 60), 1, 1440, "autopilot.retry_after_minutes"
    )
    limit_patterns_raw = ap_raw.get("limit_patterns", list(AutopilotConfig.limit_patterns))
    if not _names(limit_patterns_raw):
        raise ConfigError("autopilot.limit_patterns must be non-empty unique strings.")
    review_timeout_s = _require_positive_int(
        ap_raw.get("review_timeout_s", 900), "autopilot.review_timeout_s"
    )
    fix_timeout_s = _require_positive_int(
        ap_raw.get("fix_timeout_s", 1800), "autopilot.fix_timeout_s"
    )

    return AutopilotConfig(
        enabled=enabled,
        review_models=review_models,
        worker_models=worker_models,
        retry_after_minutes=retry_after_minutes,
        limit_patterns=tuple(limit_patterns_raw),
        review_timeout_s=review_timeout_s,
        fix_timeout_s=fix_timeout_s,
    )
