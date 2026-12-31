"""One Kitsune for each active repository, at most three, each in a colour of her own."""

import sqlite3

import pytest
from PySide6.QtCore import QObject, QRectF
from PySide6.QtWidgets import QApplication

from gitkeeper.ui.viewmodels.kitsune import Household
from tests.ui.test_home_viewmodel import FakeStore, make, record
from tests.ui.test_kitsune import show as show_fox  # noqa: F401
from tests.ui.test_kitsune_growth import live_steps, nothing_runs, work  # noqa: F401
from tests.ui.test_kitsune_layer import advance, assert_kitsune_is_clear, show, show_bottom_row  # noqa: F401
from tests.ui.test_kitsune_magic import drawn
from tests.ui.test_qml_accessibility import find_control, load_main_window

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


def at_home(layer, *repositories):
    """The first one is where the work is; every repository keeps its colour."""
    colours = {A: 0, B: 1, C: 2, D: 3}
    foxes = [{"repository": name, "colour": colours[name]} for name in repositories]
    layer.setProperty("kitsunes", foxes)
    layer.setProperty("repository", repositories[0])
    QApplication.processEvents()


def visible(item, name):
    return [part for part in drawn(item, name) if part.isVisible() and part.opacity() > 0]


def asleep(view):
    foxes = visible(view.findChild(QObject, "kitsunePack"), "sleepingKitsune")
    return [fox for fox in foxes if fox.parentItem().opacity() > 0]


def puffs(view, layer, milliseconds):
    """How many puffs of smoke start, and what is seen of them, in this time."""
    pack, count, before = view.findChild(QObject, "kitsunePack"), 0, 0
    for _ in range(milliseconds // 50):
        advance(layer, 50)
        smoking = len(visible(pack, "kitsuneSmoke"))
        count += max(0, smoking - before)
        before = smoking
    assert before == 0
    return count


def assert_all_are_clear(view, layer):
    beds = [fox.mapRectToItem(layer, QRectF(0, 0, 96, 91)) for fox in asleep(view)]
    for index, bed in enumerate(beds):
        assert not any(bed.intersects(other) for other in beds[index + 1 :])
        for box in (layer.property("bodyBox"), layer.property("tailBox")):
            assert not bed.intersects(box), layer.property("activity")
        for text in view.findChildren(QObject):
            if hasattr(text, "isVisible") and text.isVisible() and text.property("text"):
                width = min(text.width(), text.property("contentWidth") or text.width())
                place = text.mapRectToItem(layer, QRectF(0, 0, width, text.height()))
                assert not bed.intersects(place), text.property("text")
    for fox in asleep(view):
        for name in ("kitsuneBlink", "kitsuneEarFlick"):
            assert fox.findChild(QObject, name).property("running") is False
        assert fox.property("animating") is False and fox.property("phase") == 0


@pytest.fixture
def pack(show):  # noqa: F811
    view, layer = show(0.1)
    at_home(layer, A)
    return view, layer


def test_one_puff_of_smoke_for_each_who_comes_or_goes(pack):
    view, layer = pack
    assert (len(asleep(view)), puffs(view, layer, 1500)) == (0, 0)
    for repositories, count in (((A, B), 1), ((A, B, C), 1), ((A, C), 1), ((A,), 1), ((A,), 0)):
        at_home(layer, *repositories)
        assert puffs(view, layer, 12000) == count  # she waits while the one who is up runs there
        assert len(asleep(view)) == len(repositories) - 1
        assert_all_are_clear(view, layer)
    at_home(layer, B)  # she goes, and the other one comes in her place
    assert puffs(view, layer, 2500) == 2
    assert layer.property("colour") == 1


def test_a_queue_that_alternates_changes_the_watch_without_smoke(pack):
    view, layer = pack
    at_home(layer, A, B)
    puffs(view, layer, 12000)
    for up, down, colour in ((B, A, 0), (A, B, 1), (B, A, 0), (A, B, 1)):
        bed = asleep(view)[0].parentItem().parentItem().x()
        at_home(layer, up, down)
        advance(layer, 350)
        assert asleep(view)[0].property("waking") == 1
        assert puffs(view, layer, 1500) == 0
        (fox,) = asleep(view)
        assert (fox.property("colour"), layer.property("colour")) == (colour, 1 - colour)
        assert (fox.property("waking"), layer.property("change")) == (0, -1)
        assert fox.parentItem().parentItem().x() == pytest.approx(bed)  # in her place
        assert_all_are_clear(view, layer)


@pytest.mark.parametrize("after", [200, 600, 1000, 1500])
def test_an_interrupted_change_ends_with_the_right_one_up(pack, after):
    view, layer = pack
    at_home(layer, A, B, C)
    puffs(view, layer, 12000)
    at_home(layer, B, A, C)
    advance(layer, after)
    at_home(layer, C, B, A)
    assert puffs(view, layer, 4000) == 0
    assert layer.property("colour") == 2
    assert sorted(fox.property("colour") for fox in asleep(view)) == [0, 1]
    assert all(fox.property("waking") == 0 for fox in asleep(view))


@pytest.mark.parametrize("why", ["hidden", "motion"])
def test_unseen_or_without_motion_they_change_places_at_once(pack, why):
    view, layer = pack
    at_home(layer, A, B)
    advance(layer, 200)  # in the middle of her smoke
    view.window().hide() if why == "hidden" else layer.setProperty("motionEnabled", False)
    for repositories in ((A, B, C), (C, A), (B,), (A, B)):
        at_home(layer, *repositories)
        sleeping = drawn(view.findChild(QObject, "kitsunePack"), "sleepingKitsune")
        assert len(sleeping) == len(repositories) - 1
        assert all(fox.parentItem().opacity() == 1 for fox in sleeping)
        assert not visible(view.findChild(QObject, "kitsunePack"), "kitsuneSmoke")
        assert layer.property("colour") == {A: 0, B: 1, C: 2}[repositories[0]]


def test_a_text_that_needs_the_place_sends_the_sleeping_ones_away_first(pack):
    view, layer = pack
    at_home(layer, A, B, C)
    puffs(view, layer, 12000)
    row = show_bottom_row(view, 0, 760)
    assert puffs(view, layer, 1500) == 0
    assert len(asleep(view)) == 0 and layer.findChild(QObject, "homeKitsune").isVisible()
    row.setProperty("visible", False)
    assert puffs(view, layer, 1500) == 0  # she was at home all the time
    assert len(asleep(view)) == 2


@pytest.mark.parametrize(("size", "most"), [((900, 620), 2), ((1200, 760), 2)])
def test_three_of_them_keep_clear_of_everything_on_the_real_home_page(size, most):
    store = FakeStore()
    store.queued = (A, B, C, D)
    store.steps = {A: 100, B: 360, C: 10}
    application, engine, window, *_ = load_main_window(home_store=store)
    window.findChild(QObject, "foxPetButton").click()
    window.resize(*size)
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    application.processEvents()
    for repository in (A, B, C, A):
        works_in(window._home_view_model, repository)
        for _ in range(20):
            advance(layer, 600)
            if not layer.property("activity").startswith("climb"):
                assert_kitsune_is_clear(window, layer)
                assert_all_are_clear(window, layer)
            assert len(asleep(window)) <= most
    assert len(asleep(window)) == most
    engine.deleteLater()
