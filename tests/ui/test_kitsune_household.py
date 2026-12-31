"""One Kitsune for each active repository, at most three, each in a colour of her own."""

import sqlite3

import pytest
from PySide6.QtCore import QObject

from gitkeeper.ui.viewmodels.kitsune import Household
from tests.ui.test_home_viewmodel import FakeStore, make, record
from tests.ui.test_kitsune import show as show_fox  # noqa: F401
from tests.ui.test_kitsune_growth import live_steps, nothing_runs, work  # noqa: F401
from tests.ui.test_kitsune_layer import advance, show  # noqa: F401
from tests.ui.test_kitsune_magic import drawn

A, B, C, D = "me/a", "me/b", "me/c", "me/d"


def home_with(*queued, settings=None):
    store = FakeStore()
    store.queued = queued
    store.settings = settings or {}
    return store, make(store=store)


def shown(home):
    return [fox["repository"] for fox in home.property("kitsunes")]


def colours(home):
    return {fox["repository"]: fox["colour"] for fox in home.property("kitsunes")}


def works_in(home, repository):
    """A model works in the repository, and is done."""
    work("builder", repository)
    home.tick()
    live_steps.end("builder")
    home.tick()


def queue(store, home, *repositories):
    store.queued = repositories
    home.refreshStore()


@pytest.mark.parametrize("active", [(), (A,), (A, B), (A, B, C), (A, B, C, D)])
def test_every_active_repository_has_a_kitsune_and_three_is_the_most(active):
    _, home = home_with(*active)
    assert shown(home) == list(active[:3])


def test_she_comes_with_the_queue_a_model_or_a_pull_request_and_goes_without():
    store, home = home_with(A)
    work("reviewer", B)
    home.tick()
    assert shown(home) == [B, A]
    live_steps.end("reviewer")
    store.active = [record(628, repository=C)]
    home.refreshStore()
    assert sorted(shown(home)) == [A, C]
    store.active = []
    home.refreshStore()
    assert shown(home) == [A]


def test_the_last_one_stays_when_nothing_is_active():
    store, home = home_with(A, B)
    works_in(home, B)
    queue(store, home)
    assert shown(home) == [B]
    queue(store, home, A)
    assert shown(home) == [A]


def test_with_four_the_three_that_were_worked_on_last_are_there():
    _, home = home_with(A, B, C, D)
    for repository in (A, D, C):
        works_in(home, repository)
    assert shown(home) == [C, D, A]
    works_in(home, B)
    assert shown(home) == [B, C, D]


def test_a_repository_keeps_its_colour_when_it_comes_back_and_after_a_restart():
    store, home = home_with(A)
    queue(store, home, B, C)
    assert colours(home) == {B: 1, C: 2}
    _, home = home_with(C, D, A, settings=store.settings)
    assert colours(home) == {C: 2, D: 3, A: 0}


def test_the_seventh_repository_starts_the_colours_again():
    names = [f"me/{number}" for number in range(7)]
    store, home = home_with()
    given = {}
    for name in names:
        queue(store, home, name)
        given |= colours(home)
    assert [given[name] for name in names] == [0, 1, 2, 3, 4, 5, 0]


@pytest.mark.parametrize("saved", ["", "no json", "[]", '{"shown": 3}'])
def test_a_damaged_setting_starts_a_new_household(saved):
    assert Household.load(saved) == Household()


def test_a_store_that_could_not_be_read_at_the_start_keeps_its_household():
    store, home = home_with(A, B)
    queue(store, home)
    saved = dict(store.settings)
    store.load_queue = lambda: (_ for _ in ()).throw(sqlite3.OperationalError("locked"))
    home = make(store=store)
    works_in(home, C)
    assert store.settings == saved
    del store.load_queue
    queue(store, home, B)
    assert colours(home) == {B: 1}


FURS = ["#e8894a", "#a9b7c6", "#9db98a", "#d99a9e", "#d8b36a", "#b3a3d7"]


@pytest.mark.parametrize("pose", ["walk", "sit", "perch", "sleep"])
def test_every_colour_has_a_mark_of_its_own_in_every_pose(show_fox, pose):  # noqa: F811
    marks = set()
    for colour, fur in enumerate(FURS):
        _, root = show_fox(pose, colour=colour, tails=2, motionEnabled=False)
        assert root.property("fur").name() == fur
        marks.add(
            tuple(
                sorted(
                    part.objectName() for part in drawn(root, "kitsuneIdentity") if part.isVisible()
                )
            )
        )
    assert len(marks) == len(FURS)


def test_home_draws_the_working_repository_in_its_colour(show):  # noqa: F811
    _, layer = show(0.1)
    fox = layer.findChild(QObject, "homeKitsune")
    both = [{"repository": A, "colour": 4}, {"repository": B, "colour": 1}]
    layer.setProperty("kitsunes", both)
    layer.setProperty("repository", A)
    assert fox.property("colour") == 4
    layer.setProperty("repository", B)
    advance(layer, 600)
    assert fox.property("colour") == 4  # until the other one is there
    advance(layer, 1500)
    assert fox.property("colour") == 1
