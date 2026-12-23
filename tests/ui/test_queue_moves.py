"""Moving, arranging and undoing in the queue's view model."""

import pytest

from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState
from gitkeeper.relay.store import RelayStore
from tests.ui.test_queue_viewmodel import A, B, loaded, numbers, queue, saved  # noqa: F401

A1, B2, A3, B4 = f"{A}#1", f"{B}#2", f"{A}#3", f"{B}#4"


@pytest.mark.parametrize(
    "move, arguments, order, words",
    [
        ("moveUp", (A3,), [1, 3, 2, 4], "2 of 4"),
        ("moveDown", (A1,), [2, 1, 3, 4], "2 of 4"),
        ("moveTo", (B4, 1), [1, 4, 2, 3], "2 of 4"),
        ("moveToTop", (B4,), [4, 1, 2, 3], "1 of 4"),
        ("moveToBottom", (A1,), [2, 3, 4, 1], "4 of 4"),
    ],
)
def test_a_move_changes_the_order_says_so_and_is_saved(queue, move, arguments, order, words):  # noqa: F811
    model = loaded(queue)
    getattr(model, move)(*arguments)
    assert numbers(model) == order
    assert [number for _, number in saved(queue).sequence] == order
    repository, number = arguments[0].split("/")[1].split("#")
    assert model.announcement == f"Moved to {words}"
    assert model.lastMove == f"Moved {repository} #{number} to {words}"


def test_the_next_mark_follows_a_move_at_once(queue):  # noqa: F811
    model = loaded(queue)
    model.moveToTop(B4)
    assert [(row["number"], row["state"]) for row in model.rows][:2] == [(4, "next"), (1, "ready")]


@pytest.mark.parametrize("move, key", [("moveUp", A1), ("moveDown", B4)])
def test_a_move_past_the_end_changes_nothing(queue, move, key):  # noqa: F811
    model = loaded(queue)
    getattr(model, move)(key)
    assert (numbers(model), model.lastMove) == ([1, 2, 3, 4], "")


def test_by_repository_a_task_stays_in_its_group_and_groups_move(queue):  # noqa: F811
    model = loaded(queue)
    model.setMode(GROUPED)
    model.moveToTop(B4)
    assert numbers(model) == [1, 3, 4, 2]
    assert model.lastMove == "Moved beta #4 to 3 of 4"

    model.moveGroup(B, 0)
    assert numbers(model) == [4, 2, 1, 3]
    assert saved(queue).group_order == (B, A)
    assert (model.announcement, model.lastMove) == ("Moved to 1 of 2", "Moved beta to 1 of 2")


@pytest.mark.parametrize(
    "how, order",
    [
        ("oldest", [1, 2, 3, 4]),
        ("take_turns", [3, 4, 1, 2]),
        ("by_repository", [3, 1, 4, 2]),
        ("ready_first", [4, 3, 1, 2]),
    ],
)
def test_each_arrangement_is_saved_and_can_be_undone(queue, how, order):  # noqa: F811
    loaded(queue)
    with RelayStore(queue.path)._db as db:
        db.execute("UPDATE task_queue SET rank = 4 - number")  # 4, 3, 2, 1
    model = loaded(queue)
    model.arrange(how)
    assert (numbers(model), model.mode) == (order, MIXED)
    assert [number for _, number in saved(queue).sequence] == order
    assert model.lastMove == "Order changed"
    model.undo()
    assert numbers(model) == [4, 3, 2, 1]


def test_three_moves_and_three_undos_give_back_the_first_order(queue):  # noqa: F811
    model = loaded(queue)
    before = saved(queue)
    model.moveToTop(B4)
    model.moveDown(A1)
    model.arrange("by_repository")
    for _ in range(3):
        model.undo()
    assert numbers(model) == [1, 2, 3, 4]
    assert saved(queue) == before
    assert (model.announcement, model.lastMove) == ("Order restored", "")
    model.undo()
    assert numbers(model) == [1, 2, 3, 4]


def test_undo_goes_back_twenty_steps(queue):  # noqa: F811
    model = loaded(queue)
    for _ in range(11):
        model.moveToTop(B4)
        model.moveToBottom(B4)
    for _ in range(30):
        model.undo()
    assert numbers(model) == [1, 2, 3, 4]
    assert len(model._undo) == 0


def test_a_task_the_store_learned_meanwhile_is_not_lost_by_a_move(queue):  # noqa: F811
    model = loaded(queue)
    RelayStore(queue.path).update_queue(
        lambda state: QueueState((*state.sequence, (A, 9)), state.mode, state.group_order)
    )
    model.moveToTop(B4)
    assert [number for _, number in saved(queue).sequence] == [4, 1, 2, 3, 9]
