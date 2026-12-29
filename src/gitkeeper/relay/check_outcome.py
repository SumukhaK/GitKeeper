"""Pure classification of one commit's required checks, shared by the poller and the fixer."""

from __future__ import annotations

from gitkeeper.queue.checks import CheckConclusion, CheckState

_INFRA = frozenset(
    {CheckConclusion.cancelled, CheckConclusion.timed_out, CheckConclusion.startup_failure}
)


def missing_checks(state: CheckState) -> tuple[str, ...]:
    """Required checks with no run yet."""
    seen = {item.check_id for item in state.results}
    return tuple(name for name in state.required_check_ids if name not in seen)


def check_outcome(state: CheckState, missing_expired: bool = False) -> str:
    """passed, failed, infra, pending or missing: what the required checks say now."""
    results = [item.conclusion for item in state.results]
    if CheckConclusion.failure in results:
        return "failed"
    if _INFRA.intersection(results):
        return "infra"
    if missing_checks(state):
        return "missing" if missing_expired else "pending"
    if all(item.conclusion is CheckConclusion.success for item in state.results):
        return "passed"
    return "pending"
