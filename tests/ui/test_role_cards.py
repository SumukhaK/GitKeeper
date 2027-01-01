import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from gitkeeper.relay.autopilot import Autopilot
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.role_cards import seal, summary
from tests.ui.test_home_viewmodel import FakeStore, make, next_task, record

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
LINE = "Every build model ran out of time"


def task(number=306, blocked_by=()):
    return replace(
        next_task(number, "blocked" if blocked_by else "ready", blocked_by),
        repository="setu-mobile",
        title="Connected desktops",
        branch=f"feature/{number}-connected-desktops",
    )


@pytest.fixture
def card(monkeypatch):
    registry = SimpleNamespace(steps=())

    def current(role):
        runs = (step for step in registry.steps if step)
        return next((run for run in runs if (run.kind == "build") == (role == "builder")), None)

    monkeypatch.setattr(home_module.live_steps, "current", current)

    def build(
        *,
        live=None,
        build=None,
        asked_by="",
        next_task=None,
        translator=None,
        prompt="",
        stopped=False,
        ladders=LADDERS,
        **stored,
    ):
        registry.steps = (live, build)
        store = FakeStore(**stored)
        store.settings["prompt GitKeeper#606"] = prompt
        store.settings["asked by GitKeeper#606"] = asked_by
        home = make(
            store=store,
            utcnow=lambda: NOW,
            ladders=lambda _store: ladders,
            translator=translator,
            autopilot_on=not stopped,
        )
        home._apply_next_task(next_task, "")
        home.tick()
        return home

    return build


SETUP = {
    "stuck": {"live": STUCK},
    "building": {"live": STEP},
    "stopped": {"failure": FAILURE},
    "resting": {"resting": RESTING},
    "waiting": {"next_task": task(63, (61,))},
    "ready": {"next_task": task()},
    "empty": {},
}
ROWS = """\
stuck|stuck|hy4||SD|setu-desktop|58|#58 may be stuck|\
No sign of life for 5 min · stops at 30 min|11:02|problem|||Queue
building|building|hy4||SD|setu-desktop|58|Building #58 · Show a pairing QR code|\
Editing DevicesPage.tsx · 8 s ago|6:12|working|||Queue
stopped|stopped|||SD|setu-desktop|58|The build of #58 stopped|\
Every build model ran out of time||problem|||Queue
resting|resting|||||0|Models back at 22:40|Every build model is resting||none|||Queue
waiting|waiting|||SM|setu-mobile|63|Waiting on #61 · every task is blocked|\
Reorder or unblock a task in the queue||none|||Queue
ready|ready|hy4||SM|setu-mobile|306|Next up #306 · Connected desktops|\
On branch feature/306-connected-desktops||none|Start builder||Queue
empty|empty|hy4||||0|Nothing to build|Label an issue “task” and it joins the queue||none|||\
"""
EXPECTED = dict(row.split("|", 1) for row in ROWS.splitlines())


@pytest.mark.parametrize("state", SETUP)
def test_builder_card_state(card, state):
    result = card(**SETUP[state]).builderCard
    assert set(result) == {*FIELDS, "queue", "queueCount", "thenLine"} and isinstance(
        result["number"], int
    )
    assert "|".join(str(result[key]) for key in (*FIELDS, "queue")) == EXPECTED[state]
    assert result["seal"] == (seal(result["repository"]) if result["repository"] else "")


@pytest.mark.parametrize(
    ("following", "skipped", "line"),
    [
        (("o/gitkeeper", "o/setu-mobile"), (), "Then gitkeeper #1, setu-mobile #2"),
        (("o/gitkeeper",), (), "Then gitkeeper #1"),
        (("o/gitkeeper",), ("o/setu-desktop",), "Skipped 1 blocked task: setu-desktop #1"),
        ((), ("o/a", "o/b"), "Skipped 2 blocked tasks: a #1, b #2"),
    ],
)
def test_a_ready_card_says_what_follows_or_was_skipped(card, following, skipped, line):
    following, skipped = (
        tuple((name, number) for number, name in enumerate(names, 1))
        for names in (following, skipped)
    )
    ready = replace(task(), following=following, skipped_blocked=skipped, queue_count=7)
    result = card(next_task=ready).builderCard
    assert (result["line"], result["thenLine"], result["queueCount"]) == (line, line, 7)

    off = card(next_task=ready, stopped=True).builderCard
    assert (off["line"], off["thenLine"]) == ("Autopilot is off. Turn it on to build.", "")
    building = card(next_task=ready, live=STEP).builderCard
    assert (building["state"], building["queueCount"]) == ("building", 6)
    assert (building["queue"], result["queue"]) == ("Queue · 6", "Queue · 7")


@pytest.mark.parametrize(
    ("state", "builder", "prompt", "reason"),
    [
        ("paused", "idle", True, "Autopilot is off. Turn it on to build."),
        ("idle", "idle", True, "Autopilot is off. Turn it on to build."),
        ("authenticating", "idle", True, "Waiting for sign-in"),
        ("auth_needed", "idle", True, "Sign in to build"),
        ("working", "starting", True, "Builder is running."),
        ("working", "running", True, "Builder is running."),
        ("working", "failed", False, "No worker prompt available."),
    ],
)
@pytest.mark.parametrize("failure", [None, FAILURE])
def test_the_builder_card_says_why_no_build_can_start(
    card, state, builder, prompt, reason, failure
):
    home = card(next_task=replace(task(), prompt_available=prompt), failure=failure)
    home._state, home._builder_state = state, builder
    home.tick()
    result = home.builderCard
    assert (result["primary"], result["queue"]) == ("", "Queue")
    assert result["line"] == (LINE if failure else reason)


PICK = "No build model available. Pick one in Settings."


@pytest.fixture
def with_catalog(card, monkeypatch):
    """The card when this list of available models was saved."""

    def build(*available, **known):
        catalog = {"model_catalog": json.dumps(available)}
        monkeypatch.setattr(
            FakeStore, "get_setting", lambda _, key, default="": catalog.get(key, default)
        )
        return card(**known)

    return build


@pytest.mark.parametrize("known", [{}, {"failure": FAILURE}, {"resting": RESTING}])
@pytest.mark.parametrize("language", ["en", "es", "fr", "de", "zh"])
def test_without_a_build_model_the_card_asks_to_pick_one(with_catalog, known, language):
    translator = Translator()
    translator.set_language(language)
    home = with_catalog("ollama/qwen", next_task=task(), translator=translator, **known)
    result = home.builderCard
    said = translator.text("builder.pickModels")
    assert (result["state"], result["primary"]) == (
        "stopped" if "failure" in known else "ready",
        "",
    )
    assert (result["line"], said == PICK) == (said, language == "en")


def test_the_card_asks_for_a_model_before_autopilot_but_after_sign_in(with_catalog):
    home = with_catalog("ollama/qwen", next_task=task(), stopped=True)
    assert home.builderCard["line"] == PICK
    home._state = "auth_needed"
    home.tick()
    assert home.builderCard["line"] == "Sign in to build"


def test_missing_review_models_do_not_stop_builds(with_catalog):
    ladders = (("ollama/gone",), LADDERS[1])
    result = with_catalog("opencode-go/hy4", next_task=task(), ladders=ladders).builderCard
    assert result["primary"] == "Start builder"


def test_a_picked_model_brings_the_button_back(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        worker = ["ollama/gone"]
        home = make(
            store=store,
            utcnow=lambda: NOW,
            ladders=lambda _store: ((), tuple(worker)),
            autopilot_on=True,
        )
        home._next_task_value = task()
        home.refreshStore()
        assert home.builderCard["primary"] == "Start builder"  # No list was saved yet.

        store.set_setting("model_catalog", json.dumps(["ollama/qwen"]))
        home.refreshStore()
        assert (home.builderCard["primary"], home.builderCard["line"]) == ("", PICK)

        worker[:] = ["ollama/gone", "ollama/qwen"]
        home.refreshStore()
        assert home.builderCard["primary"] == "Start builder"
    finally:
        store.close()


def test_a_failed_build_can_be_followed_by_the_next_one(card):
    result = card(next_task=task(), failure=FAILURE).builderCard
    assert (result["state"], result["number"], result["line"]) == ("stopped", 58, LINE)
    assert (result["primary"], result["queue"]) == ("Start builder", "Queue")
    waiting = card(next_task=task(63, (61,)), failure=FAILURE).builderCard
    assert (waiting["primary"], waiting["queue"]) == ("", "Queue")


def test_a_failed_lookup_is_not_nothing_to_build(card):
    home = card()
    home._next_task_error = "GitHub is unavailable."
    home.tick()
    result = home.builderCard
    assert (result["state"], result["headline"]) == ("unknown", "GitHub is unavailable.")
    assert (result["line"], result["edge"], result["primary"]) == ("", "problem", "")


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
    assert ready["queue"] == german.text("queuePage.title")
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


@pytest.mark.parametrize("ending", ["builder_failed", "builder_no_commit"])
def test_a_real_store_records_and_clears_the_stopped_card(tmp_path, ending):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        store.record_event("setu-desktop", 58, ending, LINE, at=NOW)
        assert store.last_build_failure() == ("setu-desktop", 58, LINE)
        home = make(store=store, utcnow=lambda: NOW, ladders=lambda _store: LADDERS)
        assert (home.builderCard["state"], home.builderCard["line"]) == ("stopped", LINE)
        store.record_event("setu-desktop", 58, "builder_start", "feature/x", at=NOW)
        assert store.last_build_failure() is None
        home._apply_builder("opened https://github.com/x/pull/1", "")
        assert home.builderCard["state"] == "empty"
    finally:
        store.close()


def reviewer_step(kind, number=606, ago=6, model="opencode-go/hy4", text="Editing home.py"):
    title, start = "Clearer headline on Home", NOW - timedelta(minutes=3, seconds=10)
    at = NOW - timedelta(seconds=ago)
    return LiveStep(kind, model, "GitKeeper", number, title, text, start, at, "")


def pr(number=606, phase=Phase.review_needed, *counts, reason=None):
    made = record(number, phase, *counts, repository="GitKeeper")
    made.blocked_reason = reason
    return made


REVIEW = reviewer_step("review", ago=3, model="opencode-go/step-5", text="Reading the change")
ASKED = [pr(606, Phase.changes_requested, 1)]
TWO_POINTS = "Fix it.\n\nEarlier asks that are still open:\nAsk 1 (reviewed head abc):\nOld one"
BLOCKED = pr(309, Phase.blocked, 3, reason="review_rounds_exhausted")
REVIEWER_SETUP = {
    "fixingCi": dict(live=reviewer_step("fix_ci", 628), active=[pr(628, Phase.ci_failed, 1, 2)]),
    "fixing": dict(live=reviewer_step("fix"), active=ASKED, prompt=TWO_POINTS),
    "one point": dict(live=reviewer_step("fix"), active=ASKED, prompt="Fix it."),
    "after reset": dict(live=reviewer_step("fix"), active=[pr(606, Phase.changes_requested)]),
    "third fix": dict(live=reviewer_step("fix"), active=[pr(606, Phase.changes_requested, 3)]),
    "reviewing": dict(live=REVIEW, active=[pr()]),
    "third round": dict(live=REVIEW, active=[pr(606, Phase.awaiting_verdict, 2)]),
    "stale": dict(live=reviewer_step("fix", ago=300), active=ASKED),
    "idle": {},
    "ready": dict(active=[pr(606, Phase.ready_to_merge), pr(700), BLOCKED]),
    "out of rounds": dict(active=[BLOCKED, pr(700)]),
    "blocked": dict(active=[pr(309, Phase.blocked, reason="checks_missing: build, lint")]),
    "stopped": dict(active=[pr()], stopped=True, resting=RESTING),
    "stopped fix": dict(active=ASKED, stopped=True),
    "resting": dict(active=[pr()], resting=RESTING),
    "next review": dict(active=[pr(628, Phase.review_needed, 2), pr(700, Phase.ci_pending)]),
    "next verdict": dict(active=[pr(628, Phase.awaiting_verdict, 2)]),
    "next fix": dict(active=ASKED, prompt=TWO_POINTS),
    "next ci fix": dict(active=[pr(606, Phase.ci_failed, 0, 1)]),
    "newest": dict(active=[pr(628), pr()]),
    "focus": dict(active=[pr(628), pr()], focus=("GitKeeper", 606)),
    "waiting ci": dict(active=[pr(606, Phase.ci_pending)]),
}
REVIEWER_ROWS = """\
fixingCi|fixingCi|hy4|fixes with a build model|GK|GitKeeper|628|Fixing CI on #628|\
Editing home.py · 6 s ago · attempt 2 of 3|3:10|working||
fixing|fixing|hy4|fixes with a build model|GK|GitKeeper|606|Fixing #606 · 2 review points|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working||
one point|fixing|hy4|fixes with a build model|GK|GitKeeper|606|Fixing #606 · 1 review point|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working||
after reset|fixing|hy4|fixes with a build model|GK|GitKeeper|606|Fixing #606 · 1 review point|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working||
third fix|fixing|hy4|fixes with a build model|GK|GitKeeper|606|Fixing #606 · 1 review point|\
Editing home.py · 6 s ago · round 3 of 3|3:10|working||
reviewing|reviewing|step-5||GK|GitKeeper|606|Reviewing #606 · Clearer headline on Home|\
Reading the change · 3 s ago · round 1 of 3|3:10|working||
third round|reviewing|step-5||GK|GitKeeper|606|Reviewing #606 · Clearer headline on Home|\
Reading the change · 3 s ago · round 3 of 3|3:10|working||
stale|fixing|hy4|fixes with a build model|GK|GitKeeper|606|Fixing #606 · 1 review point|\
No sign of life for 5 min|3:10|problem||
idle|idle|step-5||||0|No open PRs|Reviews start when CI passes||none||
ready|ready|step-5||GK|GitKeeper|606|#606 is ready to merge|\
Clearer headline on Home · approved in round 1||ready|Review and merge|
out of rounds|blocked|step-5||GK|GitKeeper|309|#309 is blocked|\
Open point after 3 review rounds||problem||Why?
blocked|blocked|step-5||GK|GitKeeper|309|#309 is blocked|\
These required checks never ran: build, lint. Compare their names in Settings with the \
workflow on GitHub.||problem||Why?
stopped|stoppedByYou|||GK|GitKeeper|606|Stopped by you · #606 waits for review|\
Nothing runs until you start it||none|Start|
stopped fix|stoppedByYou|||GK|GitKeeper|606|Stopped by you · #606 waits for a fix|\
Nothing runs until you start it||none|Start|
resting|resting|||||0|Models back at 22:40|Every review model is resting||none||
next review|upNext|step-5||GK|GitKeeper|628|Up next · review #628|\
GitKeeper reviews this next · round 3 of 3||none||
next verdict|upNext|step-5||GK|GitKeeper|628|Up next · review #628|\
GitKeeper reviews this next · round 3 of 3||none||
next fix|upNext|hy4||GK|GitKeeper|606|Up next · fix #606|\
GitKeeper fixes this next · 2 review points||none||
next ci fix|upNext|hy4||GK|GitKeeper|606|Up next · fix #606|\
GitKeeper fixes the failing checks next · attempt 1 of 3||none||
newest|upNext|step-5||GK|GitKeeper|606|Up next · review #606|\
GitKeeper reviews this next · round 1 of 3||none||
focus|upNext|step-5||GK|GitKeeper|606|Up next · review #606|\
GitKeeper reviews this next · round 1 of 3||none||
waiting ci|waitingCi|step-5||GK|GitKeeper|606|Waiting for CI on #606|\
Checks are still running||none||\
"""
REVIEWER_EXPECTED = dict(row.split("|", 1) for row in REVIEWER_ROWS.splitlines())


@pytest.mark.parametrize("state", REVIEWER_SETUP)
def test_reviewer_card_state(card, state):
    result = card(**REVIEWER_SETUP[state]).reviewerCard
    assert set(result) == set(FIELDS) and isinstance(result["number"], int)
    assert "|".join(str(result[key]) for key in FIELDS) == REVIEWER_EXPECTED[state]


def test_the_stopped_card_names_the_pr_gitkeeper_takes_next(card):
    result = card(active=[pr(628), pr()], stopped=True).reviewerCard
    assert (result["state"], result["number"], result["headline"]) == (
        "stoppedByYou",
        606,
        "Stopped by you · #606 waits for review",
    )


def test_home_and_autopilot_step_agree_on_the_next_pull_request(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        sha = "a" * 40
        for number in (628, 606):
            store.put(PrRecord("GitKeeper", number, sha, Phase.review_needed, 0, 0, None, None))
        home = make(
            store=store,
            utcnow=lambda: NOW,
            ladders=lambda _store: LADDERS,
            autopilot_on=True,
        )
        taken = []

        def review(*args, **kwargs):
            taken.append(args[3])
            return "done"

        autopilot = Autopilot(
            SimpleNamespace(),
            store,
            workspace=SimpleNamespace(pull_requests=lambda: []),
            github=SimpleNamespace(),
            config=Config(
                owner="SumukhaK",
                repositories=("GitKeeper",),
                required_checks={"GitKeeper": ("Android CI",)},
                autopilot=AutopilotConfig(enabled=True),
            ),
            review=review,
            fix=review,
        )
        card = home.reviewerCard
        assert autopilot.step(NOW) == "#606: done"
        assert (card["number"], card["headline"]) == (606, "Up next · review #606")
        assert taken == [606]
    finally:
        store.close()


def test_the_reviewer_card_speaks_the_chosen_language(card):
    german = Translator()
    german.set_language("de")
    result = card(**REVIEWER_SETUP["fixing"], translator=german).reviewerCard
    assert result["headline"] == "Behebt #606 · 2 Review-Punkte"
    assert result["line"] == "Editing home.py · vor 6 s · Runde 1 von 3"
    assert result["modelNote"] == "behebt mit einem Build-Modell"


def test_a_waiting_card_speaks_the_chosen_language(card):
    german = Translator()
    german.set_language("de")
    result = card(**REVIEWER_SETUP["next fix"], translator=german).reviewerCard
    assert result["headline"] == "Als Nächstes · Fix für #606"
    assert result["line"] == "GitKeeper behebt als Nächstes · 2 Review-Punkte"


def test_a_fix_says_when_its_models_return(card):
    ladders = (("opencode-go/step-5",), ("opencode-go/hy4",))
    resting = {"opencode-go/hy4": BACK_AT}
    result = card(active=ASKED, ladders=ladders, resting=resting).reviewerCard
    assert result["headline"] == "Up next · fix #606"
    assert result["line"].startswith("Every build model is resting until 22:40.")


@pytest.mark.parametrize("stopped", [True, False])
@pytest.mark.parametrize("resting", [{}, RESTING])
def test_a_pr_that_waits_for_review_is_never_idle(card, stopped, resting):
    assert card(active=[pr()], stopped=stopped, resting=resting).reviewerCard["state"] != "idle"


def test_a_tick_reads_nothing_from_the_store(card):
    home = card(active=[pr(606, Phase.ready_to_merge), pr(628)])
    home._store = None
    home.tick()
    assert home.reviewerCard["state"] == "ready"


def test_a_running_build_is_on_its_way(card):
    assert card(live=STEP).onItsWay == dict(
        seal="SD",
        repository="setu-desktop",
        number=58,
        title="Show a pairing QR code",
        timer="6:12",
        line="hy4 is building this one. Its PR appears here when it is done.",
        accessible="On its way, setu-desktop issue 58, Show a pairing QR code, "
        "building with hy4, 6 minutes",
    )
    minute = replace(STEP, started_at=NOW - timedelta(seconds=61))
    assert card(live=minute).onItsWay["accessible"].endswith("building with hy4, 1 minute")


def test_nothing_is_on_its_way_without_a_build(card):
    assert card().onItsWay == {}
    assert card(live=REVIEW).onItsWay == {}


def test_a_stopped_build_offers_the_details_of_its_problem(card):
    home = card(failure=FAILURE, next_task=task(), prompt="prompt")
    assert home.builderCard["secondary"] == ""

    home._store.open_problems = [SimpleNamespace(id=5, source="build", code="")]
    home.refreshStore()

    shown = home.builderCard
    assert (shown["state"], shown["secondary"], shown["problem"]) == ("stopped", "Details", 5)
    assert (shown["primary"], shown["queue"]) == ("Start builder", "Queue")
    assert shown["headline"] == "The build of #58 stopped"
    assert "\n" not in shown["line"]


SARVAM = "sarvam-code:glm-5.3"


def test_an_engine_without_steps_is_not_stuck_while_it_runs(card):
    quiet = replace(reviewer_step("review", ago=330, model=SARVAM, text="Starting"), running=True)
    result = card(live=quiet, active=[pr()]).reviewerCard
    line = "Working · Sarvam Code reports no steps · round 1 of 3"
    assert (result["line"], result["edge"], result["timer"]) == (line, "working", "3:10")
    gone = card(live=replace(quiet, running=False), active=[pr()]).reviewerCard
    assert (gone["line"], gone["edge"]) == ("No sign of life for 5 min", "problem")

    build = card(live=replace(STUCK, model=SARVAM, running=True)).builderCard
    assert (build["state"], build["line"]) == ("building", "Working · Sarvam Code reports no steps")


def test_a_long_tool_is_not_stuck(card):
    result = card(live=replace(STUCK, text="Running a tool", running=True)).builderCard
    assert (result["state"], result["edge"]) == ("building", "working")
    assert result["line"] == "Running a tool · 5 min ago"
    fix = replace(reviewer_step("fix", ago=360, text="Running a tool"), running=True)
    result = card(live=fix, active=ASKED).reviewerCard
    assert (result["edge"], result["line"]) == (
        "working",
        "Running a tool · 6 min ago · round 1 of 3",
    )


STEP_5 = "opencode-go/step-5"
TOOK_OVER = replace(reviewer_step("fix"), took_over_from="opencode-go/qwen3.7-plus")
FAILED_CI = [pr(606, Phase.ci_failed, 0, 2)]
ASKED_TWICE = dict(active=ASKED, prompt=TWO_POINTS, asked_by=STEP_5)
FIX_SETUP = {
    "stuck": dict(live=reviewer_step("fix", ago=300), **ASKED_TWICE),
    "fixing": dict(live=TOOK_OVER, **ASKED_TWICE),
    "one point": dict(live=reviewer_step("fix"), **ASKED_TWICE | dict(prompt="Fix it.")),
    "unknown model": dict(live=reviewer_step("fix"), active=ASKED, prompt=TWO_POINTS),
    "fixing ci": dict(live=reviewer_step("fix_ci"), active=FAILED_CI),
    "stopped": dict(stopped=True, **ASKED_TWICE),
    "resting": dict(resting=RESTING, **ASKED_TWICE),
    "review runs": dict(live=replace(REVIEW, number=607), active=[*ASKED, pr(607)]),
    "review first": dict(active=[*ASKED, pr(607)]),
    "reviews rest": dict(active=[*ASKED, pr(607)], resting={STEP_5: BACK_AT}),
    "fix in focus": dict(active=[*ASKED, pr(607)], focus=("GitKeeper", 606)),
    "its own review ends": dict(live=REVIEW, **ASKED_TWICE),
    "next": ASKED_TWICE,
    "next ci": dict(active=FAILED_CI),
    "none": dict(active=[pr(607)]),
}
FIX_ROWS = """\
stuck|stuck|hy4||GK|GitKeeper|606|#606 may be stuck|\
No sign of life for 5 min · stops at 30 min|3:10|problem|||False
fixing|fixing|hy4|took over from qwen3.7-plus|GK|GitKeeper|606|Fixing #606 · 2 points from step-5|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working|||False
one point|fixing|hy4||GK|GitKeeper|606|Fixing #606 · 1 point from step-5|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working|||False
unknown model|fixing|hy4||GK|GitKeeper|606|Fixing #606 · 2 review points|\
Editing home.py · 6 s ago · round 1 of 3|3:10|working|||False
fixing ci|fixingCi|hy4||GK|GitKeeper|606|Fixing CI on #606|\
Editing home.py · 6 s ago · attempt 2 of 3|3:10|working|||False
stopped|stoppedByYou|||GK|GitKeeper|606|Stopped by you · #606 waits for a fix|\
Nothing runs until you start it||none|Start||False
resting|waiting|||GK|GitKeeper|606|#606 waits for a fix|\
Every build model is resting until 22:40. Wait, or do this by hand.||none|||True
review runs|waiting|||GK|GitKeeper|606|#606 waits for a fix|\
Comes after the review of #607||none|||True
review first|waiting|||GK|GitKeeper|606|#606 waits for a fix|\
Comes after the review of #607||none|||True
reviews rest|upNext|hy4||GK|GitKeeper|606|Next fix · #606|\
GitKeeper starts it by itself · 1 review point||none|||True
fix in focus|upNext|hy4||GK|GitKeeper|606|Next fix · #606|\
GitKeeper starts it by itself · 1 review point||none|||True
its own review ends|upNext|hy4||GK|GitKeeper|606|Next fix · #606|\
GitKeeper starts it by itself · 2 points from step-5||none|||True
next|upNext|hy4||GK|GitKeeper|606|Next fix · #606|\
GitKeeper starts it by itself · 2 points from step-5||none|||True
next ci|upNext|hy4||GK|GitKeeper|606|Next fix · #606|\
GitKeeper starts it by itself · attempt 2 of 3||none|||True
none|idle|||||0|No fixes waiting|Review points and failed checks are fixed here||none|||True\
"""
FIX_EXPECTED = dict(row.split("|", 1) for row in FIX_ROWS.splitlines())


@pytest.mark.parametrize("state", FIX_SETUP)
def test_the_second_row_of_the_builders_card(card, state):
    home = card(**FIX_SETUP[state])
    first, second = home.buildersRows
    assert first == home.builderCard | dict(quiet=False)
    assert set(second) == set(first)
    assert "|".join(str(second[key]) for key in (*FIELDS, "quiet")) == FIX_EXPECTED[state]


@pytest.mark.parametrize("known", [dict(no_build_models=True), dict(builds_off=("X", "missing"))])
def test_a_fix_without_a_model_says_that_it_waits_for_one(card, known):
    home = card(**ASKED_TWICE)
    home._data = replace(home._data, **known)
    home.tick()
    row = home.buildersRows[1]
    assert row["headline"] == "#606 waits for a fix"
    assert row["line"].startswith("This waits for a build model.")


def test_a_build_and_a_fix_at_the_same_time_are_two_running_rows(card):
    home = card(live=reviewer_step("fix"), build=STEP, **ASKED_TWICE)
    headlines = [row["headline"] for row in home.buildersRows]
    assert headlines == [
        "Building #58 · Show a pairing QR code",
        "Fixing #606 · 2 points from step-5",
    ]
    assert [row["edge"] for row in home.buildersRows] == ["working", "working"]
    alone = card(build=STEP)
    assert home.builderCard == alone.builderCard  # The Queue page's "Now" row.
    assert alone.buildersRows[0] == home.buildersRows[0]
    assert alone.buildersRows[1]["headline"] == "No fixes waiting"


def test_the_fix_row_speaks_the_chosen_language(card):
    german = Translator()
    german.set_language("de")
    row = card(**ASKED_TWICE, translator=german).buildersRows[1]
    assert row["headline"] == "Nächster Fix · #606"
    assert row["line"] == "GitKeeper startet ihn von selbst · 2 Punkte von step-5"


BUILT = replace(task(58), repository="setu-desktop", queue_count=3)
THEN = replace(BUILT, following=(("SumukhaK/setu-mobile", 311), ("GitKeeper", 700)))
NO_FIX = ("No fixes waiting", "Review points and failed checks are fixed here")


def second_row(home):
    row = home.buildersRows[1]
    return row["headline"], row["line"]


def next_up(name):
    return f"Next in the queue · {name}", "Starts when you press Start builder"


@pytest.mark.parametrize("live", [STEP, STUCK])
def test_a_build_names_the_next_task_in_the_queue(card, live):
    home = card(live=live, next_task=THEN)
    assert second_row(home) == next_up("setu-mobile #311")
    row = home.buildersRows[1]
    assert (row["seal"], row["repository"]) == ("SM", "SumukhaK/setu-mobile")
    assert (row["number"], row["quiet"], row["primary"]) == (311, True, "")
    assert set(row) == set(home.buildersRows[0])


def test_after_a_stopped_build_the_row_names_what_start_builder_starts(card):
    assert second_row(card(failure=FAILURE, next_task=THEN)) == next_up("setu-desktop #58")
    assert second_row(card(failure=FAILURE, next_task=task())) == next_up("setu-mobile #306")


@pytest.mark.parametrize(
    "known",
    [
        dict(live=STEP),
        dict(live=STEP, next_task=BUILT),
        dict(live=STEP, next_task=task(63, (61,))),
        dict(failure=FAILURE, next_task=task(63, (61,))),
        dict(next_task=THEN),
        dict(resting=RESTING, next_task=THEN),
    ],
)
def test_without_a_build_or_a_ready_task_the_row_is_about_fixes(card, known):
    assert second_row(card(**known)) == NO_FIX


def test_a_fix_that_starts_to_wait_takes_the_row_from_the_queue(card):
    home = card(live=STEP, next_task=THEN)
    home._store.active = ASKED
    home.refreshStore()
    assert second_row(home)[0] == "Next fix · #606"


def test_a_new_order_during_a_build_changes_only_what_comes_next(card):
    home = card(live=STEP, next_task=THEN)
    home._builder_state = "running"
    lookups, orders = [], [replace(task(700), following=(("setu-desktop", 58),)), None]
    home._next_task, home._next_task_async = lambda: lookups.append(1) or orders.pop(0), False
    before = (home.buildersRows[0], home.headline, home.footer)

    for _ in range(3):
        home.refreshNextTask()  # the clock looks up nothing during a build
        home.tick()
    assert (len(lookups), second_row(home)) == (0, next_up("setu-mobile #311"))

    home.reloadNextTask()  # the Queue page closed
    home.tick()
    assert (len(lookups), second_row(home)) == (1, next_up("setu-mobile #700"))
    assert (home.buildersRows[0], home.headline, home.footer) == before

    home.reloadNextTask()
    home.tick()
    assert (len(lookups), second_row(home)) == (2, NO_FIX)


def test_a_failed_lookup_during_a_build_keeps_the_last_order(card):
    home = card(live=STEP, next_task=THEN)
    home._builder_state = "running"
    home._apply_next_task(None, "GitHub is unavailable.")
    home.tick()
    assert second_row(home) == next_up("setu-mobile #311")


@pytest.mark.parametrize("language", ["en", "es", "fr", "de", "zh"])
def test_the_queue_row_names_the_button_as_the_button_does(language):
    translator = Translator()
    translator.set_language(language)
    assert translator.text("nextTask.start") in translator.text("builders.queuedLine")


READY = pr(606, Phase.ready_to_merge)
CI = pr(610, Phase.ci_pending)
REVIEW_607 = replace(REVIEW, number=607)
LIVE_FIX = reviewer_step("fix")
NO_OTHER = "No other open PRs|Reviews start when CI passes"
IN_REVIEW = "Reviewing #607 · Clearer headline on Home|Reading the change · 3 s ago · round 1 of 3"
IS_READY = "#606 is ready to merge|Clearer headline on Home · approved in round 1"
IS_BLOCKED = "#309 is blocked|Open point after 3 review rounds"
FIX_606 = "Waiting for the fix to #606|Then CI and review round 2 of 3"
WAITS_CI = "Waiting for CI on #610|Checks are still running"
RESTS = "Models back at 22:40|Every review model is resting"
NEXT_607 = "Up next · review #607|GitKeeper reviews this next · round 1 of 3"
REVIEWER_ROW_SETUP = {
    "ready": (dict(active=[READY]), IS_READY, NO_OTHER),
    "blocked": (dict(active=[BLOCKED]), IS_BLOCKED, NO_OTHER),
    "ready while a review runs": (
        dict(live=REVIEW_607, active=[READY, pr(607), BLOCKED]),
        IS_READY,
        IN_REVIEW,
    ),
    "blocked while a review runs": (
        dict(live=REVIEW_607, active=[pr(607), BLOCKED]),
        IS_BLOCKED,
        IN_REVIEW,
    ),
    "ready and blocked": (dict(active=[BLOCKED, READY, pr(607)]), IS_READY, IS_BLOCKED),
    "stuck": (
        dict(live=replace(REVIEW_607, at=NOW - timedelta(minutes=5)), active=[pr(607)]),
        "#607 may be stuck|No sign of life for 5 min",
        NO_OTHER,
    ),
    "a review waits": (dict(active=[pr(607), CI]), NEXT_607, WAITS_CI),
    "stopped": (
        dict(active=[pr(607), *ASKED], stopped=True, resting=RESTING),
        "Stopped by you · #607 waits for review|Nothing runs until you start it",
        FIX_606,
    ),
    "a fix runs while a review waits": (
        dict(live=LIVE_FIX, active=[pr(607), *ASKED]),
        "#607 waits for review|Comes after the fix of #606",
        FIX_606,
    ),
    "models rest": (dict(active=[pr(607), CI], resting=RESTING), RESTS, WAITS_CI),
    "a fix waits": (dict(active=[CI, *ASKED]), FIX_606, WAITS_CI),
    "a CI fix runs": (
        dict(live=reviewer_step("fix_ci"), active=[pr(606, Phase.ci_failed, 0, 1)]),
        "Waiting for the fix to #606|Then CI and review round 1 of 3",
        NO_OTHER,
    ),
    "ci": (dict(active=[CI]), WAITS_CI, NO_OTHER),
    "one more": (
        dict(active=[pr(607), pr(608)]),
        NEXT_607,
        "1 more open PR|See them in Reviews",
    ),
    "two more": (
        dict(active=[pr(607), pr(608), pr(609)]),
        NEXT_607,
        "2 more open PRs|See them in Reviews",
    ),
    "no open PR": ({}, "No open PRs|Reviews start when CI passes", "|"),
}


@pytest.mark.parametrize("state", REVIEWER_ROW_SETUP)
def test_the_rows_of_the_reviewer_card(card, state):
    known, *expected = REVIEWER_ROW_SETUP[state]
    home = card(**known)
    rows = home.reviewerRows
    assert [f"{row['headline']}|{row['line']}" for row in rows] == expected
    for row in rows:
        assert set(home.buildersRows[0]) <= set(row)
        assert row["repository"] == ("GitKeeper" if row["number"] else "")


def test_each_reviewer_row_keeps_its_buttons_edge_and_model(card):
    def looks(**known):
        names = ("state", "model", "edge", "primary", "secondary", "timer", "quiet")
        return [[row[name] for name in names] for row in card(**known).reviewerRows]

    ready = ["ready", "step-5", "ready", "Review and merge", "", "", False]
    assert looks(live=REVIEW_607, active=[READY, pr(607)]) == [
        ready,
        ["reviewing", "step-5", "working", "", "", "3:10", False],
    ]
    blocked = ["blocked", "step-5", "problem", "", "Why?", "", False]
    assert looks(active=[READY, BLOCKED]) == [ready, blocked]
    assert looks(active=[*ASKED, CI]) == [
        ["waiting", "step-5", "none", "", "", "", True],
        ["waitingCi", "step-5", "none", "", "", "", True],
    ]
    stuck = replace(REVIEW_607, at=NOW - timedelta(minutes=5))
    assert looks(live=stuck)[0] == ["stuck", "step-5", "problem", "", "", "3:10", False]
    assert looks(active=[pr(607)], stopped=True)[0][3] == "Start"


@pytest.mark.parametrize(
    ("live", "phase", "first"),
    [
        # The verdict or the push is saved a moment before the run ends.
        (REVIEW, Phase.ready_to_merge, "Reviewing #606"),
        (REVIEW, Phase.changes_requested, "Reviewing #606"),
        (REVIEW, Phase.blocked, "Reviewing #606"),
        (LIVE_FIX, Phase.ci_pending, "Waiting for the fix to #606"),
        (LIVE_FIX, Phase.review_needed, "Waiting for the fix to #606"),
        (LIVE_FIX, None, "Waiting for the fix to #606"),
    ],
)
def test_the_live_pr_is_not_repeated(card, live, phase, first):
    rows = card(live=live, active=[pr(606, phase, 1)] if phase else []).reviewerRows
    assert rows[0]["headline"].startswith(first)
    assert rows[1]["headline"] == "No other open PRs"


@pytest.mark.parametrize("kind", ["fix", "fix_ci"])
def test_the_reviewer_rows_never_say_that_a_fix_runs(card, kind):
    rows = card(live=reviewer_step(kind), active=[*ASKED, pr(607), CI]).reviewerRows
    assert not any("Fixing" in row["headline"] or row["edge"] == "working" for row in rows)


def states(*rows):
    edges = dict(building="working", fixing="working", reviewing="working", ready="ready")
    return [dict(state=state, edge=edges.get(state, "none")) for state in rows]


@pytest.mark.parametrize(
    ("rows", "text"),
    [
        (("building", "upNext"), "1 working"),
        (("building", "fixing"), "2 working"),
        (("building", "stuck"), "1 working, 1 stuck"),
        (("stuck", "building"), "1 stuck, 1 working"),
        (("stopped", "fixing"), "1 stopped, 1 working"),
        (("ready", "stuck"), "1 needs you, 1 stuck"),
        (("ready", "blocked"), "1 needs you, 1 blocked"),
        (("stuck", "stuck"), "2 stuck"),
        (("waiting", "upNext"), ""),
        (("idle", "stoppedByYou"), ""),
    ],
)
def test_the_header_counts_the_rows_in_their_order(rows, text):
    assert summary(Translator().text, states(*rows)) == text


def test_a_task_that_can_start_is_no_job_that_needs_the_owner(card):
    home = card(next_task=task())
    assert (home.buildersRows[0]["state"], home.buildersSummary) == ("ready", "")


def test_both_cards_have_their_own_summary(card):
    home = card(live=reviewer_step("fix", ago=300), build=STEP, **ASKED_TWICE)
    assert (home.buildersSummary, home.reviewerSummary) == ("1 working, 1 stuck", "")
    live = replace(REVIEW, number=607)
    home = card(live=live, active=[pr(606, Phase.ready_to_merge), pr(607)])
    assert (home.buildersSummary, home.reviewerSummary) == ("", "1 needs you, 1 working")


@pytest.mark.parametrize("code", ["es", "fr", "de", "zh"])
def test_the_summary_speaks_every_language(code):
    translator = Translator()
    translator.set_language(code)
    for rows in (("building", "stuck"), ("stuck", "stuck"), ("stopped", "blocked")):
        text = summary(translator.text, states(*rows))
        assert text and text != summary(Translator().text, states(*rows))
