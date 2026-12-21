from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.role_cards import seal
from tests.ui.test_home_viewmodel import FakeStore, make, next_task

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
BACK_AT = datetime(2026, 12, 21, 22, 40).astimezone()
LADDERS = (("opencode-go/step-5",), ("opencode-go/hy4", "opencode-go/step-5"))
RESTING = {m: BACK_AT for m in LADDERS[1]}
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
            store=FakeStore(resting=resting),
            utcnow=lambda: NOW,
            ladders=lambda: LADDERS,
            translator=translator,
        )
        home._next_task_value = next_task
        if failure is not None:
            home._builder_task = (failure[0], failure[1])
            home._apply_builder("", failure[2])
        home.tick()
        return home

    return build


SETUP = {
    "stuck": lambda: {"live": STUCK},
    "building": lambda: {"live": replace(STEP)},
    "stopped": lambda: {"failure": FAILURE},
    "resting": lambda: {"resting": RESTING},
    "waiting": lambda: {"next_task": task(63, (61,))},
    "ready": lambda: {"next_task": task()},
    "empty": dict,
}
STATES = """\
stuck|#58 may be stuck|No sign of life for 5 min · stops at 30 min|11:02|problem
building|Building #58 · Show a pairing QR code|Editing DevicesPage.tsx · 8 s ago|6:12|working
stopped|The build of #58 stopped|Every build model ran out of time||problem
resting|Models back at 22:40|Every build model reached its limit||none
waiting|Waiting on #61|setu-mobile #63 is blocked by #61||none
ready|Next up #306 · Connected desktops|On branch feature/306-connected-desktops||none
empty|Nothing to build|Label an issue \u201ctask\u201d and it joins the queue||none\
""".splitlines()
EXTRAS = dict(
    row.split("|", 1)
    for row in """\
stuck|hy4||SD|setu-desktop|58||
building|hy4||SD|setu-desktop|58||
stopped|||SD|setu-desktop|58||
resting|||||0||
waiting||||setu-mobile|63||
ready|hy4||SM|setu-mobile|306|Start builder|Copy worker prompt
empty|hy4||||0||\
""".splitlines()
)


@pytest.mark.parametrize("expected", STATES, ids=[row.split("|")[0] for row in STATES])
def test_builder_card_state(card, expected):
    state, headline, line, timer, edge = expected.split("|")
    model, note, seal_text, repository, number, primary, secondary = EXTRAS[state].split("|")
    result = card(**SETUP[state]()).builderCard
    assert set(result) == set(FIELDS)
    assert "|".join(str(result[key]) for key in FIELDS) == "|".join(
        (
            state,
            model,
            note,
            seal_text,
            repository,
            number,
            headline,
            line,
            timer,
            edge,
            primary,
            secondary,
        )
    )


@pytest.mark.parametrize(
    ("repository", "letters"),
    [("setu-desktop", "SD"), ("setu-mobile", "SM"), ("GitKeeper", "GK"), ("vca", "VC")],
)
def test_seal(repository, letters):
    assert seal(repository) == letters


def test_the_five_minute_stale_switch(card):
    almost = replace(STEP, at=NOW - timedelta(minutes=4, seconds=59))
    assert card(live=almost).builderCard["state"] == "building"
    assert card(live=replace(STEP, at=NOW - timedelta(minutes=5))).builderCard["state"] == "stuck"


def test_took_over_from_shows_the_previous_model(card):
    live = replace(STEP, model="opencode-go/qwen3.7-plus", took_over_from="opencode-go/hy4")
    result = card(live=live).builderCard
    assert (result["state"], result["model"], result["modelNote"]) == (
        "building",
        "qwen3.7-plus",
        "took over from hy4",
    )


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
    assert ready["headline"] != STATES[5].split("|")[1]
