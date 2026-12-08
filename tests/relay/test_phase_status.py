from gitkeeper.__main__ import _phase_status
from gitkeeper.relay.state import Phase, PrRecord


def record(phase, reason=None, number=18):
    return PrRecord("SumukhaK/Setu-mobile", number, "a" * 40, phase, 0, 0, None, reason)


def test_phase_changes_become_readable_activity_lines():
    assert _phase_status(record(Phase.ci_pending)) == "#18: CI running"
    assert _phase_status(record(Phase.review_needed)) == "#18: CI green"
    assert _phase_status(record(Phase.changes_requested)) == "#18: changes requested"
    assert _phase_status(record(Phase.ready_to_merge)) == "#18: ready to merge"
    assert _phase_status(record(Phase.done)) == "#18: done"


def test_blocked_phase_includes_the_reason():
    assert _phase_status(record(Phase.blocked, "worker_no_progress")) == (
        "#18: blocked (worker_no_progress)"
    )
