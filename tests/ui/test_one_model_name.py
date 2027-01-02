"""Footer, headline, Reviews, notifications and Diagnostics name a model like the cards (#1029)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from gitkeeper.relay import live_steps
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.notifications import Notifier
from gitkeeper.ui.viewmodels.home_snapshot import read_snapshot
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel
from tests.ui.test_home_viewmodel import NOW, make
from tests.ui.test_review_facts import ASKED
from tests.ui.test_reviews_viewmodel import HEAD, REPO
from tests.ui.test_reviews_viewmodel import make as make_reviews
from tests.ui.test_role_cards import FakeStore

GO, ZEN, HY4 = "opencode-go/claude-haiku-5-5", "opencode/claude-haiku-5-5", "opencode-go/hy4"
PLAIN, NAMED = "claude-haiku-5-5", "claude-haiku-5-5 (opencode-go)"
# The list that the run takes its model from, and the name that it gets.
LISTS = pytest.mark.parametrize(("models", "name"), [((GO, HY4), PLAIN), ((GO, ZEN), NAMED)])
OTHER = (ZEN, HY4)  # The other list: what it holds does not count.
KINDS = pytest.mark.parametrize("kind", ["build", "fix", "review"])


def lists(kind, models):
    return (models, OTHER) if kind == "review" else (OTHER, models)


@pytest.fixture
def run():
    def start(kind):
        role = "builder" if kind == "build" else "reviewer"
        live_steps.begin_run(role, kind, GO, REPO, 56, "Add fox pet")

    yield start
    live_steps.end("builder")
    live_steps.end("reviewer")


@KINDS
@LISTS
def test_the_footer_and_the_stopping_headline(run, kind, models, name):
    home = make(store=FakeStore(), ladders=lambda _store: lists(kind, models))
    home.tick()
    run(kind)
    home._state = "running"
    assert home.footer.endswith(f"#56 with {name}")
    home._state = "paused"
    assert name in home.headline
    assert (NAMED in home.headline) == (name == NAMED)


@LISTS
def test_the_build_on_its_way(run, models, name):
    home = make(store=FakeStore(), ladders=lambda _store: (OTHER, models))
    home.tick()
    run("build")
    assert home.onItsWay["line"].startswith(f"{name} is building")


@pytest.mark.parametrize("kind", ["fix", "review"])
@LISTS
def test_a_running_row_in_reviews(run, kind, models, name):
    review, fix = lists(kind, models)
    _, reviews = make_reviews(review_models=review, fix_models=fix)
    run(kind)
    reviews.refresh()
    assert reviews.liveReviewer["model"] == name
    assert name in reviews.items[0]["statusLine"]


@LISTS
def test_who_approved_and_who_asked_in_reviews(models, name):
    relay, reviews = make_reviews(Phase.ready_to_merge, review_models=models, fix_models=OTHER)
    relay.last_model.return_value = GO
    reviews.refresh()
    assert f"approved by {name} in round" in reviews.items[0]["statusLine"]
    assert reviews.items[0]["merge"]["approvedBy"] == name

    relay, reviews = make_reviews(Phase.changes_requested, review_models=models, fix_models=OTHER)
    relay.get_pr_comments.return_value = (ASKED.format(by=f"autopilot review · {GO}"),)
    reviews.refresh()
    assert reviews.items[0]["asksHeading"] == f"Round 1 · {name} asked for"


@LISTS
def test_the_resting_models_in_reviews(models, name):
    until = NOW + timedelta(hours=1)
    _, reviews = make_reviews(autopilot=True, review_models=models, resting={GO: until})
    reviews.refresh()
    assert reviews.restingModels == f"{name} until {until.astimezone():%H:%M}"


@pytest.fixture
def store(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    yield store
    store.close()


@LISTS
def test_the_notification_of_an_approval(store, models, name):
    told = SimpleNamespace(texts=[])
    notifier = Notifier(Translator().text)
    notifier.wanted.connect(lambda text, *_: told.texts.append(text))

    def look():
        notifier.look(read_snapshot(store, lambda _: (models, OTHER), NOW, NOW))

    look()
    store.put(PrRecord(REPO, 56, HEAD, Phase.ready_to_merge, 0, 0, None, None, "Fox"))
    store.set_last_model(REPO, 56, GO)
    look()
    assert told.texts == [f"#56 is ready to merge\nCI passed and {name} approved it."]


@KINDS
@LISTS
def test_a_run_and_a_problem_in_diagnostics(store, kind, models, name):
    store.record_run_usage(NOW, REPO, 56, kind, GO, None, "other", "run-1")
    store.record_problem(
        kind, "stopped", "builder.failed", "", "x", repository=REPO, number=56, run_id="run-1",
        at=NOW,
    )  # fmt: skip
    problems = ProblemsViewModel(store, Translator(), ladders=lambda _: lists(kind, models))
    problems.listing = True
    problems.open(0)
    assert [row["model"] for row in problems.runs] == [name]
    assert problems.current["models"] == name


def test_two_runs_of_one_name_are_told_apart_in_diagnostics(store):
    for kind, model in (("build", ZEN), ("review", GO)):
        store.record_run_usage(NOW, REPO, 56, kind, model, None, "none", kind)
    problems = ProblemsViewModel(store, Translator(), ladders=lambda _: ((GO,), (ZEN,)))
    problems.listing = True
    assert {row["model"] for row in problems.runs} == {NAMED, "claude-haiku-5-5 (opencode)"}
