from dataclasses import replace

import pytest

from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import (
    GROUPED,
    MIXED,
    QueueState,
    arrange,
    effective_order,
    merge,
    move,
    move_group,
)

REPOSITORIES = ("a", "b", "c")


def keys(text):
    return tuple((name[0], int(name[1:])) for name in text.split())


def candidates(text, blocked=""):
    """Tasks in the order they were opened."""
    return [
        TaskCandidate(
            repository,
            number,
            "Task",
            "",
            f"2026-12-{day:02d}T09:00:00Z",
            int((repository, number) in keys(blocked)),
        )
        for day, (repository, number) in enumerate(keys(text), 1)
    ]


# The design's example (#527). It lists b3 twice; a task has one place, so it is here once.
MIXED_EXAMPLE = keys("a1 c1 c2 b2 b3 a2 a3 c3 b4")
GROUPED_EXAMPLE = keys("a1 a3 a2 b2 b3 b4 c3 c2 c1")
EXAMPLE = QueueState(MIXED_EXAMPLE, MIXED, REPOSITORIES)
IN_GROUPS = replace(EXAMPLE, mode=GROUPED)


def test_mixed_shows_the_design_example_as_saved():
    assert effective_order(EXAMPLE) == MIXED_EXAMPLE


def test_by_repository_reaches_the_design_example_and_keeps_the_interleaving():
    state = move(IN_GROUPS, ("a", 3), 1)
    state = move(state, ("c", 3), 6)
    state = move(state, ("c", 2), 7)

    assert effective_order(state) == GROUPED_EXAMPLE
    assert effective_order(replace(state, mode=MIXED)) == keys("a1 c3 c2 b2 b3 a3 a2 c1 b4")


def test_switching_layouts_changes_nothing_else():
    assert effective_order(IN_GROUPS) == keys("a1 a2 a3 b2 b3 b4 c1 c2 c3")
    assert effective_order(replace(IN_GROUPS, mode=MIXED)) == MIXED_EXAMPLE


def test_groups_follow_the_group_order_and_unlisted_repositories_go_last():
    state = replace(IN_GROUPS, group_order=("c", "a"))
    assert effective_order(state) == keys("c1 c2 c3 a1 a2 a3 b2 b3 b4")


@pytest.mark.parametrize(
    "task, to_index, sequence",
    [
        ("b4", 0, "b4 a1 c1 c2 b2 b3 a2 a3 c3"),
        ("a1", 2, "c1 c2 a1 b2 b3 a2 a3 c3 b4"),
        ("c1", 99, "a1 c2 b2 b3 a2 a3 c3 b4 c1"),
        ("c1", -1, "c1 a1 c2 b2 b3 a2 a3 c3 b4"),
    ],
)
def test_a_move_in_mixed_puts_the_task_at_the_index(task, to_index, sequence):
    assert move(EXAMPLE, *keys(task), to_index).sequence == keys(sequence)


@pytest.mark.parametrize(
    "to_index, sequence",
    [
        (3, "a1 c1 c2 b4 b2 a2 a3 c3 b3"),
        (0, "a1 c1 c2 b4 b2 a2 a3 c3 b3"),
        (4, "a1 c1 c2 b2 b4 a2 a3 c3 b3"),
        (8, "a1 c1 c2 b2 b3 a2 a3 c3 b4"),
    ],
)
def test_a_move_in_by_repository_changes_only_that_repositorys_slots(to_index, sequence):
    assert move(IN_GROUPS, ("b", 4), to_index).sequence == keys(sequence)


def test_a_move_of_an_unknown_task_is_refused():
    with pytest.raises(ValueError):
        move(EXAMPLE, ("a", 9), 0)


def test_moving_a_group_counts_only_groups_that_have_tasks():
    state = QueueState(keys("a1 b2 c3"), GROUPED, ("a", "empty", "b", "c"))

    moved = move_group(state, "c", 1)

    assert effective_order(moved) == keys("a1 c3 b2")
    assert moved.group_order == ("a", "empty", "c", "b")
    assert moved.sequence == state.sequence


def test_moving_a_group_that_is_not_in_the_group_order_yet():
    moved = move_group(replace(IN_GROUPS, group_order=("a",)), "c", 0)
    assert moved.group_order == ("c", "a", "b")


def test_merge_starts_oldest_first_with_the_groups_in_settings_order():
    state, new = merge(QueueState(), candidates("b2 a1 c3"), REPOSITORIES)

    assert state == QueueState(keys("b2 a1 c3"), MIXED, REPOSITORIES)
    assert new == keys("b2 a1 c3")


def test_merge_appends_new_tasks_oldest_first_and_drops_closed_ones():
    found = candidates("b9 a1 a7 c2")[::-1]

    state, new = merge(QueueState(keys("c2 b3 a1"), GROUPED, ("c",)), found, REPOSITORIES)

    assert state == QueueState(keys("c2 a1 b9 a7"), GROUPED, ("c", "a", "b"))
    assert new == keys("b9 a7")


def test_merge_keeps_the_tasks_of_a_repository_that_could_not_be_read():
    state, new = merge(EXAMPLE, candidates("a1 c2"), REPOSITORIES, unreadable=("b",))

    assert (state.sequence, new) == (keys("a1 c2 b2 b3 b4"), ())


def test_merge_forgets_a_repository_that_left_settings():
    state, _ = merge(EXAMPLE, candidates("a1 b2"), ("a", "b"), unreadable=("c",))

    assert state == QueueState(keys("a1 b2"), MIXED, ("a", "b"))


def test_merging_the_same_tasks_again_changes_nothing():
    found = candidates("a1 c1 c2 b2 b3 a2 a3 c3 b4")
    assert merge(EXAMPLE, found, REPOSITORIES) == (EXAMPLE, ())


@pytest.mark.parametrize(
    "how, sequence, mode",
    [
        ("oldest", "a2 b2 c2 a1 b3 c1 a3 b4 c3", GROUPED),
        ("take_turns", "c1 a1 b2 c2 a2 b3 c3 a3 b4", MIXED),
        ("by_repository", "c1 c2 c3 a1 a2 a3 b2 b3 b4", GROUPED),
        ("ready_first", "a1 c2 b2 a2 a3 c3 b4 c1 b3", GROUPED),
    ],
)
def test_arrange_reorders_the_whole_sequence_once(how, sequence, mode):
    found = candidates("a2 b2 c2 a1 b3 c1 a3 b4 c3", blocked="c1 b3")
    state = replace(IN_GROUPS, group_order=("c", "a", "b"))

    arranged = arrange(state, how, found)

    assert arranged == QueueState(keys(sequence), mode, ("c", "a", "b"))


def test_arrange_leaves_tasks_it_knows_nothing_about_at_the_end():
    found = candidates("b2 a1")
    assert arrange(EXAMPLE, "oldest", found).sequence == keys("b2 a1 c1 c2 b3 a2 a3 c3 b4")


def test_an_unknown_arrangement_is_refused():
    with pytest.raises(ValueError, match="newest"):
        arrange(EXAMPLE, "newest", [])
