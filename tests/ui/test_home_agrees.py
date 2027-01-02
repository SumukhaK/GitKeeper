"""Home's headline, the mark beside it and its cards are about the same pull request."""

import pytest
from test_home_viewmodel import headline_home, next_task, record
from test_qml_accessibility import find_control, load_main_window

from gitkeeper.relay import live_steps
from gitkeeper.relay.state import Phase
from gitkeeper.ui.i18n import LANGUAGES

READY, BLOCKED, FIX = Phase.ready_to_merge, Phase.blocked, Phase.changes_requested
STOPPED = "Stopped. Nothing is running."


@pytest.fixture(autouse=True)
def nothing_runs():
    yield
    live_steps.end("reviewer")
    live_steps.end("builder")


def building():
    """A Home whose build has started and has no model yet, as during a first clone."""
    home = headline_home([record(604, BLOCKED)])
    home._next_task_value, home._builder_state = next_task(591), "running"
    return home


@pytest.mark.parametrize(
    ("active", "on", "headline", "mood"),
    [
        ([record(610, READY), record(604, BLOCKED)], True, "#610 is ready to merge", "ready"),
        ([record(610, READY), record(604, BLOCKED)], False, "#610 is ready to merge", "ready"),
        ([record(604, BLOCKED), record(610)], True, "#604 is blocked", "problem"),
        ([record(604, Phase.ci_pending)], True, "CI on #604", "waiting"),
        ([record(604, FIX)], False, "#604 waits for a fix", "none"),
    ],
)
def test_the_mark_shows_the_state_that_the_headline_names(active, on, headline, mood):
    home = headline_home(active, autopilot_on=on)
    assert home.headline.endswith(headline)
    assert home.headlineMood == mood


def test_the_mark_turns_while_a_build_has_no_model_yet():
    home = building()
    home.tick()
    assert (home.headline, home.headlineMood) == ("Working · building #591", "working")


@pytest.mark.parametrize(
    ("state", "mood"),
    [("authenticating", "waiting"), ("auth_needed", "problem"), ("error", "problem")],
)
def test_the_mark_of_a_home_that_cannot_work(state, mood):
    home = headline_home([record(604, READY)])
    home._state = state
    assert home.headlineMood == mood


def test_the_window_draws_the_mark_of_the_headline():
    _, engine, window, *_ = load_main_window()
    home = window._home_view_model
    home._builders_rows = [{"edge": "problem"}, {"edge": "problem"}]
    home._data = headline_home([record(604, READY)])._data
    home.changed.emit()
    mark = find_control(window, "homeStatusDot").parentItem()
    assert (mark.property("mood"), mark.property("tint").name()) == ("ready", "#2ed573")
    engine.deleteLater()


@pytest.mark.parametrize("phase", [BLOCKED, READY])
def test_the_headline_and_the_card_name_the_same_pull_request(phase):
    home = headline_home([record(604, phase), record(610, phase), record(607, phase)])
    row = home.reviewerRows[0]
    assert row["number"] == 610 and f"#{row['number']} " in home.headline


@pytest.mark.parametrize("focus", [None, ("repo", 604)])
def test_a_waiting_fix_is_the_one_that_comes_next(focus):
    home = headline_home([record(610, FIX), record(604, Phase.ci_failed)], autopilot_on=False)
    home._data = type(home._data)(**{**vars(home._data), "focus": focus})
    home.tick()
    assert home.headline == f"Autopilot off · {home.buildersRows[1]['headline'].split(' · ')[-1]}"


@pytest.mark.parametrize(
    ("phases", "text"),
    [
        ([BLOCKED] * 3, "3 blocked"),
        ([READY, BLOCKED, BLOCKED], "1 needs you, 2 blocked"),
        ([READY, READY, READY, BLOCKED], "3 needs you, 1 blocked"),
        ([BLOCKED, FIX, FIX], "1 blocked"),
    ],
)
def test_the_reviewer_header_counts_every_pull_request_that_waits_for_the_owner(phases, text):
    home = headline_home([record(600 + n, phase) for n, phase in enumerate(phases)])
    assert home.reviewerSummary == text


def test_stop_during_a_clone_says_so_until_the_build_has_ended():
    home, said = building(), []
    home.nothing_runs.connect(said.append)
    home.stop()
    assert home.headline == home.footer == "Stopping… ending the build of #591"
    assert (home.headlineMood, said) == ("working", [])

    home._apply_builder("stopped", "")
    assert (home.headline, said) == ("Autopilot off · #604 is blocked", [STOPPED])


@pytest.mark.parametrize(("kind", "phase"), [("fix", FIX), ("review", Phase.review_needed)])
def test_stop_before_the_model_starts_says_so_until_the_step_has_ended(kind, phase):
    home, said = headline_home([record(604, phase)]), []
    home.nothing_runs.connect(said.append)
    home.autopilotStatus(f"#604: {kind} in progress")
    home.stop()
    assert (home.headline, said) == (f"Stopping… ending the {kind} of #604", [])
    home.autopilotStatus("GitHub is unavailable.")  # Another loop's line.
    assert home.headline.startswith("Stopping…")

    home.autopilotStatus(f"#604: {kind} stopped")
    assert home.headline.startswith("Autopilot off") and said == [STOPPED]


def test_start_while_a_step_still_ends_forgets_the_stop():
    home = headline_home([record(604, FIX)])
    home.autopilotStatus("#604: fix in progress")
    home.stop()
    home.resume()
    assert "Stopping" not in home.headline


def test_stopping_speaks_every_language():
    home = building()
    home.stop()
    said = set()
    for code, _ in LANGUAGES:
        home._translator.set_language(code)
        said.add(home.headline)
    assert len(said) == len(LANGUAGES) and all("591" in text for text in said)
