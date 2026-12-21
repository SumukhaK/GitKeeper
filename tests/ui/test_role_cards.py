from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.role_cards import seal
from tests.ui.test_home_viewmodel import FakeStore, make, next_task

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
BACK_AT = datetime(2026, 12, 21, 22, 40).astimezone()
LADDERS = (("opencode-go/step-5",), ("opencode-go/hy4", "opencode-go/step-5"))
RESTING = {"opencode-go/hy4": BACK_AT + timedelta(minutes=15), "opencode-go/step-5": BACK_AT}
_FIELD_NAMES = (
    "state model modelNote seal repository number headline line timer edge primary secondary"
)
FIELDS = _FIELD_NAMES.split()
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

    def build(*, live=None, resting=None, next_task=None, failure=None, translator=None):
        registry.step = live
        home = make(
            store=FakeStore(resting=resting, failure=failure),
            utcnow=lambda: NOW,
            ladders=lambda: LADDERS,
            translator=translator,
        )
        home._next_task_value = next_task
        home.tick()
        return home

    return build


SETUP = {
    "stuck": {"live": STUCK},
    "building": {"live": replace(STEP)},
    "stopped": {"failure": FAILURE},
    "resting": {"resting": RESTING},
    "waiting": {"next_task": task(63, (61,))},
    "ready": {"next_task": task()},
    "empty": {},
}
EXPECTED = dict(
    row.split("|", 1)
    for row in """\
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
""".splitlines()
)


@pytest.mark.parametrize("state", SETUP)
def test_builder_card_state(card, state):
    result = card(**SETUP[state]).builderCard
    assert set(result) == set(FIELDS)
    assert isinstance(result["number"], int)
    assert "|".join(str(result[key]) for key in FIELDS) == EXPECTED[state]


@pytest.mark.parametrize("state", SETUP)
def test_every_card_with_a_repository_has_its_seal(card, state):
    result = card(**SETUP[state]).builderCard
    assert result["seal"] == (seal(result["repository"]) if result["repository"] else "")


@pytest.mark.parametrize(
    ("repository", "letters"),
    [("setu-desktop", "SD"), ("setu-mobile", "SM"), ("GitKeeper", "GK"), ("vca", "VC")],
)
def test_seal(repository, letters):
    assert seal(repository) == letters


def test_running_card_branches(card):
    live = replace(STEP, at=NOW - timedelta(minutes=2))
    assert card(live=live).builderCard["line"] == "Editing DevicesPage.tsx · 2 min ago"
    almost = replace(STEP, at=NOW - timedelta(minutes=4, seconds=59))
    assert card(live=almost).builderCard["state"] == "building"
    assert card(live=replace(STEP, at=NOW - timedelta(minutes=5))).builderCard["state"] == "stuck"
    took = replace(STEP, model="opencode-go/qwen3.7-plus", took_over_from="opencode-go/hy4")
    result = card(live=took).builderCard
    assert (result["model"], result["modelNote"]) == ("qwen3.7-plus", "took over from hy4")


def test_every_text_field_uses_the_current_language(card):
    german = Translator()
    german.set_language("de")
    ready = card(next_task=task(), translator=german).builderCard
    assert ready["headline"] == german.message(
        "builder.ready", {"n": 306, "title": "Connected desktops"}
    )
    assert ready["line"] == german.message("builder.readyLine", {"branch": task().branch})
    assert (ready["primary"], ready["secondary"]) == (
        german.text("nextTask.start"),
        german.text("reviews.action.workerPrompt"),
    )
    live = replace(STEP, at=NOW - timedelta(minutes=5), took_over_from="opencode-go/hy4")
    stuck = card(live=live, translator=german).builderCard
    assert stuck["line"] == german.message("builder.stuckLine", {"timeout": 30})
    assert stuck["modelNote"] == german.message("builder.tookOver", {"model": "hy4"})
    assert ready["headline"] != EXPECTED["ready"].split("|")[7]


@pytest.mark.parametrize(
    ("translate", "expected"),
    [(None, "Nothing to build"), (lambda key: f"[{key}]", "[builder.empty]")],
)
def test_translate_defaults_to_english_and_accepts_a_callback(translate, expected):
    assert make(translate=translate, utcnow=lambda: NOW).builderCard["headline"] == expected
    translator = Translator()
    translator.set_language("de")
    home = make(utcnow=lambda: NOW)
    home.translate = translator.text
    home.tick()
    assert home.builderCard["headline"] == translator.text("builder.empty")


def test_the_card_is_complete_before_the_first_tick(monkeypatch):
    monkeypatch.setattr(HomeViewModel, "tick", lambda self: None)
    card = make(utcnow=lambda: NOW).builderCard
    assert set(card) == set(FIELDS) and isinstance(card["number"], int)
    assert (card["state"], card["edge"]) == ("empty", "none")


def test_tick_reads_an_injected_snapshot_without_store_io(monkeypatch):
    store = FakeStore()
    home = make(store=store, utcnow=lambda: NOW)
    calls = []
    for name in ("resting_models", "usage_since", "focus_pr", "last_build_failure"):
        monkeypatch.setattr(store, name, lambda *a, _n=name: calls.append(_n))
    home._store_snapshot = SimpleNamespace(active=(), resting=RESTING, failure=FAILURE)
    monkeypatch.setattr(home, "_active", lambda: home._store_snapshot.active)
    home.tick()
    assert calls == []
    assert (home.builderCard["state"], home.builderCard["line"]) == (
        "stopped",
        "Every build model ran out of time",
    )


@pytest.mark.parametrize(
    ("failure", "failing", "call", "line"),
    [
        (None, True, ("setu-mobile", 306), "no branch"),
        (FAILURE, False, None, "Every build model ran out of time"),
        (FAILURE, False, ("setu-mobile", 999), "Every build model ran out of time"),
    ],
)
def test_stopped_card_survives_failures_restarts_and_rejected_starts(failure, failing, call, line):
    def broken(task, progress):
        raise ValueError("no branch")

    home = make(
        store=FakeStore(failure=failure),
        utcnow=lambda: NOW,
        ladders=lambda: LADDERS,
        start_builder=broken if failing else (lambda t, p: "opened"),
        builder_async=False,
    )
    home._next_task_value = task()
    if call:
        home.startBuilder(*call)
    home.tick()
    assert (home.builderCard["state"], home.builderCard["line"]) == ("stopped", line)
