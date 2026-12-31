"""How many tails Kitsune has, and whose Kitsune Home shows."""

from contextlib import closing

import pytest
from PySide6.QtCore import QObject, QRectF
from PySide6.QtWidgets import QApplication

from gitkeeper.relay import live_steps
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.viewmodels.kitsune import tails_for
from tests.ui.test_home_viewmodel import FakeStore, make
from tests.ui.test_kitsune import show as show_fox  # noqa: F401
from tests.ui.test_kitsune_layer import (  # noqa: F401
    advance,
    assert_kitsune_is_clear,
    set_owner,
    show,
)
from tests.ui.test_kitsune_magic import drawn, fan, merge, shows
from tests.ui.test_qml_accessibility import find_control, load_main_window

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


def grown(layer, repository=None, **tails):
    """Tell her what every repository has, and where the work is."""
    if tails:
        layer.setProperty("repositoryTails", tails)
    if repository:
        layer.setProperty("repository", repository)
    QApplication.processEvents()


@pytest.fixture
def layer(show):  # noqa: F811
    view, layer = show(0.1)
    layer.view = view
    grown(layer, "a", a=5, b=1)
    assert layer.property("tails") == 5
    return layer


@pytest.mark.parametrize("pose", ["walk", "run", "trot", "jump", "crouch", "sit", "perch", "sleep"])
@pytest.mark.parametrize("tails", [1, 2, 5, 9])
def test_every_pose_keeps_all_her_tails_at_full_size_in_her_space(show_fox, pose, tails):  # noqa: F811
    _, root = show_fox(pose, tails=tails, motionEnabled=False)
    more = [tail for tail in drawn(root, "kitsuneMoreTail") if tail.isVisible()]
    assert len(more) == tails - 1  # the pose draws the first one itself
    left = 0 if pose in ("perch", "sleep") else -37
    for tail in more:
        parts = drawn(tail, "kitsuneTail")
        assert len(parts) == 6 and all(part.property("scale") == 1 for part in parts)
        tip = parts[-1].mapRectToItem(root, QRectF(-16, -4, 17, 8))
        assert QRectF(left - 3, -3, 173, 94).contains(tip), tip
    assert len({round(tail.property("rotation"), 1) for tail in more}) == tails - 1
    mark = [part for part in drawn(root, "kitsuneMark") if part.isVisible()]
    assert len(mark) == (tails == 9)


@pytest.mark.parametrize(
    ("before", "length", "sparks"), [(1, 3200, 3), (4, 3200, 3), (8, 6000, 12)]
)
def test_a_new_tail_gets_one_moment_of_its_own(show, before, length, sparks):  # noqa: F811
    view, layer = show(0.1)
    grown(layer, "a", a=before)
    assert shows(layer, 3000) == (0, 0)
    grown(layer, a=before + 1)
    advance(layer, 1100)
    assert layer.property("activity") == "celebrate"
    tails = fan(layer.findChild(QObject, "homeKitsune"))
    assert len(tails) == before + 1
    folded = [tail for tail in tails if round(tail.property("rotation")) == 4]
    assert folded == tails[-1:]  # the old ones are open, the new one is still to come
    advance(layer, length // 2)
    assert tails[-1].property("rotation") > 60
    assert len(drawn(layer.findChild(QObject, "kitsuneMagic"), "kitsuneSpark")) == sparks
    assert_kitsune_is_clear(view, layer)
    assert shows(layer, 20000)[1] <= length // 2
    assert layer.property("tails") == before + 1


def test_a_merge_that_grows_a_tail_gives_both_shows(layer):
    grown(layer, a=6)
    merge(layer)
    assert shows(layer, 20000)[1] == pytest.approx(3200 + 8000, abs=400)


@pytest.mark.parametrize("why", ["hidden", "motion"])
def test_a_tail_earned_unseen_is_simply_there(layer, why):
    window = layer.view.window()
    window.hide() if why == "hidden" else layer.setProperty("motionEnabled", False)
    grown(layer, a=6)
    assert layer.property("tails") == 6
    window.show()
    layer.setProperty("motionEnabled", True)
    assert shows(layer, 8000)[1] == 0


def test_the_owner_comes_before_a_new_tail(layer):
    set_owner(layer, True)
    grown(layer, a=6)
    assert shows(layer, 8000)[1] == 0
    set_owner(layer, False)
    assert shows(layer, 8000)[1] == pytest.approx(3200, abs=100)


def presence(layer):
    return layer.property("opacity")


def test_a_queue_that_alternates_gives_calm_changes_and_no_show(layer):
    for repository, before, after in (("b", 5, 1), ("a", 1, 5), ("b", 5, 1), ("a", 1, 5)):
        grown(layer, repository)
        faded = []
        for _ in range(60):
            advance(layer, 50)
            faded.append(presence(layer))
            assert layer.property("activity") != "celebrate"
            swapped = layer.property("shownRepository") == repository
            assert layer.property("tails") == (after if swapped else before)
            if len(faded) in (13, 17, 20):
                assert faded[-1] < 1
        assert faded.count(0) == 1 and faded[-20:] == [1] * 20


def test_she_goes_straight_to_the_newest_repository(layer):
    grown(layer, a=5, b=1, c=3)
    grown(layer, "b")
    advance(layer, 500)
    grown(layer, "c")
    advance(layer, 300)
    assert (layer.property("shownRepository"), layer.property("tails")) == ("c", 3)
    advance(layer, 200)
    seen = presence(layer)
    grown(layer, "a")
    assert presence(layer) == pytest.approx(seen, abs=0.01)
    advance(layer, 500)
    assert (layer.property("shownRepository"), layer.property("tails")) == ("a", 5)


def test_a_tail_earned_elsewhere_waits_until_she_shows_that_repository(layer):
    grown(layer, a=5, b=2)
    assert shows(layer, 5000)[1] == 0
    assert layer.property("tails") == 5
    grown(layer, "b")
    advance(layer, 1500)
    assert layer.property("tails") == 1
    assert shows(layer, 8000)[1] == pytest.approx(3200, abs=100)
    assert layer.property("tails") == 2


@pytest.mark.parametrize("when", ["before", "during"])
def test_without_motion_she_changes_at_once(layer, when):
    if when == "before":
        layer.setProperty("motionEnabled", False)
    grown(layer, "b")
    layer.setProperty("motionEnabled", False)
    assert (layer.property("tails"), presence(layer)) == (1, 1)


@pytest.mark.parametrize("size", [(900, 620), (1200, 760)])
def test_the_real_home_page_shows_the_work_of_its_repositories(size):
    store = FakeStore()
    store.steps = {A: 359, B: 0}
    store.settings["kitsune.repository"] = A
    application, engine, window, *_ = load_main_window(home_store=store)
    window.findChild(QObject, "foxPetButton").click()
    window.resize(*size)
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    application.processEvents()
    assert layer.property("tails") == 8
    store.steps[A] = 360
    window._home_view_model.refreshStore()
    seen = set()
    for _ in range(150):
        advance(layer, 200)
        seen.add(layer.property("activity"))
        if not layer.property("activity").startswith("climb"):  # a climb goes over the lines
            assert_kitsune_is_clear(window, layer)
    assert "celebrate" in seen and layer.property("tails") == 9
    work("builder", B)
    window._home_view_model.tick()
    advance(layer, 2500)
    assert layer.property("tails") == 1
    engine.deleteLater()
