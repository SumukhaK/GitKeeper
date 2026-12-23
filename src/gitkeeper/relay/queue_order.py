"""Every rule for the order of the task queue, with no reading or writing."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import chain, zip_longest
from typing import TypeVar

from gitkeeper.relay.github_reads import TaskCandidate

MIXED = "mixed"
GROUPED = "grouped"

TaskKey = tuple[str, int]
_Item = TypeVar("_Item")


@dataclass(frozen=True)
class QueueState:
    """One saved sequence of (repository, issue number), and how it is laid out."""

    sequence: tuple[TaskKey, ...] = ()
    mode: str = MIXED
    group_order: tuple[str, ...] = ()


def _key(task: TaskCandidate) -> TaskKey:
    return task.repository, task.number


def _groups(state: QueueState) -> dict[str, list[TaskKey]]:
    """Each repository's tasks in sequence order; repositories in group order."""
    groups: dict[str, list[TaskKey]] = {repository: [] for repository in state.group_order}
    for key in state.sequence:
        groups.setdefault(key[0], []).append(key)
    return groups


def merge(
    state: QueueState,
    candidates: Iterable[TaskCandidate],
    repositories: Sequence[str],
    unreadable: Collection[str] = (),
) -> tuple[QueueState, tuple[TaskKey, ...]]:
    """Add unseen tasks at the end, oldest first, and drop those that are gone.

    repositories is the Settings order. A repository named in unreadable keeps its tasks:
    not finding them there says nothing about whether they are still open.
    """
    present = [_key(task) for task in sorted(candidates, key=lambda task: task.created_at)]
    known = set(state.sequence)
    new = tuple(key for key in present if key not in known)
    kept = tuple(
        key
        for key in state.sequence
        if key in present or (key[0] in unreadable and key[0] in repositories)
    )
    order = [repository for repository in state.group_order if repository in repositories]
    order += [repository for repository in repositories if repository not in order]
    return replace(state, sequence=kept + new, group_order=tuple(order)), new


def effective_order(state: QueueState) -> tuple[TaskKey, ...]:
    """The order the owner sees and GitKeeper builds in."""
    if state.mode == MIXED:
        return state.sequence
    return tuple(chain.from_iterable(_groups(state).values()))


def _move_within(
    items: Iterable[_Item], item: _Item, to_index: int, belongs: Callable[[_Item], bool]
) -> tuple[_Item, ...]:
    """Move item among the items that belong together; every other item keeps its place."""
    items = tuple(items)
    mine = [other for other in items if belongs(other)]
    mine.remove(item)
    mine.insert(max(0, min(to_index, len(mine))), item)
    refill = iter(mine)
    return tuple(next(refill) if belongs(other) else other for other in items)


def move(state: QueueState, key: TaskKey, to_index: int) -> QueueState:
    """Move a task to an index of the effective order; By repository keeps it in its group."""
    if state.mode == MIXED:
        return replace(state, sequence=_move_within(state.sequence, key, to_index, lambda _: True))
    group_start = 0
    for repository, tasks in _groups(state).items():
        if repository == key[0]:
            break
        group_start += len(tasks)
    sequence = _move_within(
        state.sequence, key, to_index - group_start, lambda other: other[0] == key[0]
    )
    return replace(state, sequence=sequence)


def move_group(state: QueueState, repository: str, to_index: int) -> QueueState:
    """Move a repository to an index among the groups that have tasks."""
    groups = _groups(state)
    order = _move_within(groups, repository, to_index, lambda other: bool(groups[other]))
    return replace(state, group_order=order)


def adopt(state: QueueState, wanted: QueueState) -> QueueState:
    """Take over another state's order, for the tasks that state still has.

    Tasks that only state knows go last, so an order made a moment ago loses none of them.
    """
    present, placed = set(state.sequence), set(wanted.sequence)
    kept = tuple(key for key in wanted.sequence if key in present)
    added = tuple(key for key in state.sequence if key not in placed)
    return replace(wanted, sequence=kept + added)


def arrange(state: QueueState, how: str, candidates: Iterable[TaskCandidate]) -> QueueState:
    """Reorder the whole sequence once. Tasks not in candidates go last for "oldest"."""
    tasks = {_key(task): task for task in candidates}
    if how == "oldest":
        ages = {key: task.created_at for key, task in tasks.items()}
        return replace(
            state,
            sequence=tuple(
                sorted(state.sequence, key=lambda key: (key not in ages, ages.get(key, "")))
            ),
        )
    if how == "take_turns":
        rounds = zip_longest(*_groups(state).values())
        turns = tuple(key for key in chain.from_iterable(rounds) if key is not None)
        return replace(state, sequence=turns, mode=MIXED)
    if how == "by_repository":
        return replace(state, sequence=tuple(chain.from_iterable(_groups(state).values())))
    if how == "ready_first":
        blocked = {key for key, task in tasks.items() if task.open_blockers > 0}
        return replace(
            state, sequence=tuple(sorted(state.sequence, key=lambda key: key in blocked))
        )
    raise ValueError(f"unknown arrangement: {how}")
