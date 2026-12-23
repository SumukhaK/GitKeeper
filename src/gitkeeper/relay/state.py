"""Pure pull-request relay state machine."""

from dataclasses import dataclass, replace
from enum import Enum
from typing import Literal

MAX_CI_ATTEMPTS = 3
MAX_REVIEW_ROUNDS = 3
_BLOCKING_CHECKS = {"infra": "ci_infrastructure", "sha256": "sha256_checkout"}


class Phase(str, Enum):
    ci_pending = "ci_pending"
    ci_failed = "ci_failed"
    review_needed = "review_needed"
    awaiting_verdict = "awaiting_verdict"
    changes_requested = "changes_requested"
    ready_to_merge = "ready_to_merge"
    blocked = "blocked"
    done = "done"


@dataclass(frozen=True)
class PrRecord:
    repository: str
    number: int
    head_sha: str
    phase: Phase
    review_rounds: int
    ci_attempts: int
    reviewed_sha: str | None
    blocked_reason: str | None
    title: str = ""


@dataclass(frozen=True)
class PrFacts:
    head_sha: str
    is_open: bool
    is_merged: bool
    is_draft: bool
    checks: Literal["pending", "passed", "failed", "infra", "sha256", "missing"]
    repository: str = ""
    number: int = 0
    title: str = ""
    missing_checks: tuple[str, ...] = ()
    review_rounds: int = 0


def _new_record(facts: PrFacts, phase: Phase) -> PrRecord:
    return PrRecord(
        repository=facts.repository,
        number=facts.number,
        head_sha=facts.head_sha,
        phase=phase,
        review_rounds=facts.review_rounds,
        ci_attempts=0,
        reviewed_sha=None,
        blocked_reason=None,
        title=facts.title,
    )


def _ci_failure(record: PrRecord) -> PrRecord:
    if record.ci_attempts >= MAX_CI_ATTEMPTS:
        return replace(record, phase=Phase.blocked, blocked_reason="ci_attempts_exhausted")
    return replace(
        record,
        phase=Phase.ci_failed,
        ci_attempts=record.ci_attempts + 1,
        blocked_reason=None,
    )


def _blocked_reason(facts: PrFacts) -> str | None:
    if facts.checks == "missing":
        return "checks_missing: " + ", ".join(facts.missing_checks)
    return _BLOCKING_CHECKS.get(facts.checks)


def _from_checks(record: PrRecord, facts: PrFacts) -> PrRecord:
    reason = _blocked_reason(facts)
    if reason is not None:
        return replace(record, phase=Phase.blocked, blocked_reason=reason)
    if facts.checks == "failed":
        return _ci_failure(record)
    phase = Phase.ci_pending if facts.checks == "pending" else Phase.review_needed
    return replace(record, phase=phase, blocked_reason=None)


def _first_seen(facts: PrFacts) -> PrRecord:
    record = _new_record(facts, Phase.ci_pending)
    if record.review_rounds >= MAX_REVIEW_ROUNDS:
        return replace(record, phase=Phase.blocked, blocked_reason="review_rounds_exhausted")
    return _from_checks(record, facts)


def _new_head(record: PrRecord, facts: PrFacts) -> PrRecord:
    current = replace(record, head_sha=facts.head_sha, reviewed_sha=None)
    if record.phase is Phase.blocked and record.blocked_reason == "review_rounds_exhausted":
        return current
    return _from_checks(current, facts)


def advance(record: PrRecord | None, facts: PrFacts) -> PrRecord:
    if record is not None and facts.title and facts.title != record.title:
        record = replace(record, title=facts.title)
    if facts.is_merged or not facts.is_open:
        if record is None:
            return _new_record(facts, Phase.done)
        return replace(record, phase=Phase.done)
    if record is None:
        return _first_seen(facts)
    if record.phase is Phase.done:
        return _first_seen(facts)
    if facts.head_sha != record.head_sha:
        return _new_head(record, facts)
    if record.phase is Phase.ci_pending or _blocked_reason(facts) is not None:
        return _from_checks(record, facts)
    if record.phase is Phase.blocked and record.blocked_reason == _BLOCKING_CHECKS["infra"]:
        return _from_checks(record, facts)
    if record.phase is Phase.ci_failed and facts.checks == "passed":
        return replace(record, phase=Phase.review_needed, blocked_reason=None)
    return record


def infra_rerun_due(record: PrRecord, *, rerun_sha: str) -> bool:
    """An infrastructure block earns one automatic CI re-run per head; code failures none."""
    return (
        record.phase is Phase.blocked
        and record.blocked_reason == _BLOCKING_CHECKS["infra"]
        and record.head_sha != rerun_sha
    )


def packet_copied(record: PrRecord) -> PrRecord:
    if record.phase not in (Phase.review_needed, Phase.awaiting_verdict):
        raise ValueError(f"packet copy is not allowed from {record.phase.value}")
    return replace(record, phase=Phase.awaiting_verdict)


def unreviewed(record: PrRecord) -> PrRecord:
    if record.phase is not Phase.awaiting_verdict:
        raise ValueError(f"review reset is not allowed from {record.phase.value}")
    return replace(record, phase=Phase.review_needed, blocked_reason=None)


def verdict_recorded(record: PrRecord, approved: bool) -> PrRecord:
    if record.phase is not Phase.awaiting_verdict:
        raise ValueError(f"verdict is not allowed from {record.phase.value}")
    if approved:
        return replace(record, phase=Phase.ready_to_merge, reviewed_sha=record.head_sha)
    rounds = record.review_rounds + 1
    if rounds >= MAX_REVIEW_ROUNDS:
        return replace(
            record,
            phase=Phase.blocked,
            review_rounds=rounds,
            reviewed_sha=None,
            blocked_reason="review_rounds_exhausted",
        )
    return replace(
        record,
        phase=Phase.changes_requested,
        review_rounds=rounds,
        reviewed_sha=None,
    )


def merged(record: PrRecord) -> PrRecord:
    if record.phase is not Phase.ready_to_merge:
        raise ValueError(f"merged is not allowed from {record.phase.value}")
    return replace(record, phase=Phase.done)


def owner_reset(record: PrRecord, *, changes_open: bool = False) -> PrRecord:
    """Restart a blocked PR: at the fix when a review of this head asked for changes."""
    if record.phase is not Phase.blocked:
        raise ValueError(f"owner reset is not allowed from {record.phase.value}")
    return replace(
        record,
        phase=Phase.changes_requested if changes_open else Phase.ci_pending,
        review_rounds=0,
        ci_attempts=0,
        reviewed_sha=None,
        blocked_reason=None,
    )


def block(record: PrRecord, reason: str) -> PrRecord:
    if record.phase is Phase.done:
        raise ValueError(f"block is not allowed from {record.phase.value}")
    return replace(record, phase=Phase.blocked, blocked_reason=reason)
