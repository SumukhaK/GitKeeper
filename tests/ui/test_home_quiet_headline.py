"""Home's headline, mark, footer and Builder card while nothing runs tell one story."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject
from PySide6.QtTest import QTest

from gitkeeper.queue.errors import GitHubAuthorizationError, GitHubUnavailable
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import TasksUnavailable
from gitkeeper.ui.viewmodels.home_snapshot import read_snapshot
from tests.ui.test_home_viewmodel import RESTING, headline_home, next_task, record
from tests.ui.test_qml_accessibility import find_control, load_main_window

FAILED = "Stopped · the build of #58 failed"
OFFLINE = "Waiting · GitHub can't be reached"
PICK = "Your turn · pick models in Settings"
IDLE = "Idle · nothing to do"
AWAY = SimpleNamespace(code="github.unavailable", source="Watching GitHub")
ORANGE, RED, WAITING, GREY = "#e4633f", "#ec7b70", "#d2ae5b", "#6a665e"


def quiet_home(active=(), *, failed=False, offline=False, **kwargs):
    home = headline_home(active, **kwargs)
    home._store.failure = ("setu-desktop", 58, "Out of time") if failed else None
    home._store.open_problems = [AWAY] if offline else []
    home.refreshStore()
    return home


def looked_up(error):
    """Home after a look for the next task that ended in this error."""

    def load():
        raise error

    home = headline_home(next_task=load, next_task_async=False)
    home.reloadNextTask()
    home.tick()
    return home


@pytest.mark.parametrize(
    ("active", "known", "headline", "mood"),
    [
        ([], dict(failed=True), FAILED, "problem"),
        ([], dict(offline=True), OFFLINE, "waiting"),
        ([], dict(catalog=["opencode-go/other"]), PICK, "needsYou"),
        ([], {}, IDLE, "none"),
        ([], dict(failed=True, offline=True), FAILED, "problem"),
        ([record(604)], dict(failed=True, resting=RESTING), FAILED, "problem"),
        ([record(604)], dict(offline=True, resting=RESTING), OFFLINE, "waiting"),
        ([record(604, Phase.ci_pending)], dict(failed=True), "Waiting · CI on #604", "waiting"),
        ([record(604, Phase.ci_pending)], dict(offline=True), "Waiting · CI on #604", "waiting"),
        (
            [record(604, Phase.ready_to_merge)],
            dict(failed=True, offline=True),
            "Your turn · #604 is ready to merge",
            "none",
        ),
        ([], dict(failed=True, offline=True, autopilot_on=False), "Autopilot off", "none"),
    ],
)
def test_each_situation_has_its_place(active, known, headline, mood):
    home = quiet_home(active, **known)
    assert (home.headline, home.headlineMood, home.footer) == (headline, mood, headline)


def test_a_running_build_comes_before_the_failed_one():
    home = quiet_home(failed=True, offline=True)
    home._next_task_value = next_task(591)
    home._builder_line("#591: building with hy4")
    assert home.headline == "Working · building #591 with hy4 · 0:00"


def test_the_fox_sleeps_after_a_failed_build_and_while_waiting_for_github():
    assert quiet_home(failed=True).mascotPose == "sleep"
    assert quiet_home(offline=True).mascotPose == "sleep"


@pytest.mark.parametrize(
    "error", [GitHubUnavailable(), TasksUnavailable({"repo": GitHubUnavailable()})]
)
def test_a_lookup_that_cannot_reach_github_waits_like_the_headline(error):
    home = looked_up(error)
    card = home.builderCard
    assert (home.headline, home.headlineMood) == (OFFLINE, "waiting")
    assert (card["state"], card["edge"]) == ("waiting", "none")
    assert card["headline"] == "GitHub can't be reached"
    home._next_task = lambda: None
    home.reloadNextTask()
    home.tick()
    assert (home.headline, home.builderCard["headline"]) == (IDLE, "Nothing to build")


def test_another_failed_lookup_is_an_error_and_never_idle():
    home = looked_up(TasksUnavailable({"repo": GitHubAuthorizationError()}))
    assert home.headline == f"Error · {home.builderCard['headline']}"
    assert (home.headlineMood, home.builderCard["edge"]) == ("problem", "problem")


def test_the_builder_card_says_that_no_model_can_build():
    card = quiet_home(catalog=["opencode-go/other"]).builderCard
    assert (card["headline"], card["line"]) == ("No build model available", "Pick one in Settings")


def test_github_is_away_until_a_look_at_it_works_again(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    now = datetime.now(timezone.utc)
    recorder = ProblemRecorder(store)
    recorder.record(
        "autopilot", GitHubUnavailable(), repository="o/r", number=5, severity="stopped"
    )
    assert read_snapshot(store, None, now, now).offline is False
    recorder.record("Watching GitHub", GitHubUnavailable(), severity="warning")
    assert read_snapshot(store, None, now, now).offline is True
    recorder.resolve("github.unavailable")
    assert read_snapshot(store, None, now, now).offline is False
    store.close()


@pytest.mark.parametrize("code", ["es", "fr", "de", "zh"])
def test_the_new_lines_are_translated(code):
    for known in (dict(failed=True), dict(offline=True)):
        home = quiet_home(**known)
        english = home.headline
        home._translator.set_language(code)
        assert home.headline != english and home.headline == home.footer


@pytest.mark.parametrize(
    ("known", "color"),
    [
        (dict(failed=True), RED),
        (dict(offline=True), WAITING),
        (dict(catalog=["opencode-go/other"]), ORANGE),
        ({}, GREY),
    ],
)
def test_the_mark_beside_the_headline_has_its_colour(known, color):
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    home, quiet = window._home_view_model, quiet_home(**known)
    home._state, home._data = "working", quiet._data
    home._builder_card, home._reviewer_card = quiet.builderCard, quiet.reviewerCard
    home.changed.emit()
    mark = find_control(window, "homeStatusDot").parentItem()
    assert mark.property("tint").name() == color
    assert find_control(window, "homeStatus").property("text") == quiet.headline
    engine.deleteLater()


def test_the_french_headline_can_be_read_whole_in_the_smallest_window():
    waiting = headline_home([record(1071)], autopilot_on=False)
    application, engine, window, *_ = load_main_window(home_store=waiting._store)
    window.resize(720, 500)
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    home._state = waiting._state
    home._translator.set_language("fr")
    QTest.qWait(20)
    headline = find_control(window, "homeStatus")
    said = "Pilote automatique désactivé · #1071 attend une revue"
    assert headline.property("text") == said
    assert headline.property("truncated") is False
    assert headline.height() <= find_control(window, "homeStatusStage").height()
    engine.deleteLater()


def test_a_build_that_opened_its_pr_leaves_the_waiting_mark_yellow(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        store.put(
            PrRecord(
                repository="SumukhaK/GitKeeper",
                number=1071,
                head_sha="abc123",
                phase=Phase.ci_pending,
                review_rounds=0,
                ci_attempts=0,
                reviewed_sha=None,
                blocked_reason=None,
                title="Fix it",
            )
        )
        store.record_event("SumukhaK/GitKeeper", 1068, "builder_failed", "Out of time")
        store.record_event(
            "SumukhaK/GitKeeper", 1068, "builder_pr", "https://github.com/x/pull/1071"
        )
        application, engine, window, *_ = load_main_window(home_store=store)
        window.findChild(QObject, "foxPetButton").click()
        mark = find_control(window, "homeStatusDot").parentItem()
        assert find_control(window, "homeStatus").property("text") == "Waiting · CI on #1071"
        assert mark.property("mood") == "waiting"
        assert mark.property("tint").name() == WAITING
        assert mark.property("filled") is False
        engine.deleteLater()
    finally:
        store.close()
