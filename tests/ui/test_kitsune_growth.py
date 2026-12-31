"""How many tails Kitsune has, and whose Kitsune Home shows."""

from contextlib import closing

import pytest

from gitkeeper.relay import live_steps
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.viewmodels.kitsune import tails_for
from tests.ui.test_home_viewmodel import FakeStore, make

A, B = "SumukhaK/GitKeeper", "SumukhaK/Setu-mobile"


@pytest.fixture(autouse=True)
def nothing_runs():
    yield
    live_steps.end("builder")
    live_steps.end("reviewer")


def work(role, repository):
    live_steps.begin_run(role, "build", "opencode-go/hy4", repository, 58, "Title")


@pytest.mark.parametrize(
    ("tails", "first"),
    [(2, 10), (3, 30), (4, 60), (5, 100), (6, 150), (7, 210), (8, 280), (9, 360)],
)
def test_each_new_tail_takes_more_steps_than_the_last(tails, first):
    assert (tails_for(first - 1), tails_for(first)) == (tails - 1, tails)


def test_she_starts_with_one_tail_and_never_has_ten():
    assert (tails_for(0), tails_for(5000)) == (1, 9)


def test_finished_steps_count_per_repository_and_survive_a_restart(tmp_path):
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        assert store.finished_steps() == {}
        for repository in (A, A, B):
            store.finish_step(repository)
        store.set_setting("titleBar", "forge")
        assert store.finished_steps() == {A: 2, B: 1}
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        store.finish_step(A)
        assert store.finished_steps() == {A: 3, B: 1}


def test_a_merge_is_one_finished_step_however_often_it_is_seen(tmp_path):
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        for number in (56, 56, 57):
            store.record_merge(A, number)
        assert store.finished_steps() == {A: 2}


def test_home_gives_every_repository_its_own_tails():
    store = FakeStore()
    store.steps = {A: 100, B: 9}
    home = make(store=store)
    assert home.property("kitsuneTails") == {A: 5, B: 1}
    store.steps[B] = 10
    home.refreshStore()
    assert home.property("kitsuneTails") == {A: 5, B: 2}


def test_she_stays_with_a_repository_until_no_model_works_there():
    home = make(store=FakeStore())
    assert home.property("kitsuneRepository") == ""
    shown = []
    for role, repository in (
        ("builder", A),
        ("reviewer", B),
        ("builder", None),
        ("builder", A),
        ("reviewer", None),
        ("builder", None),
    ):
        work(role, repository) if repository else live_steps.end(role)
        home.tick()
        shown.append(home.property("kitsuneRepository"))
    assert shown == [A, A, B, B, A, A]


def test_the_newest_run_decides_when_two_others_start():
    home = make(store=FakeStore())
    work("reviewer", A)
    work("builder", B)
    home.tick()
    assert home.property("kitsuneRepository") == B


def test_she_is_still_with_the_last_repository_after_a_restart(tmp_path):
    for repository in (A, None):
        with closing(RelayStore(tmp_path / "relay.db")) as store:
            home = make(store=store)
            if repository:
                work("builder", repository)
                home.tick()
                live_steps.end("builder")
                home.tick()
            assert home.property("kitsuneRepository") == A


def test_a_store_that_cannot_be_written_does_not_stop_home():
    store = FakeStore()
    home = make(store=store)
    store.fail = True
    work("builder", A)
    home.tick()
    assert home.property("kitsuneRepository") == A
