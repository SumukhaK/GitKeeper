import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.role_cards import seal
from tests.ui.test_home_viewmodel import FakeStore, make, next_task

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
BACK_AT = datetime(2026, 12, 21, 22, 40).astimezone()
LADDERS = (("opencode-go/step-5",), ("opencode-go/hy4", "opencode-go/step-5"))
RESTING = {"opencode-go/hy4": BACK_AT + timedelta(minutes=15), "opencode-go/step-5": BACK_AT}
_NAMES = "state model modelNote seal repository number headline line timer edge primary secondary"
FIELDS = _NAMES.split()
STEP = LiveStep(
    "build",
    "opencode-go/hy4",
    "setu-desktop",
    58,
    "Show a pairing QR code",
    "Editing DevicesPage.tsx",
    NOW - timedelta(minutes=6, seconds=12),
    NOW - timedelta(seconds=8),
    "",
)
STUCK = replace(
    STEP, at=NOW - timedelta(minutes=5), started_at=NOW - timedelta(minutes=11, seconds=2)
)
FAILURE = ("setu-desktop", 58, "Every build model ran out of time\nSecond line")
LINE, CALL, BAD = "Every build model ran out of time", ("setu-mobile", 306), ("setu-mobile", 999)
_METHODS = (
    "usage_since resting_models list_active last_build_failure focus_pr get_setting set_setting"
)
METHODS = _METHODS.split()
SNAPSHOT = dict(
    active=(),
    builds=(),
    resting=RESTING,
    failure=FAILURE,
    review_models=LADDERS[0],
    build_models=LADDERS[1],
    focus=None,
    no_models=False,
)


def task(number=306, blocked_by=()):
    return replace(
        next_task(number, "blocked" if blocked_by else "ready", blocked_by),
        repository="setu-mobile",
        title="Connected desktops",
        branch=f"feature/{number}-connected-desktops",
    )


@pytest.fixture
def card(monkeypatch):
    registry = SimpleNamespace(step=None)
    monkeypatch.setattr(home_module.live_steps, "current", lambda role: registry.step)

    def build(*, live=None, resting=None, next_task=None, failure=None, translator=None, builds=()):
        registry.step = live
        home = make(
            store=FakeStore(resting=resting, failure=failure),
            utcnow=lambda: NOW,
            ladders=lambda: LADDERS,
            translator=translator,
        )
        home._next_task_value = next_task
        home._store_snapshot.builds = builds
        home.tick()
        return home

    return build


SETUP = {
    "stuck": {"live": STUCK},
    "building": {"live": STEP},
    "snapshot": {"builds": (STEP,)},
    "snapshot-stuck": {"builds": (STUCK,)},
    "stopped": {"failure": FAILURE},
    "resting": {"resting": RESTING},
    "waiting": {"next_task": task(63, (61,))},
    "ready": {"next_task": task()},
    "empty": {},
}
ROWS = """\
stuck|stuck|hy4||SD|setu-desktop|58|#58 may be stuck|\
No sign of life for 5 min · stops at 30 min|11:02|problem||
building|building|hy4||SD|setu-desktop|58|Building #58 · Show a pairing QR code|\
Editing DevicesPage.tsx · 8 s ago|6:12|working||
stopped|stopped|||SD|setu-desktop|58|The build of #58 stopped|\
Every build model ran out of time||problem||
resting|resting|||||0|Models back at 22:40|Every build model reached its limit||none||
waiting|waiting|||SM|setu-mobile|63|Waiting on #61|setu-mobile #63 is blocked by #61||none||
ready|ready|hy4||SM|setu-mobile|306|Next up #306 · Connected desktops|\
On branch feature/306-connected-desktops||none|Start builder|Copy worker prompt
empty|empty|hy4||||0|Nothing to build|Label an issue “task” and it joins the queue||none||\
"""
EXPECTED = dict(row.split("|", 1) for row in ROWS.splitlines())
EXPECTED["snapshot"], EXPECTED["snapshot-stuck"] = EXPECTED["building"], EXPECTED["stuck"]


@pytest.mark.parametrize("state", SETUP)
def test_builder_card_state(card, state):
    result = card(**SETUP[state]).builderCard
    assert set(result) == set(FIELDS) and isinstance(result["number"], int)
    assert "|".join(str(result[key]) for key in FIELDS) == EXPECTED[state]
    assert result["seal"] == (seal(result["repository"]) if result["repository"] else "")


@pytest.mark.parametrize(
    ("repository", "letters"),
    [("setu-desktop", "SD"), ("setu-mobile", "SM"), ("GitKeeper", "GK"), ("vca", "VC")],
)
def test_seal(repository, letters):
    assert seal(repository) == letters


def test_running_card_branches_and_language(card):
    live = replace(STEP, at=NOW - timedelta(minutes=2))
    assert card(live=live).builderCard["line"] == "Editing DevicesPage.tsx · 2 min ago"
    almost = replace(STEP, at=NOW - timedelta(minutes=4, seconds=59))
    assert card(live=almost).builderCard["state"] == "building"
    assert card(live=replace(STEP, at=NOW - timedelta(minutes=5))).builderCard["state"] == "stuck"
    took = replace(STEP, model="opencode-go/qwen3.7-plus", took_over_from="opencode-go/hy4")
    result = card(live=took).builderCard
    assert (result["model"], result["modelNote"]) == ("qwen3.7-plus", "took over from hy4")
    german = Translator()
    german.set_language("de")
    ready = card(next_task=task(), translator=german).builderCard
    assert ready["headline"] == german.message("builder.ready", {"n": 306, "title": task().title})
    assert ready["line"] == german.message("builder.readyLine", {"branch": task().branch})
    assert ready["primary"] == german.text("nextTask.start")
    assert ready["secondary"] == german.text("reviews.action.workerPrompt")
    live = replace(STEP, at=NOW - timedelta(minutes=5), took_over_from="opencode-go/hy4")
    stuck = card(live=live, translator=german).builderCard
    assert stuck["line"] == german.message("builder.stuckLine", {"timeout": 30})
    assert stuck["modelNote"] == german.message("builder.tookOver", {"model": "hy4"})
    assert ready["headline"] != EXPECTED["ready"].split("|")[7]


@pytest.mark.parametrize(
    ("translate", "expected"),
    [(None, "Nothing to build"), (lambda key: f"[{key}]", "[builder.empty]")],
)
def test_translate_defaults_to_english_and_accepts_a_callback(translate, expected, monkeypatch):
    assert make(translate=translate, utcnow=lambda: NOW).builderCard["headline"] == expected
    translator = Translator()
    translator.set_language("de")
    home = make(utcnow=lambda: NOW)
    home.translate = translator.text
    home.tick()
    assert home.builderCard["headline"] == translator.text("builder.empty")
    monkeypatch.setattr(home_module.HomeViewModel, "tick", lambda self: None)
    card = make(utcnow=lambda: NOW).builderCard
    assert set(card) == set(FIELDS) and isinstance(card["number"], int)
    assert (card["state"], card["edge"]) == ("empty", "none")


def test_tick_reads_an_injected_snapshot_without_store_io(monkeypatch):
    store = FakeStore()
    home = make(store=store, utcnow=lambda: NOW)
    for name in METHODS:
        monkeypatch.setattr(store, name, lambda *a, _n=name: pytest.fail(f"store IO: {_n}"))
    home._store_snapshot = SimpleNamespace(**SNAPSHOT)
    home.tick()
    assert (home.builderCard["state"], home.builderCard["line"]) == ("stopped", LINE)


def test_tick_schedules_a_snapshot_refresh_off_the_ui_thread(monkeypatch):
    QCoreApplication.instance() or QCoreApplication([])
    times, calls = [NOW], []
    store = FakeStore()
    home = make(store=store, times=times, utcnow=lambda: NOW, ladders=lambda: LADDERS)
    data = dict(
        usage_since=[],
        resting_models=RESTING,
        list_active=[],
        last_build_failure=FAILURE,
        focus_pr=None,
        get_setting="",
    )

    def guard(name):
        def read(*args):
            calls.append((name, threading.current_thread() is threading.main_thread()))
            return data[name]

        return read

    for name in data:
        monkeypatch.setattr(store, name, guard(name))
    for failure, expected in ((FAILURE, "stopped"), (None, "resting")):
        data["last_build_failure"] = failure
        times[0] += home_module._USAGE_REFRESH
        home.tick()
        assert home._usage_loaded_at == times[0]
        thread = home._quota_thread
        assert thread is not None
        thread.join(2)
        QApplication.processEvents()
        assert home.builderCard["state"] == expected
    assert calls and all(not on_ui for _, on_ui in calls)


@pytest.mark.parametrize(
    ("call", "outcome", "expected"),
    [
        (CALL, "pending", ("stopped", LINE)),
        (BAD, None, ("stopped", LINE)),
        (CALL, "opened x", ("ready", "On branch feature/306-connected-desktops")),
        (CALL, "no branch", ("stopped", "no branch")),
    ],
)
def test_stopped_card_waits_for_a_confirmed_start(call, outcome, expected):
    release = threading.Event()

    def start(task, progress):
        if outcome == "pending":
            release.wait(2)
        if outcome == "no branch":
            raise ValueError(outcome)
        return outcome

    home = make(
        store=FakeStore(failure=FAILURE),
        utcnow=lambda: NOW,
        ladders=lambda: LADDERS,
        start_builder=start,
        builder_async=outcome == "pending",
    )
    home._next_task_value = task()
    home.tick()
    assert (home.builderCard["state"], home.builderCard["line"]) == ("stopped", LINE)
    home.startBuilder(*call)
    if outcome == "pending":
        assert home._builder_thread.ident is not None
        home.tick()
        assert (home.builderCard["state"], home.builderCard["line"]) == expected
        release.set()
        home._builder_thread.join(2)
        QApplication.processEvents()
    else:
        assert (home.builderCard["state"], home.builderCard["line"]) == expected


def test_a_real_store_records_and_clears_the_stopped_card(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        store.record_event("setu-desktop", 58, "builder_failed", LINE, at=NOW)
        assert store.last_build_failure() == ("setu-desktop", 58, LINE)
        home = make(store=store, utcnow=lambda: NOW, ladders=lambda: LADDERS)
        assert (home.builderCard["state"], home.builderCard["line"]) == ("stopped", LINE)
        store.record_event("setu-desktop", 58, "builder_start", "feature/x", at=NOW)
        assert store.last_build_failure() is None
        fresh = make(store=store, utcnow=lambda: NOW)
        assert fresh.builderCard["state"] != "stopped"
    finally:
        store.close()


def test_a_non_english_translator_is_installed_before_the_home_card_is_exposed(monkeypatch):
    translator = Translator()
    translator.set_language("es")
    home = make(utcnow=lambda: NOW)
    engine, seen = Mock(), []
    engine.rootObjects.return_value = [object()]
    engine.rootContext.return_value.setContextProperty.side_effect = lambda name, value: (
        seen.append((name, value, home.translate, home.builderCard["headline"]))
        if name == "appHomeViewModel"
        else None
    )
    running = Mock()
    running.exec.return_value = 0
    monkeypatch.setattr(ui_app, "QApplication", Mock(return_value=running))
    monkeypatch.setattr(ui_app, "QQmlApplicationEngine", Mock(return_value=engine))
    monkeypatch.setattr(ui_app, "window_icon", Mock())
    monkeypatch.setattr(ui_app.QQuickStyle, "setStyle", Mock())
    monkeypatch.setattr(ui_app, "TrayIcon", Mock())
    monkeypatch.setattr(ui_app, "taskbar", Mock())
    assert ui_app.main(argv=[], home_view_model=home, translator=translator) == 0
    assert seen == [("appHomeViewModel", home, translator.text, translator.text("builder.empty"))]
