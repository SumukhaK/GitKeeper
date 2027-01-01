import ast
import json
import os
import sqlite3
import threading
from collections import namedtuple
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import call as mock_call

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubUnavailable, MergeRefused
from gitkeeper.relay import ladder
from gitkeeper.relay.github_reads import IssueDetails
from gitkeeper.relay.live_steps import LiveStep
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.ui.i18n import Translator
from tests.relay.argv_engine import OtherEngine

REPO = "SumukhaK/Setu-mobile"
TEMPLATES = {
    REPO: {
        "review": "Review this:\n<REVIEW PACKET>",
        "changes": (
            "Fix PR <PR_NUMBER> on <BRANCH>: <WORKER PROMPT from the reviewer's verdict block>"
        ),
        "task": "Task <ISSUE_NUMBER>: <ISSUE_TITLE> on <BASE_BRANCH>\n<ISSUE_BODY>",
    }
}
APPROVE = "PROOF:\n- It works | shown | pytest: 3 passed\n\nVERDICT: APPROVE"
CHANGES = "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the fox."
R = Phase.review_needed
A = Phase.awaiting_verdict
C = Phase.ci_failed
M = Phase.ready_to_merge
B = Phase.blocked
ACTIONS = {
    Phase.ci_failed: ["ci_fix_prompt"],
    R: ["review_packet"],
    A: ["review_packet", "submit_verdict", "re_review"],
    M: ["merge"],
    B: ["reset"],
}
PR_SLOTS = ("review_packet", "submit_verdict", "re_review", "ci_fix_prompt", "merge", "reset")
REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
NEW_HEAD = "b" * 40
Pr = namedtuple(
    "Pr",
    "number title body url head_sha head_ref linked_issue is_open is_merged base_sha base_ref "
    "changed_files additions deletions closed_at",
    defaults=("c" * 40, "develop", 0, 0, 0, ""),
)
Check = namedtuple("Check", "check_id check_run_id head_sha conclusion")
Checks = namedtuple("Checks", "head_sha results")


QApplication.instance() or QApplication([])


def test_build_items_uses_the_store_it_is_given(tmp_path):
    from gitkeeper.relay.store import RelayStore
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(PrRecord(REPO, 56, HEAD, Phase.review_needed, 0, 0, None, None))
    github = Mock()
    github.get_pr_details.return_value = SimpleNamespace(title="T")
    try:
        view_model = ReviewsViewModel(github, store, {}, {REPO: ()}, refresh_async=True)
        data = view_model._build_items(store)
        assert data["items"][0]["title"] == "T"
    finally:
        store.close()


def test_build_items_uses_the_cached_title_and_skips_github(tmp_path):
    from gitkeeper.relay.store import RelayStore
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(PrRecord(REPO, 56, HEAD, Phase.review_needed, 0, 0, None, None, "Cached title"))
    github = Mock()
    try:
        view_model = ReviewsViewModel(github, store, {}, {REPO: ()})
        data = view_model._build_items(store)
        assert data["items"][0]["title"] == "Cached title"
        github.get_pr_details.assert_not_called()
    finally:
        store.close()


def test_refresh_worker_uses_its_own_store_connection(tmp_path):
    from PySide6.QtCore import Qt

    from gitkeeper.relay.store import RelayStore
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(PrRecord(REPO, 56, HEAD, Phase.review_needed, 0, 0, None, None, "Cached title"))
    github = Mock()
    results, done = [], threading.Event()
    try:
        view_model = ReviewsViewModel(github, store, {}, {REPO: ()}, refresh_async=True)
        view_model._items_loaded.disconnect(view_model._apply_items)
        view_model._items_loaded.connect(
            lambda data: (results.append(data), done.set()), Qt.DirectConnection
        )
        thread = threading.Thread(target=view_model._refresh_worker)
        thread.start()
        thread.join(2)
        assert done.is_set()
        assert results[0]["items"][0]["title"] == "Cached title"
        github.get_pr_details.assert_not_called()
    finally:
        store.close()


def test_review_actions_run_off_the_caller_thread(tmp_path, monkeypatch):
    import gitkeeper.ui.viewmodels.reviews as reviews_module

    started, release = threading.Event(), threading.Event()
    names, opted_in = [], []

    class FakeStore:
        def __init__(self, path):
            pass

        def close(self):
            pass

    class FakeActions:
        def __init__(self, *args, review_status):
            opted_in.append(review_status)

        def merge(self, repository, pr_number):
            names.append(threading.current_thread().name)
            started.set()
            release.wait(2)
            return True

    _, view_model = make(review_status=(REPO,))
    monkeypatch.setattr(reviews_module, "RelayStore", FakeStore)
    monkeypatch.setattr(reviews_module, "RelayActions", FakeActions)
    view_model._actions_async = True

    assert view_model.merge(REPO, 56) is False
    assert started.wait(2)
    thread = view_model._action_thread
    release.set()
    if thread is not None:
        thread.join(2)
    assert names == ["gitkeeper-review-merge"]
    assert opted_in == [{REPO}]


def make(
    phase=R,
    *,
    templates=None,
    required_checks=None,
    worker_prompt=None,
    autopilot=False,
    translator=None,
    review_status=(),
    review_models=(),
    fix_models=(),
    resting=None,
):
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    relay = Mock()
    reviewed = HEAD if phase is Phase.ready_to_merge else None
    reason = "ci_infrastructure" if phase is Phase.blocked else None
    relay.record = PrRecord(REPO, 56, HEAD, phase, 1, 2, reviewed, reason)
    relay.get.return_value = relay.record
    relay.list_active.return_value = [] if phase is Phase.done else [relay.record]
    relay.stored_prompt = worker_prompt
    relay.get_prompt.return_value = worker_prompt
    relay.pr = Pr(56, "Add fox pet", "PR body", "", HEAD, "feature/fox", 59, True, False)
    failed = Check("unit-tests", "1", HEAD, CheckConclusion.failure)
    if phase is Phase.ready_to_merge:
        relay.checks = Checks(
            HEAD,
            (
                Check("unit-tests", "1", HEAD, CheckConclusion.success),
                Check("detekt", "2", HEAD, CheckConclusion.success),
            ),
        )
    else:
        relay.checks = Checks(HEAD, (failed,))

    def put(record, *, worker_prompt=None):
        relay.record = relay.get.return_value = record
        relay.list_active.return_value = [] if record.phase is Phase.done else [record]
        if worker_prompt is not None:
            relay.stored_prompt = worker_prompt
        relay.get_prompt.return_value = relay.stored_prompt

    relay.put.side_effect = put
    relay.get_pr_details.return_value = relay.pr
    relay.merge_pull_request.return_value = "d" * 40
    relay.get_issue.return_value = IssueDetails(59, "R14 Reviews QML", "Issue body", True)
    relay.get_commit_diff.return_value = "+ fox spirit"
    relay.get_pr_comments.return_value = ()
    relay.get_check_state.return_value = relay.checks
    relay.integration_branch.return_value = "develop"
    relay.get_check_annotations.side_effect = lambda repo, run_id: ("AssertionError: expected fox",)
    relay.get_job_log.return_value = "FoxTest > feeds FAILED\n"
    relay.fail = lambda name, error: setattr(getattr(relay, name), "side_effect", error)
    relay.settings = {}
    relay.get_setting.side_effect = lambda key, default: relay.settings.get(key, default)
    relay.set_setting.side_effect = lambda key, value: relay.settings.__setitem__(key, value)
    relay.focus_pr.return_value = None
    relay.finished_since.return_value = []
    relay.problems.return_value = []
    relay.resting_models.return_value = {} if resting is None else resting
    relay.last_model.return_value = ""
    templates = TEMPLATES if templates is None else templates
    checks = {REPO: ("unit-tests", "detekt")} if required_checks is None else required_checks
    return relay, ReviewsViewModel(
        relay,
        relay,
        templates,
        checks,
        autopilot_enabled=autopilot,
        review_status=review_status,
        translator=translator,
        ladders=lambda store: (review_models, fix_models),
    )


def call(view_model, method, text=CHANGES):
    args = [REPO, 56]
    if method == "submit_verdict":
        args.append(text)
    return getattr(view_model, method)(*args)


STOPPED = "GitKeeper is stopped. Start it on Home, or do this by hand."
OWNERS = {
    Phase.ci_pending: ("gitkeeper", "Waiting for CI"),
    Phase.ready_to_merge: ("you", ""),
    Phase.blocked: ("you", Translator().text("blocked.ci_infrastructure")),
    Phase.done: ("gitkeeper", ""),
    R: ("you", STOPPED),
    A: ("you", STOPPED),
    Phase.changes_requested: ("you", STOPPED),
    C: ("you", STOPPED),
}


@pytest.mark.parametrize("phase", list(Phase))
def test_refresh_projects_items_actions_and_review_waiting(phase):
    _, view_model = make(phase)
    assert view_model.refresh() is True
    item = view_model.items[0] if phase is not Phase.done else None
    if item is None:
        assert view_model.review_waiting is False
        return
    assert tuple(item.values())[:16] == (
        REPO,
        56,
        "Add fox pet",
        phase.value,
        "ci_infrastructure" if phase is Phase.blocked else "",
        1,
        2,
        ACTIONS.get(phase, []),
        HEAD,
        HEAD if phase is Phase.ready_to_merge else None,
        "",
        "",
        *OWNERS[phase],
        0,
        f"Blocked: {OWNERS[B][1]}" if phase is B else "",
    )
    assert view_model.review_waiting is (phase in (R, A))


BLOCKED_LINES = {
    "ci_attempts_exhausted": "CI still fails after 3 fix attempts. "
    "Push a fix yourself, or press Reset for 3 more.",
    "review_rounds_exhausted": "The review still asks for changes after 3 rounds. "
    "Press Reset for 3 more.",
    "ci_infrastructure": "CI stopped before it could test the code. "
    "Re-run the failed jobs on GitHub.",
    "sha256_checkout": "CI cannot check out this SHA-256 repository. "
    "Use actions/checkout v6.0.3 or later.",
    "checks_missing: lint, test": "These required checks never ran: lint, test. "
    "Compare their names in Settings with the workflow on GitHub.",
    "worker_no_progress": "The worker tried twice and pushed no fix. "
    "Push one yourself, or press Reset to try again.",
    "size_cap: 624/400": "The fix needs about 624 lines; the limit is 400. "
    "Split the work into a second issue, or push a smaller fix yourself.",
    "review_failing": "The automatic review failed 3 times. "
    "Check the review models in Settings, then press Reset.",
    "review_unreadable": "The automatic review gave no clear verdict. Press Reset to review again.",
    "asks_missing: Ask 1": "The reviewer didn't say whether these earlier asks are done: Ask 1. "
    "Press Reset to review again.",
    "asks_invalid: Ask 2": "The follow-up's ASKS list was invalid: Ask 2. "
    "Press Reset to review again.",
    "proof_missing": "The approval names no proof. Press Reset to review again.",
    "a_new_code": "Something went wrong",  # Never the raw code.
}


@pytest.mark.parametrize("reason", BLOCKED_LINES)
def test_a_blocked_row_says_why_in_words(reason):
    relay, view_model = make(Phase.blocked)
    relay.list_active.return_value = [replace(relay.record, blocked_reason=reason)]
    assert view_model.refresh() is True
    item = view_model.items[0]
    assert (item["problem"], item["reason"]) == (0, f"Blocked: {BLOCKED_LINES[reason]}")


def test_a_row_names_the_newest_open_problem_and_how_often_it_was_seen():
    relay, view_model = make(Phase.blocked)
    relay.problems.return_value = [SimpleNamespace(id=4, code="ci.infra", count=3)]
    view_model.refresh()
    line = f"Blocked: {BLOCKED_LINES['ci_infrastructure']} · seen 3 times"
    assert (view_model.items[0]["problem"], view_model.items[0]["reason"]) == (4, line)
    relay.problems.assert_called_with(repository=REPO, number=56, limit=1)


def test_an_open_problem_shows_on_a_row_that_is_not_blocked():
    relay, view_model = make()
    relay.problems.return_value = [SimpleNamespace(id=4, code="model.timeout", count=1)]
    view_model.refresh()
    line = "A model took too long and was stopped"
    assert (view_model.items[0]["problem"], view_model.items[0]["reason"]) == (4, line)


def test_refresh_includes_the_stored_worker_prompt():
    _, view_model = make(Phase.changes_requested, worker_prompt="Fix the stored request.")
    assert view_model.refresh() is True
    assert view_model.items[0]["worker_prompt"] == "Fix the stored request."


def test_focus_pr_is_selected_first_and_the_rest_stays():
    relay, view_model = make()
    relay.list_active.return_value = [relay.record, replace(relay.record, number=57)]
    relay.focus_pr.return_value = (REPO, 57)
    assert view_model.refresh() is True
    assert [item["pr_number"] for item in view_model.items] == [57, 56]
    assert view_model.focusPr == f"{REPO}#57"


def test_closed_focus_is_cleared_with_a_notice():
    relay, view_model = make()
    relay.focus_pr.return_value = (REPO, 99)
    assert view_model.refresh() is True
    relay.clear_focus_pr.assert_called_once()
    assert view_model.focusPr == ""
    assert "no longer open" in view_model.focusNotice


def test_refresh_carries_the_last_autopilot_model_short_name():
    relay, view_model = make()
    relay.last_model.return_value = "opencode-go/kimi-k3.1-pro"
    assert view_model.refresh() is True
    assert view_model.items[0]["last_model"] == "kimi-k3.1-pro"


def test_the_approver_of_a_prefixed_entry_is_named_with_its_engine(monkeypatch):
    OtherEngine().register(monkeypatch)
    relay, view_model = make()
    relay.last_model.return_value = "sarvam-code:sarvam-105b"
    assert view_model.refresh() is True
    assert view_model.items[0]["last_model"] == "sarvam-105b (Sarvam Code)"


@pytest.mark.parametrize("method", ["list_active", "get_pr_details"])
def test_refresh_failure_preserves_items_and_hides_exception_text(method):
    relay, view_model = make()
    view_model.refresh()
    relay.fail(method, sqlite3.Error("secret") if method == "list_active" else GitHubUnavailable())
    assert view_model.refresh() is False
    assert view_model.items[0]["pr_number"] == 56
    assert view_model.error_message and "secret" not in view_model.error_message


@pytest.mark.parametrize("method", PR_SLOTS)
@pytest.mark.parametrize("missing", [False, True])
def test_every_pr_slot_refuses_missing_pr_or_illegal_phase(method, missing):
    relay, view_model = make(Phase.ci_pending)
    if missing:
        relay.get.return_value = None
    assert call(view_model, method) in ("", False)
    assert relay.record.phase is Phase.ci_pending
    assert not relay.post_pr_comment.called and not relay.merge_pull_request.called
    assert view_model.error_message


@pytest.mark.parametrize(
    ("method", "phase", "text", "expected", "next_phase"),
    [
        ("review_packet", R, CHANGES, "+ fox spirit", A),
        ("submit_verdict", A, APPROVE, "", M),
        ("submit_verdict", A, CHANGES, "Fix PR 56 on feature/fox: Fix the fox.", B),
        ("re_review", A, CHANGES, True, R),
        ("ci_fix_prompt", C, CHANGES, "CI-fix attempt 2 of 3", C),
        ("merge", M, CHANGES, True, Phase.done),
        ("reset", B, CHANGES, True, Phase.ci_pending),
    ],
)
def test_every_slot_success_path(method, phase, text, expected, next_phase):
    relay, view_model = make(phase)
    if method == "submit_verdict" and text == CHANGES:
        relay.record = replace(relay.record, review_rounds=2)
        relay.get.return_value = relay.record
    result = call(view_model, method, text)
    assert expected in result if isinstance(expected, str) else result is expected
    assert relay.record.phase is next_phase
    if method == "submit_verdict":
        byline = f"GitKeeper review · recorded by the owner · {HEAD}"
        assert relay.post_pr_comment.call_args_list == [mock_call(REPO, 56, f"{byline}\n\n{text}")]
        if text == APPROVE:
            assert relay.record.reviewed_sha == HEAD
        else:
            assert relay.put.call_args.kwargs["worker_prompt"] == result
            assert relay.record.blocked_reason == "review_rounds_exhausted"
    elif method == "review_packet":
        assert "Issue #59: R14 Reviews QML" in result
    elif method == "ci_fix_prompt":
        assert "AssertionError: expected fox" in result
    elif method == "merge":
        assert relay.merge_pull_request.call_args_list == [
            mock_call(REPO, 56, expected_head_sha=HEAD)
        ]
    elif method == "reset":
        assert relay.record == PrRecord(REPO, 56, HEAD, Phase.ci_pending, 0, 0, None, None)


REFUSALS = {
    "packet_github": ("review_packet", R, "get_commit_diff"),
    "verdict_parse": ("submit_verdict", A, "parse"),
    "verdict_comment": ("submit_verdict", A, "post_pr_comment"),
    "verdict_template": ("submit_verdict", A, "changes"),
    "ci_no_failures": ("ci_fix_prompt", C, "no_failures"),
    "ci_missing_checks": ("ci_fix_prompt", C, "missing_checks"),
    "merge_missing_review": ("merge", M, "missing_review"),
    "merge_local_mismatch": ("merge", M, "local_mismatch"),
    "merge_stale": ("merge", M, "stale_head"),
    "merge_refused": ("merge", M, "merge_pull_request"),
}


@pytest.mark.parametrize("case", REFUSALS)
def test_failures_are_refused_without_leaking_exception_text(case):
    method, phase, failure = REFUSALS[case]
    relay, view_model = make(phase)
    text = "not a verdict" if failure == "parse" else CHANGES
    if failure == "changes":
        view_model = make(
            phase, templates={REPO: {k: v for k, v in TEMPLATES[REPO].items() if k != failure}}
        )[1]
    elif failure == "missing_checks":
        view_model = make(phase, required_checks={})[1]
    elif failure == "no_failures":
        relay.checks = Checks(
            HEAD, (relay.checks.results[0]._replace(conclusion=CheckConclusion.success),)
        )
        relay.get_check_state.return_value = relay.checks
    elif failure == "missing_review":
        relay.record = replace(relay.record, reviewed_sha=None)
        relay.get.return_value = relay.record
    elif failure == "local_mismatch":
        relay.record = replace(relay.record, head_sha=NEW_HEAD)
        relay.pr = relay.pr._replace(head_sha=NEW_HEAD)
        relay.get_pr_details.return_value = relay.pr
        relay.get.return_value = relay.record
    elif failure == "stale_head":
        relay.pr = relay.pr._replace(head_sha=NEW_HEAD)
        relay.get_pr_details.return_value = relay.pr
    else:
        relay.fail(
            failure,
            MergeRefused() if failure == "merge_pull_request" else GitHubUnavailable(),
        )

    assert call(view_model, method, text) in ("", False)
    assert relay.record.phase is phase
    if failure != "merge_pull_request":
        assert not relay.merge_pull_request.called
    assert view_model.error_message
    if failure in ("parse", "changes"):
        assert not relay.post_pr_comment.called


@pytest.mark.parametrize(
    "text",
    [
        "Looks good.\n**VERDICT:** APPROVE",
        "VERDICT: APPROVE\nThanks!",
        "VERDICT: CHANGES_REQUESTED\nFix the fox.",
    ],
)
def test_unreadable_verdict_shows_the_parser_reason(text):
    from gitkeeper.relay.verdict import VerdictError, parse_verdict

    relay, view_model = make(A)
    with pytest.raises(VerdictError) as caught:
        parse_verdict(text)

    assert call(view_model, "submit_verdict", text) == ""

    assert view_model.error_message == str(caught.value)
    assert relay.record.phase is A
    assert not relay.post_pr_comment.called


def test_review_packet_uses_repository_specific_template():
    other = "SumukhaK/GitKeeper"
    relay, _ = make()
    relay.record = replace(relay.record, repository=other)
    relay.get.return_value = relay.record
    relay.get_pr_details.return_value = relay.pr
    templates = {
        REPO: {
            "review": "REPO A <REVIEW PACKET>",
            "changes": TEMPLATES[REPO]["changes"],
            "task": TEMPLATES[REPO]["task"],
        },
        other: {
            "review": "REPO B <REVIEW PACKET>",
            "changes": TEMPLATES[REPO]["changes"],
            "task": TEMPLATES[REPO]["task"],
        },
    }
    checks = {REPO: ("unit-tests", "detekt"), other: ("unit-tests", "detekt")}
    from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

    view_model = ReviewsViewModel(relay, relay, templates, checks)
    result = view_model.review_packet(other, 56)

    assert "REPO B" in result
    assert "REPO A" not in result


def test_autopilot_disabled_shows_off_and_nothing_else():
    _, view_model = make()
    view_model.refresh()
    assert view_model.autopilotEnabled is False
    assert view_model.autopilotStatus == "autopilot off"
    assert view_model.restingModels == ""


def test_autopilot_status_follows_the_posted_step_status():
    _, view_model = make(autopilot=True)
    view_model.autopilot_status_posted.emit("#18: approved by kimi-k3.1-pro")
    assert view_model.autopilotStatus == "#18: approved by kimi-k3.1-pro"


def test_autopilot_switch_state_is_set_from_outside():
    _, view_model = make(autopilot=False)

    view_model.setAutopilotOn(True)
    assert view_model.autopilotEnabled is True
    view_model.setAutopilotOn(False)
    assert view_model.autopilotEnabled is False
    assert view_model.autopilotPaused is False


def test_worker_prompt_only_survives_while_it_is_actionable():
    relay, view_model = make(phase=Phase.changes_requested, worker_prompt="Fix the fox.")
    view_model.refresh()
    assert view_model.items[0]["worker_prompt"] == "Fix the fox."

    relay.put(replace(relay.record, head_sha=NEW_HEAD, phase=Phase.ci_pending))
    view_model.refresh()
    assert view_model.items[0]["worker_prompt"] == ""


def test_resting_models_list_short_names_and_local_resume_times():
    from datetime import datetime, timezone

    relay, view_model = make(autopilot=True)
    until = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
    relay.resting_models.return_value = {"opencode-go/kimi-k3.1-pro": until}
    view_model.refresh()
    assert view_model.restingModels == f"kimi-k3.1-pro until {until.astimezone():%H:%M}"


def test_paused_is_cached_so_a_storage_error_never_reaches_qml():
    relay, view_model = make(autopilot=True)
    relay.settings["autopilot_paused"] = "true"
    view_model.setAutopilotOn(True)
    relay.get_setting.side_effect = sqlite3.OperationalError("database is locked")
    assert view_model.autopilotPaused is True
    assert view_model.refresh() is False
    assert view_model.error_message == "The request could not be completed."
    assert view_model.autopilotPaused is True


def test_a_pr_opened_from_home_goes_on_top_until_it_closes():
    relay, view_model = make(M)
    other = replace(relay.record, number=57)
    relay.list_active.return_value = [relay.record, other]
    relay.focus_pr.return_value = (REPO, 56)
    view_model.refresh()
    view_model.focusOn(REPO, 57)
    assert [item["pr_number"] for item in view_model.items] == [57, 56]
    assert view_model.focusPr == f"{REPO}#57"
    view_model.refresh()
    assert (view_model.items[0]["pr_number"], view_model.focusPr) == (57, f"{REPO}#57")
    assert not relay.set_focus_pr.called
    relay.list_active.return_value = [relay.record]
    view_model.refresh()
    assert view_model.focusPr == f"{REPO}#56"


def test_verdict_is_refused_when_the_head_moved_after_the_list_was_shown():
    relay, view_model = make(A)
    assert view_model.refresh() is True
    relay.record = replace(relay.record, head_sha=NEW_HEAD)
    relay.get.return_value = relay.record
    relay.pr = relay.pr._replace(head_sha=NEW_HEAD)
    relay.get_pr_details.return_value = relay.pr
    assert call(view_model, "submit_verdict", APPROVE) == ""
    assert not relay.post_pr_comment.called
    assert view_model.error_message


def live_step(kind="fix", model="opencode-go/hy4", number=56):
    started = datetime.now(timezone.utc) - timedelta(minutes=4, seconds=12)
    return LiveStep(kind, model, REPO, number, "Fix the fox", "", started, started, "")


def set_live(monkeypatch, value):
    import gitkeeper.ui.viewmodels.reviews as reviews_module

    monkeypatch.setattr(
        reviews_module.live_steps, "current", lambda role: value if role == "reviewer" else None
    )


def test_only_runs_reviews_reads_the_autopilot_switch():
    import gitkeeper.ui.viewmodels.reviews as reviews_module

    tree = ast.parse(Path(reviews_module.__file__).read_text(encoding="utf-8"))
    attrs = ("autopilotEnabled", "autopilotPaused")
    readers = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and any(isinstance(c, ast.Attribute) and c.attr in attrs for c in ast.walk(node))
    }
    assert readers == {"_runs_reviews"}


def test_runs_reviews_needs_the_autopilot_on_and_not_paused():
    relay, view_model = make(autopilot=True)
    assert view_model._runs_reviews() is True
    relay.settings["autopilot_paused"] = "true"
    view_model.setAutopilotOn(True)
    assert view_model._runs_reviews() is False
    view_model.setAutopilotOn(False)
    assert view_model._runs_reviews() is False


@pytest.mark.parametrize(
    ("kind", "model", "verb"),
    [
        ("fix", "opencode-go/hy4", "fixing"),
        ("fix_ci", "opencode-go/hy4", "fixing"),
        ("review", "opencode-go/step-5", "reviewing"),
    ],
)
def test_live_reviewer_slot_makes_the_card_running(monkeypatch, kind, model, verb):
    _, view_model = make(R)
    view_model.refresh()
    assert view_model.liveReviewer == {}
    assert view_model._live_timer.isActive() is False
    set_live(monkeypatch, live_step(kind, model))
    view_model._poll_live_reviewer()
    live = view_model.liveReviewer
    short = model.rsplit("/", 1)[-1]
    assert (live["kind"], live["model"], live["repository"], live["number"]) == (
        kind.removesuffix("_ci"),
        short,
        REPO,
        56,
    )
    assert live["startedAt"]
    assert view_model._live_timer.isActive() is True
    assert view_model.items[0]["owner"] == "running"
    assert view_model.items[0]["ownerLine"].startswith(f"{short} is {verb} this now · 4:")
    set_live(monkeypatch, None)
    view_model._poll_live_reviewer()
    assert view_model.liveReviewer == {}
    assert view_model._live_timer.isActive() is False
    assert view_model.items[0]["owner"] == "you"


@pytest.mark.parametrize(
    ("phase", "line"),
    [
        (R, "GitKeeper reviews this next · round 2 of 3"),
        (A, "GitKeeper reviews this next · round 2 of 3"),
        (Phase.changes_requested, "GitKeeper fixes this next · 3 review points"),
        (C, "GitKeeper fixes the failing checks next · attempt 2 of 3"),
    ],
)
def test_gitkeeper_cards_name_the_next_step(phase, line):
    prompt = "Fix this.\n\nEarlier asks that are still open:\nAsk 1: one\n\nAsk 2: two"
    _, view_model = make(
        phase,
        autopilot=True,
        worker_prompt=prompt if phase is Phase.changes_requested else None,
    )
    view_model.refresh()
    assert (view_model.items[0]["owner"], view_model.items[0]["ownerLine"]) == (
        "gitkeeper",
        line,
    )


def later(minutes=40):
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


@pytest.mark.parametrize("phase", [R, A])
def test_resting_review_list_gives_the_card_to_you(phase):
    models = ("opencode-go/hy4", "opencode-go/step-5")
    earliest = later(30)
    relay, view_model = make(
        phase,
        autopilot=True,
        review_models=models,
        resting={models[0]: later(40), models[1]: earliest},
    )
    relay.settings["model_catalog"] = "[]"
    view_model.refresh()
    assert view_model.items[0]["owner"] == "you"
    assert view_model.items[0]["ownerLine"] == (
        f"Every review model is resting until {earliest.astimezone():%H:%M}. "
        "Wait, or do this by hand."
    )


@pytest.mark.parametrize("phase", [Phase.changes_requested, C])
def test_resting_build_list_only_applies_to_fix_phases(phase):
    models = ("opencode-go/glm-5.3",)
    until = later(25)
    relay, view_model = make(phase, autopilot=True, fix_models=models, resting={models[0]: until})
    relay.settings["model_catalog"] = "[]"
    view_model.refresh()
    assert view_model.items[0]["owner"] == "you"
    assert f"until {until.astimezone():%H:%M}" in view_model.items[0]["ownerLine"]
    assert "Every build model is resting" in view_model.items[0]["ownerLine"]
    _, review = make(R, autopilot=True, fix_models=models, resting={models[0]: until})
    review.refresh()
    assert review.items[0]["owner"] == "gitkeeper"


@pytest.mark.parametrize("phase", [R, A, Phase.changes_requested, C])
@pytest.mark.parametrize("resting_count", [1, 2])
def test_resting_snapshot_never_decides_the_owner(phase, resting_count):
    models = ("opencode-go/hy4", "opencode-go/step-5")
    review = phase in (R, A)
    relay, view_model = make(
        phase,
        autopilot=True,
        review_models=models if review else (),
        fix_models=() if review else models,
        resting={model: later(25) for model in models[:resting_count]},
    )
    relay.settings["model_catalog"] = json.dumps(models)
    assert ladder.all_unavailable(models, relay) is False
    view_model.refresh()
    assert view_model.items[0]["owner"] == "gitkeeper"
    assert "resting" not in view_model.items[0]["ownerLine"]


def test_you_count_counts_only_you_cards():
    relay, view_model = make(autopilot=True)
    relay.list_active.return_value = [
        relay.record,
        replace(relay.record, number=57, phase=M),
    ]
    view_model.refresh()
    assert [item["owner"] for item in view_model.items] == ["you", "gitkeeper"]
    assert view_model.youCount == 1
    view_model.setAutopilotOn(False)
    view_model.refresh()
    assert view_model.youCount == 2
