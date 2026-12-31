"""Kitsune grows with the finished work: each repository has its own, with its own tails."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence

from gitkeeper.relay.live_steps import LiveStep

SHOWN_REPOSITORY = "kitsune.repository"
# The finished steps from which she has two, three, ... nine tails.
_NEXT_TAIL = (10, 30, 60, 100, 150, 210, 280, 360)


def tails_for(steps: int) -> int:
    return 1 + bisect_right(_NEXT_TAIL, steps)


def shown_repository(current: str, runs: Sequence[LiveStep]) -> str:
    """She stays while a model works in her repository, then goes where the newest run is."""
    if not runs or any(run.repository == current for run in runs):
        return current
    return max(runs, key=lambda run: run.started_at).repository
