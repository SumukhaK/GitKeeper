"""Kitsune grows with the finished work: each repository has its own, with its own tails."""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from gitkeeper.relay.live_steps import LiveStep

HOUSEHOLD = "kitsune.household"  # a settings key
COLOURS = 6  # how many Kitsune.qml can draw
_AT_HOME = 3
# The finished steps from which she has two, three, ... nine tails.
_NEXT_TAIL = (10, 30, 60, 100, 150, 210, 280, 360)


def tails_for(steps: int) -> int:
    return 1 + bisect_right(_NEXT_TAIL, steps)


def _once(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(names))


@dataclass(frozen=True)
class Household:
    """Whose Kitsune is up, and what has to survive a restart about the others."""

    shown: str = ""
    known: tuple[str, ...] = ()  # in the order of their first activity, which gives the colours
    worked: tuple[str, ...] = ()  # the last one first

    @classmethod
    def load(cls, saved: str) -> Household:
        try:
            data = json.loads(saved)
            return cls(str.strip(data["shown"]), tuple(data["known"]), tuple(data["worked"]))
        except (ValueError, KeyError, TypeError):
            return cls()

    def dump(self) -> str:
        return json.dumps(asdict(self))

    def look(self, runs: Sequence[LiveStep], active: Sequence[str]) -> Household:
        """She stays while a model works in her repository, then goes where the newest run is.

        With no model at work, the last one stays up as long as her repository is active.
        """
        newest = [run.repository for run in sorted(runs, key=_started, reverse=True)]
        worked = _once((*newest, *self.worked))
        shown = self.shown
        if newest and shown not in newest:
            shown = newest[0]
        elif not newest and active and shown not in active:
            shown = next((name for name in worked if name in active), active[0])
        known = _once(name for name in (*self.known, shown, *newest, *active) if name)
        return Household(shown, known, worked)

    def at_home(self, active: Sequence[str]) -> list[dict]:
        """The one who is up, then the ones worked on last among the other active ones."""
        names = _once((self.shown, *(name for name in self.worked if name in active), *active))
        return [
            {"repository": name, "colour": self.known.index(name) % COLOURS}
            for name in names[:_AT_HOME]
            if name
        ]


def _started(run: LiveStep):
    return run.started_at
