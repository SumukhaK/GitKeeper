"""Start on a PC with Sarvam Code for the reviews, and nothing that can build (#1087)."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from gitkeeper.relay import engines, ladder, model_catalog
from gitkeeper.relay.builder import claim
from gitkeeper.relay.engine import EngineStatus
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.token import status_reader
from gitkeeper.ui.viewmodels.home import HomeViewModel
from tests.relay import test_autopilot, test_builder
from tests.ui.test_reviews_viewmodel import make as make_reviews

SARVAM, BUILDS = "sarvam-code:glm-5.3", "opencode-go/hy4"
NOW = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
MISSING = "OpenCode builds and fixes, and it isn't installed"
OFF = ("Builds are off", MISSING)


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """Sarvam Code is ready. The test says whether OpenCode is there, and what it answers."""
    pc = SimpleNamespace(opencode=False, catalog=model_catalog.Catalog(), review=(SARVAM,))
    monkeypatch.setattr("gitkeeper.relay.token.gh_account", lambda: "Octo-Dev")
    monkeypatch.setattr(
        engines.SarvamCodeEngine, "detect", lambda self: EngineStatus(True, "0.69.1", "")
    )
    monkeypatch.setattr(
        engines.OpenCodeEngine, "detect", lambda self: EngineStatus(pc.opencode, "", "")
    )

    def list_models():
        if not pc.opencode:
            raise FileNotFoundError(2, "The system cannot find the file specified")
        return pc.catalog

    monkeypatch.setattr(model_catalog, "list_models", list_models)
    pc.store = RelayStore(tmp_path / "relay.sqlite3")

    def home():
        lists = SimpleNamespace(review_models=pc.review, worker_models=(BUILDS,), enabled=False)
        read = status_reader(SimpleNamespace(autopilot=lists), tmp_path / "relay.sqlite3")
        return HomeViewModel(
            pc.store,
            auth_check=lambda: "",
            connection_check=read,
            ladders=lambda _store: (pc.review, (BUILDS,)),
            quota_async=False,
        )

    pc.home = home
    yield pc
    pc.store.close()


def started(pc):
    home = pc.home()
    home.start()
    return home


def said(home, *levels):
    return [line["message"] for line in home.activity if line["level"] in levels]


def builder(home):
    return home.builderCard["headline"], home.builderCard["line"]


def test_start_starts_and_the_builder_card_says_why_builds_are_off(pc):
    pc.store.record_event("o/setu", 51, "builder_failed", "GitKeeper closed during this build")
    home = started(pc)
    assert (home.state, home.authStatus) == ("working", "signed_in")
    assert said(home, "ERROR", "WARN") == []
    assert f"Builds are off · {MISSING}" in said(home, "INFO")
    assert builder(home) == OFF
    assert (home.builderCard["edge"], home.builderCard["primary"]) == ("none", "")
    assert (home.headline, home.headlineMood) == ("Idle · nothing to do", "none")
    home.checkAuth()
    assert said(home, "OK")[-1] == "GitHub and your engines are ready: Sarvam Code."


def test_reviews_run_and_a_fix_waits_for_a_build_model(pc):
    started(pc)
    review, fix = 1, 2
    test_autopilot.put(pc.store, review, Phase.review_needed)
    test_autopilot.put(pc.store, fix, Phase.changes_requested)
    autopilot, calls = test_autopilot.pilot(
        pc.store, test_autopilot.config(review_models=(SARVAM,))
    )
    assert (autopilot.step(NOW), calls) == ("#1: done", [("review", 1)])
    test_autopilot.put(pc.store, review, Phase.ready_to_merge)
    assert autopilot.step(NOW) == "#2 waits for a build model"
    assert calls == [("review", 1)]


def test_home_and_reviews_say_that_the_fix_waits(pc):
    test_autopilot.put(pc.store, 2, Phase.changes_requested)
    home = started(pc)
    line = "This waits for a build model. Set one up in Settings, or fix it by hand."
    assert home.headline == "Waiting · #2 waits for a fix"
    fix = home.buildersRows[1]
    assert (fix["headline"], fix["line"]) == (
        "#2 waits for a fix",
        line,
    )
    relay, reviews = make_reviews(Phase.changes_requested, autopilot=True, fix_models=(BUILDS,))
    relay.settings["engines_off"] = pc.store.get_setting("engines_off", "")
    reviews.refresh()
    assert reviews.items[0]["ownerLine"] == line


def test_nothing_is_built(pc):
    started(pc)
    runner = test_builder.FakeRunner()
    assert test_builder.run(pc.store, runner=runner) == "waiting: builds are off"
    assert (runner.calls, claim(pc.store, test_builder.REPO)) == ([], None)


def test_a_review_list_with_opencode_still_says_what_is_missing(pc):
    pc.review = (SARVAM, "opencode-go/step-5")
    home = started(pc)
    assert home.state == "auth_needed"
    assert said(home, "ERROR") == ["Auth failed: OpenCode: Not installed"]


def test_builds_are_off_while_opencode_is_signed_out_and_back_after_the_next_look(pc):
    pc.opencode = True
    home = started(pc)
    assert builder(home)[1] == "OpenCode builds and fixes, and it isn't signed in"
    pc.catalog = model_catalog.Catalog((BUILDS,))
    assert builder(started(pc))[0] != "Builds are off"
    pc.catalog = model_catalog.Catalog((), "timeout")  # says nothing about the sign-in
    assert builder(started(pc))[0] != "Builds are off"
    assert ladder.builds_off((BUILDS,), pc.store) is None
