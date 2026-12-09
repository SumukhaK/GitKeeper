"""Frozen check and pull-request snapshot contracts used by the v1 relay.

These values describe durable queue state. They do not perform storage, GitHub,
worker, UI-framework, or workflow operations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

_SHA_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_CHECK_RUN_PATTERN = re.compile(r"[0-9]+")
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")

OWNER_LOGIN = "SumukhaK"


def is_repository_name(value: object) -> bool:
    """True only for an exact ``owner/repository`` name."""

    return isinstance(value, str) and _REPOSITORY_PATTERN.match(value) is not None


def _invalid(field: str) -> ValueError:
    return ValueError(f"Invalid {field}.")


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _invalid(field)
    return value.strip()


def _optional_string(value: object, field: str) -> str | None:
    return None if value is None else _string(value, field)


def _repository(value: object, field: str = "repository") -> str:
    if not isinstance(value, str) or not is_repository_name(value):
        raise _invalid(field)
    return value


def _optional_repository(value: object, field: str) -> str | None:
    return None if value is None else _repository(value, field)


def _sha(value: object, field: str = "head_sha") -> str:
    if not isinstance(value, str) or _SHA_PATTERN.fullmatch(value) is None:
        raise _invalid(field)
    return value


def _integer(value: object, field: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise _invalid(field)
    return value


def _boolean(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise _invalid(field)
    return value


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise _invalid(field)
    return value.astimezone(timezone.utc)


def _tuple(value: object, field: str) -> tuple:
    if not isinstance(value, tuple):
        raise _invalid(field)
    return value


def _enum(value: object, enum_type: type[Enum], field: str) -> Enum:
    if not isinstance(value, enum_type):
        raise _invalid(field)
    return value


class CheckConclusion(str, Enum):
    success = "success"
    failure = "failure"
    neutral = "neutral"
    cancelled = "cancelled"
    skipped = "skipped"
    timed_out = "timed_out"
    action_required = "action_required"
    stale = "stale"
    startup_failure = "startup_failure"


class CheckOutcome(str, Enum):
    passed = "passed"
    deterministic_failure = "deterministic_failure"
    blocked = "blocked"
    unknown = "unknown"


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    check_run_id: str
    head_sha: str
    conclusion: CheckConclusion

    def __post_init__(self) -> None:
        object.__setattr__(self, "check_id", _string(self.check_id, "check_id"))
        run_id = _string(self.check_run_id, "check_run_id")
        if _CHECK_RUN_PATTERN.fullmatch(run_id) is None or int(run_id) <= 0:
            raise _invalid("check_run_id")
        object.__setattr__(self, "check_run_id", run_id)
        object.__setattr__(self, "head_sha", _sha(self.head_sha))
        object.__setattr__(self, "conclusion", _enum(self.conclusion, CheckConclusion, "conclusion"))


@dataclass(frozen=True)
class CheckState:
    head_sha: str
    required_check_ids: tuple[str, ...]
    results: tuple[CheckResult, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "head_sha", _sha(self.head_sha))
        required = _tuple(self.required_check_ids, "required_check_ids")
        if not required:
            raise _invalid("required_check_ids")
        normalized = tuple(_string(value, "required_check_id") for value in required)
        if len(set(normalized)) != len(normalized):
            raise _invalid("required_check_ids")
        object.__setattr__(self, "required_check_ids", normalized)
        results = _tuple(self.results, "results")
        if any(not isinstance(result, CheckResult) for result in results):
            raise _invalid("results")
        if any(result.check_id not in normalized for result in results):
            raise _invalid("results")
        run_ids = [result.check_run_id for result in results]
        if len(set(run_ids)) != len(run_ids):
            raise _invalid("results")
        object.__setattr__(self, "results", results)

    @property
    def outcome(self) -> CheckOutcome:
        for result in self.results:
            if result.head_sha != self.head_sha or result.conclusion not in (
                CheckConclusion.success,
                CheckConclusion.failure,
            ):
                return CheckOutcome.blocked
        counts = {check_id: 0 for check_id in self.required_check_ids}
        for result in self.results:
            counts[result.check_id] += 1
        if any(count != 1 for count in counts.values()):
            return CheckOutcome.unknown
        if any(result.conclusion is CheckConclusion.failure for result in self.results):
            return CheckOutcome.deterministic_failure
        return CheckOutcome.passed


@dataclass(frozen=True)
class PullRequestSnapshot:
    repository: str
    pr_number: int
    author: str | None
    head_repository: str | None
    head_sha: str
    is_open: bool
    is_draft: bool
    observed_at: datetime
    title: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "repository", _repository(self.repository))
        object.__setattr__(self, "pr_number", _integer(self.pr_number, "pr_number", 1))
        object.__setattr__(self, "author", _optional_string(self.author, "author"))
        object.__setattr__(self, "head_repository", _optional_repository(self.head_repository, "head_repository"))
        object.__setattr__(self, "head_sha", _sha(self.head_sha))
        object.__setattr__(self, "is_open", _boolean(self.is_open, "is_open"))
        object.__setattr__(self, "is_draft", _boolean(self.is_draft, "is_draft"))
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        if not isinstance(self.title, str):
            raise _invalid("title")

    @property
    def same_repository(self) -> bool:
        return self.head_repository == self.repository

    @property
    def author_is_owner(self) -> bool:
        return self.author == OWNER_LOGIN
