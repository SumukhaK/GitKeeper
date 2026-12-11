"""How long the relay waits before its next poll."""

from collections.abc import Iterable

from gitkeeper.relay.state import Phase

FAST = 15
WAITING_CAP = 60
IDLE_CAP = 300


def next_delay(previous: int, phases: Iterable[Phase], activity: bool) -> int:
    """Fast while CI runs or right after activity; otherwise double the previous delay.

    The cap is one minute while any PR waits on a person or a worker, and five minutes
    when nothing is open.
    """
    open_phases = set(phases) - {Phase.done}
    if activity or Phase.ci_pending in open_phases:
        return FAST
    return min(WAITING_CAP if open_phases else IDLE_CAP, previous * 2)
