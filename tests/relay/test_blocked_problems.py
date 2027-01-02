"""Why a pull request is blocked is an open problem for as long as it is blocked."""

import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication

from gitkeeper.__main__ import _step_problem, compose
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.poller import PollResult
from gitkeeper.relay.state import Phase, PrRecord, owner_reset
from gitkeeper.relay.store import RelayStore
from tests.relay.test_composition import github_client

REPO = "o/r"
BLOCKS = {
    "review_rounds_exhausted": "review.rounds",
    "ci_attempts_exhausted": "ci.attempts",
    "ci_infrastructure": "ci.infra",
    "sha256_checkout": "ci.checkout",
    "checks_missing: build, lint": "ci.missing",
}


def blocked(reason, number=7):
    return PrRecord(REPO, number, "a" * 40, Phase.blocked, 3, 0, None, reason, "Title")


def open_problems(store):
    return [(p.number, p.code, p.count) for p in store.problems()]


@pytest.fixture
def store(tmp_path):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        yield store


@pytest.mark.parametrize(("reason", "code"), BLOCKS.items())
def test_a_block_is_one_open_problem_until_the_owner_resets(store, reason, code):
    recorder = ProblemRecorder(store)
    store.put(blocked(reason))
    recorder.sync_blocks()
    recorder.sync_blocks()
    assert open_problems(store) == [(7, code, 1)]
    [problem] = store.problems()
    assert (problem.source, problem.severity, problem.detail) == ("review", "stopped", reason)

    store.put(owner_reset(blocked(reason)))
    recorder.sync_blocks()
    assert open_problems(store) == []


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        *BLOCKS.items(),
        ("review_failing", "review.failing"),
        ("review_unreadable", "review.unreadable"),
        ("worker_no_progress", "worker.no_push"),
        ("size_cap: 520/400", "fix.size"),
    ],
)
def test_reset_closes_the_problem_of_the_block_at_once(store, reason, code):
    recorder, actions = ProblemRecorder(store), RelayActions(Mock(), store, {}, {})

    def block():
        store.put(blocked(reason))
        recorder.sync_blocks()
        if not any(problem.code == code for problem in store.problems(number=7)):
            recorder.record("fix", reason=reason, repository=REPO, number=7, severity="stopped")

    def open_codes():
        return {(problem.number, problem.code) for problem in store.problems()}

    # Another problem of this pull request, and the same block on another one.
    store.put(blocked(reason, 8))
    for number, other in ((7, "model.limit"), (8, code)):
        recorder.record(
            "review", code=other, repository=REPO, number=number, severity="warning", reason="x"
        )
    block()
    assert open_codes() == {(7, "model.limit"), (7, code), (8, code)}

    actions.reset(REPO, 7)
    assert open_codes() == {(7, "model.limit"), (8, code)}

    block()
    assert open_codes() == {(7, "model.limit"), (7, code), (8, code)}


def test_another_reason_replaces_the_problem_and_other_problems_stay(store):
    recorder = ProblemRecorder(store)
    recorder.record("review", reason="x", code="model.limit", number=7, severity="warning")
    store.put(blocked("ci_infrastructure"))
    recorder.sync_blocks()
    store.put(blocked("ci_attempts_exhausted"))
    recorder.sync_blocks()
    assert sorted(open_problems(store)) == [(7, "ci.attempts", 1), (7, "model.limit", 1)]


def test_other_missing_checks_update_the_open_problem(store):
    recorder = ProblemRecorder(store)
    details = []
    for reason in ("checks_missing: build, lint", "checks_missing: lint", "checks_missing: lint"):
        store.put(blocked(reason))
        recorder.sync_blocks()
        details.append([(p.id, p.detail, p.count) for p in store.problems()])
    first = details[0][0][0]
    assert details == [
        [(first, "checks_missing: build, lint", 1)],
        [(first, "checks_missing: lint", 2)],
        [(first, "checks_missing: lint", 2)],
    ]


def test_a_block_that_a_failed_run_reports_is_not_saved_twice(store):
    store.put(blocked("review_failing"))
    ProblemRecorder(store).sync_blocks()
    assert open_problems(store) == []


def test_the_autopilots_line_never_links_to_a_block_of_another_pull_request(store):
    started = datetime.now(timezone.utc)
    store.put(blocked("ci_attempts_exhausted"))
    ProblemRecorder(store).sync_blocks()
    assert _step_problem(store, started) == 0


def test_the_running_app_explains_a_pull_request_that_is_blocked(store, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        "gitkeeper.__main__.RelayPoller.poll_once", lambda self: PollResult((), False, 60)
    )
    store.put(blocked("review_rounds_exhausted"))
    config = Config("o", (REPO,), {REPO: ("build",)}, AutopilotConfig())
    with closing(
        compose(
            config, github=github_client(), store=store, database=store.path, reviews_async=False
        )
    ) as app:
        app.start()
        deadline = time.monotonic() + 5
        while not (app.reviews.items and app.reviews.items[0]["problem"]):
            assert time.monotonic() < deadline
            QApplication.processEvents()
        app.problems.open(app.reviews.items[0]["problem"])
        assert app.problems.current["title"] == "Reviews still ask for changes after 3 rounds"
        assert app.problems.current["action"] == "reset"


def test_a_block_by_the_autopilots_step_is_saved_without_the_next_poll(store):
    """Only the step loop runs, so no look at GitHub can save the problem."""

    class Blocking:
        def __init__(self, worker_store):
            self.store = worker_store

        def step(self, now):
            self.store.put(blocked("review_rounds_exhausted"))
            return "PR #7: changes requested"

    config = Config("o", (REPO,), {REPO: ("build",)}, AutopilotConfig(enabled=True))
    with closing(
        compose(
            config,
            github=github_client(),
            store=store,
            database=store.path,
            reviews_async=False,
            autopilot_factory=Blocking,
        )
    ) as app:
        app.runtime.set()
        app._stepper = threading.Thread(target=app._step_loop, daemon=True)
        app._stepper.start()
        app._step_wanted.set()
        deadline = time.monotonic() + 5
        while not open_problems(store):
            assert time.monotonic() < deadline
            QApplication.processEvents()


@pytest.mark.parametrize("own_thread", [False, True])
def test_a_verdict_by_hand_that_blocks_is_explained_with_autopilot_off(store, own_thread):
    QApplication.instance() or QApplication([])
    waiting = PrRecord(REPO, 7, "a" * 40, Phase.awaiting_verdict, 2, 0, None, None, "Title")
    client = github_client()
    client.list_open_pull_requests.return_value = []
    client.get_pr_details.return_value = Mock(
        number=7, title="Title", is_open=True, is_merged=False, head_sha="a" * 40, head_ref="fix"
    )
    client.post_pr_comment.return_value = "https://github.com/o/r/pull/7#issuecomment-1"
    config = Config("o", (REPO,), {REPO: ("build",)}, AutopilotConfig(enabled=False))
    with closing(
        compose(config, github=client, store=store, database=store.path, reviews_async=own_thread)
    ) as app:
        store.put(waiting)
        done = []
        app.reviews.actionCompleted.connect(lambda *_: done.append(open_problems(store)))
        app.reviews.submit_verdict(
            REPO, 7, "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the fox."
        )
        deadline = time.monotonic() + 5
        while not done:
            assert time.monotonic() < deadline
            QApplication.processEvents()

        assert app.reviews.error_message == ""
        assert done == [[(7, "review.rounds", 1)]]
        app.problems.open(store.problems()[0].id)
        while not app.problems.current:
            assert time.monotonic() < deadline
            QApplication.processEvents()
        assert app.problems.current["title"] == "Reviews still ask for changes after 3 rounds"
        assert app.problems.current["action"] == "reset"
