from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitkeeper.queue.checks import CheckConclusion as Conclusion
from gitkeeper.queue.checks import CheckResult, CheckState, PullRequestSnapshot
from gitkeeper.queue.errors import GitHubResponseError, GitHubUnavailable, RepositoryNotFound
from gitkeeper.relay.explain import classify, explain
from gitkeeper.relay.poller import (
    PollResult,
    RelayPoller,
    ignored_line,
    merged_line,
    poll_error_line,
)
from gitkeeper.relay.state import Phase, PrRecord, owner_reset
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator

REPO = "SumukhaK/Setu-mobile"
OTHER_REPO = "SumukhaK/Setu-web"
MISSING_REPO = "SumukhaK/no-such-repo"
OWNER = "SumukhaK"
SHA = "a" * 40
NEW_SHA = "b" * 40
NOW = datetime(2026, 11, 20, tzinfo=timezone.utc)


def snapshot(number=42, **changes):
    item = PullRequestSnapshot(REPO, number, OWNER, REPO, SHA, True, False, NOW)
    return replace(item, **changes)


def details(**changes):
    return SimpleNamespace(**{"is_open": True, "is_merged": False, "is_draft": False, **changes})


def test_poll_errors_are_deduplicated():
    assert poll_error_line("tls", "") == ("poll failed: tls", "poll failed: tls")
    assert poll_error_line("tls", "poll failed: tls") == ("", "poll failed: tls")
    assert poll_error_line(None, "poll failed: tls") == ("", "")


def test_dependency_429_blocks_as_infrastructure():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    github.annotations[1] = ("Could not GET ... 429 Too Many Requests from Maven Central",)
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.blocked_reason) == (Phase.blocked, "ci_infrastructure")


def test_set_owner_switches_the_author_filter():
    instance, github, store = poller()
    github.pulls[REPO] = [snapshot(author="Rakeshcool")]

    instance.set_owner("Rakeshcool")
    instance.poll_once()

    assert store.get(REPO, 42) is not None


def test_poll_stores_the_pull_request_title():
    github = FakeGitHub()
    github.pulls[REPO] = [replace(snapshot(), title="Fix the fox")]
    store = FakeStore()

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).title == "Fix the fox"


def test_real_assertion_failure_stays_ci_failed():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    github.annotations[1] = ("host_test.py:42 expected 1 but was 2",)
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).phase is Phase.ci_failed


LOGS = Path(__file__).parent / "fixtures" / "ci_logs"


def test_a_download_failure_found_only_in_the_job_log_blocks_as_infrastructure():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    github.annotations[1] = ("Process completed with exit code 1.",)
    github.logs[1] = (LOGS / "robolectric_download.log").read_text(encoding="utf-8")
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.blocked_reason) == (Phase.blocked, "ci_infrastructure")
    assert current.ci_attempts == 0


def test_a_real_failure_in_the_job_log_stays_ci_failed():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    github.annotations[1] = ("Process completed with exit code 1.",)
    github.logs[1] = (LOGS / "assertion_failure.log").read_text(encoding="utf-8")
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).phase is Phase.ci_failed


def test_a_download_failure_next_to_a_real_failure_is_a_code_failure():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(
        Conclusion.failure, Conclusion.failure, required=("ci/test", "ci/build")
    )
    github.logs[1] = (LOGS / "robolectric_download.log").read_text(encoding="utf-8")
    github.logs[2] = (LOGS / "assertion_failure.log").read_text(encoding="utf-8")
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).phase is Phase.ci_failed


def test_two_download_failures_are_infrastructure():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(
        Conclusion.failure, Conclusion.failure, required=("ci/test", "ci/build")
    )
    github.logs[1] = github.logs[2] = (LOGS / "robolectric_download.log").read_text(
        encoding="utf-8"
    )
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).blocked_reason == "ci_infrastructure"


def test_each_job_log_is_downloaded_once():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    instance = poller(github, FakeStore(record()))[0]

    instance.poll_once()
    instance.poll_once()

    assert github.log_calls == [(REPO, 1)]


def record(number=42, phase=Phase.ci_pending, **changes):
    item = PrRecord(REPO, number, SHA, phase, 0, 0, None, None)
    return replace(item, **changes)


def changes_requested(byline: str) -> str:
    return f"{byline}\n\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."


def test_first_seen_pr_counts_earlier_changes_requested_verdicts():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.comments[(REPO, 42)] = (
        changes_requested(f"GitKeeper autopilot review · opencode/model · {SHA}"),
        changes_requested(f"GitKeeper review · recorded by the owner · {SHA}"),
        f"GitKeeper autopilot review · opencode/model · {SHA}\n\nVERDICT: APPROVE",
    )
    store = FakeStore()

    poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.review_rounds) == (Phase.review_needed, 2)


def test_first_seen_pr_with_three_rejections_blocks_and_reset_restarts_it():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.comments[(REPO, 42)] = tuple(
        changes_requested(f"GitKeeper autopilot review · opencode/model · {SHA}") for _ in range(3)
    )
    store = FakeStore()
    instance = poller(github, store)[0]

    instance.poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.review_rounds, current.blocked_reason) == (
        Phase.blocked,
        3,
        "review_rounds_exhausted",
    )
    assert github.comment_calls == [(REPO, 42)]

    store.put(owner_reset(current))
    instance.poll_once()

    restarted = store.get(REPO, 42)
    assert (restarted.phase, restarted.review_rounds) == (Phase.review_needed, 0)
    assert github.comment_calls == [(REPO, 42)]


def test_a_stored_pr_is_not_recounted():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.comments[(REPO, 42)] = tuple(
        changes_requested(f"GitKeeper autopilot review · opencode/model · {SHA}") for _ in range(3)
    )
    store = FakeStore(record(phase=Phase.review_needed, review_rounds=1))

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).review_rounds == 1
    assert github.comment_calls == []


def test_a_reopened_pr_returns_to_reviews_and_rebuilds_review_rounds():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.details[(REPO, 42)] = details()
    github.comments[(REPO, 42)] = (
        changes_requested(f"GitKeeper autopilot review · opencode/model · {SHA}"),
    )
    store = FakeStore(record(phase=Phase.done, review_rounds=2))

    result = poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.review_rounds) == (Phase.review_needed, 1)
    assert github.detail_calls == [(REPO, 42)]
    assert github.comment_calls == [(REPO, 42)]
    assert result.changed[0].phase is Phase.review_needed
    assert store.prompt_writes == [""]


def test_a_reopened_pr_with_three_rejections_blocks_without_another_round():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.details[(REPO, 42)] = details()
    github.comments[(REPO, 42)] = tuple(
        changes_requested(f"GitKeeper autopilot review · opencode/model · {SHA}") for _ in range(3)
    )
    store = FakeStore(record(phase=Phase.done))

    poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.review_rounds, current.blocked_reason) == (
        Phase.blocked,
        3,
        "review_rounds_exhausted",
    )
    assert github.comment_calls == [(REPO, 42)]


@pytest.mark.parametrize(
    "closed",
    [{"is_open": False, "is_merged": True}, {"is_open": False, "is_merged": False}],
)
def test_a_done_pr_on_the_open_list_stays_done_when_merged_or_closed(closed):
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.details[(REPO, 42)] = details(**closed)
    current = record(phase=Phase.done, review_rounds=2)
    store = FakeStore(current)

    result = poller(github, store)[0].poll_once()

    assert github.detail_calls == [(REPO, 42)]
    assert github.check_calls == []
    assert github.comment_calls == []
    assert store.puts == []
    assert store.get(REPO, 42) is current
    assert result.changed == ()
    assert result.merged == ()


@pytest.mark.parametrize(
    ("on_github", "left"),
    [({"is_open": False, "is_merged": True}, 0), ({"is_open": False}, 0), ({}, 1)],
    ids=["merged", "closed", "still open"],
)
def test_a_pr_finished_on_github_has_no_open_problems(tmp_path, on_github, left):
    github = FakeGitHub()
    github.pulls[REPO] = []
    github.details[(REPO, 42)] = details(**on_github)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.put(record(phase=Phase.blocked, blocked_reason="review_failing"))
        store.record_problem(
            "review", "stopped", "review.failing", "", "", repository=REPO, number=42, at=NOW
        )

        poller(github, store)[0].poll_once()

        assert store.open_problem_count() == left


def test_a_merge_during_a_poll_keeps_the_pr_done_and_is_not_logged_twice():
    first = record(1, phase=Phase.ready_to_merge, reviewed_sha=SHA)
    store = FakeStore(first, record(2, phase=Phase.ci_pending))
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot(1), snapshot(2)]
    github.check_states[(REPO, SHA)] = checks(Conclusion.success)
    read_checks = github.get_check_state

    def get_check_state(repository, number, head_sha, required_check_ids):
        result = read_checks(repository, number, head_sha, required_check_ids)
        if number == 2:
            # The owner presses Merge while #2's checks are being read.
            store.put(replace(first, phase=Phase.done))
        return result

    github.get_check_state = get_check_state
    instance = poller(github, store)[0]

    result = instance.poll_once()

    assert store.get(REPO, 1).phase is Phase.done
    assert [item.number for item in result.changed] == [2]
    assert result.merged == ()
    assert store.get(REPO, 2).phase is Phase.review_needed

    github.pulls[REPO] = [snapshot(2)]
    github.details[(REPO, 1)] = details(is_open=False, is_merged=True)
    later = instance.poll_once()

    assert store.get(REPO, 1).phase is Phase.done
    assert later.changed == ()
    assert later.merged == ()


@pytest.mark.parametrize(
    ("before", "during"),
    [
        (Phase.review_needed, Phase.awaiting_verdict),
        (Phase.awaiting_verdict, Phase.changes_requested),
        (Phase.awaiting_verdict, Phase.ready_to_merge),
    ],
)
def test_a_review_change_during_a_poll_is_not_overwritten(before, during):
    first = record(phase=before, reviewed_sha=SHA)
    store = FakeStore(first)
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    read_checks = github.get_check_state

    def get_check_state(repository, number, head_sha, required_check_ids):
        result = read_checks(repository, number, head_sha, required_check_ids)
        store.put(replace(first, phase=during))
        return result

    github.get_check_state = get_check_state
    instance = poller(github, store)[0]

    result = instance.poll_once()

    assert store.get(REPO, 42).phase is during
    assert result.changed == ()
    assert store.puts == [replace(first, phase=during)]

    assert instance.poll_once().changed == ()
    assert store.get(REPO, 42).phase is during


def test_a_review_change_during_a_closed_pr_update_is_not_overwritten():
    first = record(phase=Phase.review_needed)
    store = FakeStore(first)
    github = FakeGitHub()
    github.details[(REPO, 42)] = details(is_open=False, is_merged=True)
    read_details = github.get_pr_details

    def get_pr_details(repository, number):
        result = read_details(repository, number)
        store.put(replace(first, phase=Phase.changes_requested))
        return result

    github.get_pr_details = get_pr_details
    instance = poller(github, store)[0]

    result = instance.poll_once()

    assert store.get(REPO, 42).phase is Phase.changes_requested
    assert result.changed == ()
    assert result.merged == ()
    assert store.puts == [replace(first, phase=Phase.changes_requested)]

    again = instance.poll_once()
    assert [item.phase for item in again.changed] == [Phase.done]
    assert store.get(REPO, 42).phase is Phase.done


def test_a_review_change_during_a_reopen_is_not_overwritten():
    first = record(phase=Phase.done)
    concurrent = replace(first, phase=Phase.changes_requested)
    store = FakeStore(first)
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.details[(REPO, 42)] = details()
    read_checks = github.get_check_state

    def get_check_state(repository, number, head_sha, required_check_ids):
        result = read_checks(repository, number, head_sha, required_check_ids)
        store.put(concurrent)
        return result

    github.get_check_state = get_check_state
    instance = poller(github, store)[0]

    result = instance.poll_once()

    assert store.get(REPO, 42) == concurrent
    assert result.changed == ()
    assert store.puts == [concurrent]


def test_details_are_read_only_for_a_done_record_on_the_open_list():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot(1), snapshot(2)]
    github.details[(REPO, 2)] = details()
    github.comments[(REPO, 2)] = ()
    store = FakeStore(record(1), record(2, phase=Phase.done))

    poller(github, store)[0].poll_once()

    assert github.detail_calls == [(REPO, 2)]


def test_a_new_pr_does_not_read_details():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]

    poller(github, FakeStore())[0].poll_once()

    assert github.detail_calls == []


def checks(*conclusions, required=("ci/test",), head_sha=SHA):
    names = required if len(conclusions) == len(required) else (required[0],) * len(conclusions)
    results = tuple(
        CheckResult(name, str(index + 1), head_sha, value)
        for index, (name, value) in enumerate(zip(names, conclusions, strict=False))
    )
    return CheckState(head_sha, required, results)


class FakeGitHub:
    def __init__(self):
        self.pulls = {REPO: []}
        self.missing = set()
        self.check_states = {(REPO, SHA): checks(Conclusion.success)}
        self.details = {}
        self.check_calls = []
        self.detail_calls = []
        self.annotations = {}
        self.logs = {}
        self.log_calls = []
        self.comments = {}
        self.comment_calls = []

    def get_job_log(self, repository, job_id):
        if type(job_id) is not int:
            raise GitHubResponseError()
        self.log_calls.append((repository, job_id))
        return self.logs.get(job_id, "")

    def list_open_pull_requests(self, repository):
        if repository in self.missing:
            raise RepositoryNotFound(repository)
        return self.pulls.get(repository, [])

    def get_check_state(self, repository, number, head_sha, required_check_ids):
        self.check_calls.append((repository, number, head_sha, required_check_ids))
        value = self.check_states[(repository, head_sha)]
        if isinstance(value, Exception):
            raise value
        return value

    def get_check_annotations(self, repository, check_run_id):
        if type(check_run_id) is not int:  # the real client accepts only int ids
            raise GitHubResponseError()
        return self.annotations.get(check_run_id, ())

    def get_pr_comments(self, repository, number):
        self.comment_calls.append((repository, number))
        return self.comments.get((repository, number), ())

    def get_pr_details(self, repository, number):
        self.detail_calls.append((repository, number))
        value = self.details[(repository, number)]
        if isinstance(value, Exception):
            raise value
        return value


class FakeStore:
    def __init__(self, *records):
        self.records = {(item.repository, item.number): item for item in records}
        self.puts = []
        self.prompt_writes = []
        self.merges = []

    def get(self, repository, number):
        return self.records.get((repository, number))

    def put(self, item, *, worker_prompt=None):
        self.records[(item.repository, item.number)] = item
        self.puts.append(item)
        self.prompt_writes.append(worker_prompt)

    def record_merge(self, repository, number):
        self.merges.append((repository, number))

    def list_active(self):
        return [item for item in self.records.values() if item.phase is not Phase.done]


class FakeClock:
    now = 0.0

    def monotonic(self):
        return self.now


def poller(github=None, store=None, repos=(REPO,), notify=None, clock=None, required=None):
    github = github or FakeGitHub()
    store = store or FakeStore()
    required = required or {repo: ("ci/test",) for repo in repos}
    config = SimpleNamespace(owner=OWNER, repositories=repos, required_checks=required)
    return RelayPoller(github, store, config, clock or FakeClock(), notify), github, store


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("author", "someone-else"),
        ("author", None),
        ("head_repository", "someone-else/Setu-mobile"),
        ("head_repository", None),
        ("is_draft", True),
    ],
)
def test_ineligible_prs_are_ignored_entirely(field, value):
    instance, github, store = poller()
    github.pulls[REPO] = [snapshot(**{field: value})]
    result = instance.poll_once()
    assert replace(result, ignored={}) == PollResult((), False, 30)
    assert github.check_calls == []
    assert store.puts == []


@pytest.mark.parametrize(
    ("conclusions", "required", "phase"),
    [
        ((Conclusion.success,), ("ci/test",), Phase.review_needed),
        ((Conclusion.success,) * 2, ("ci/test", "ci/lint"), Phase.review_needed),
        ((Conclusion.failure,), ("ci/test",), Phase.ci_failed),
        ((Conclusion.failure, Conclusion.success), ("ci/test",), Phase.ci_failed),
        ((Conclusion.success, Conclusion.success), ("ci/test",), Phase.review_needed),
        ((Conclusion.success, Conclusion.failure), ("ci/test", "ci/lint"), Phase.ci_failed),
        ((Conclusion.cancelled,), ("ci/test",), Phase.blocked),
        ((Conclusion.timed_out,), ("ci/test",), Phase.blocked),
        ((Conclusion.startup_failure,), ("ci/test",), Phase.blocked),
        ((), ("ci/test",), Phase.ci_pending),
        ((Conclusion.success,), ("ci/test", "ci/lint"), Phase.ci_pending),
        ((Conclusion.neutral,), ("ci/test",), Phase.ci_pending),
        ((Conclusion.skipped,), ("ci/test",), Phase.ci_pending),
        ((Conclusion.action_required,), ("ci/test",), Phase.ci_pending),
        ((Conclusion.stale,), ("ci/test",), Phase.ci_pending),
    ],
)
def test_required_check_conclusions_map_to_relay_phases(conclusions, required, phase):
    instance, github, store = poller(required={REPO: required})
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(*conclusions, required=required)
    result = instance.poll_once()
    assert store.get(REPO, 42).phase is phase
    assert result.changed == (store.get(REPO, 42),)
    assert result.active is True
    assert github.check_calls == [(REPO, 42, SHA, required)]


@pytest.mark.parametrize(
    ("conclusions", "missing"),
    [((), "ci/test, ci/lint"), ((Conclusion.success,), "ci/lint")],
)
def test_missing_checks_wait_ten_minutes_then_block_naming_them(conclusions, missing):
    clock = FakeClock()
    required = ("ci/test", "ci/lint")
    instance, github, store = poller(clock=clock, required={REPO: required})
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(*conclusions, required=required)
    instance.poll_once()
    clock.now = 540
    instance.poll_once()
    assert store.get(REPO, 42).phase is Phase.ci_pending
    clock.now = 599
    instance.poll_once()
    assert store.get(REPO, 42).phase is Phase.ci_pending
    github.pulls[REPO] = [snapshot(head_sha=NEW_SHA)]
    github.check_states[(REPO, NEW_SHA)] = checks(*conclusions, required=required, head_sha=NEW_SHA)
    clock.now = 600
    instance.poll_once()
    assert store.get(REPO, 42).phase is Phase.ci_pending
    clock.now = 1199
    instance.poll_once()
    assert store.get(REPO, 42).phase is Phase.ci_pending
    clock.now = 1200
    result = instance.poll_once()
    current = store.get(REPO, 42)
    assert (current.phase, current.blocked_reason) == (Phase.blocked, f"checks_missing: {missing}")
    assert result.changed == (current,)


def test_a_repository_without_required_checks_goes_straight_to_review():
    instance, github, store = poller(required={REPO: ()})
    github.pulls[REPO] = [snapshot()]
    instance.poll_once()
    assert store.get(REPO, 42).phase is Phase.review_needed
    assert github.check_calls == []


def test_phase_changes_are_persisted_and_notified_once():
    notifications = []
    instance, github, store = poller(store=FakeStore(record()), notify=notifications.append)
    github.pulls[REPO] = [snapshot()]
    result = instance.poll_once()
    assert result.changed[0].phase is Phase.review_needed
    assert store.puts == list(result.changed)
    assert notifications == [result]


def test_new_head_is_persisted_without_a_phase_notification():
    notifications = []
    current = record(phase=Phase.review_needed)
    instance, github, store = poller(store=FakeStore(current), notify=notifications.append)
    github.pulls[REPO] = [snapshot(head_sha=NEW_SHA)]
    github.check_states[(REPO, NEW_SHA)] = checks(Conclusion.success, head_sha=NEW_SHA)
    result = instance.poll_once()
    assert store.get(REPO, 42).head_sha == NEW_SHA
    assert store.prompt_writes == [""]
    assert result.changed == ()
    assert notifications == []


@pytest.mark.parametrize(
    ("closed", "merged"),
    [
        ({"is_open": False}, ()),
        ({"is_open": False, "is_merged": True}, ((REPO, 42),)),
    ],
)
def test_missing_pr_is_reread_and_marked_done(closed, merged):
    instance, github, store = poller(store=FakeStore(record(phase=Phase.ready_to_merge)))
    github.details[(REPO, 42)] = details(**closed)
    result = instance.poll_once()
    assert github.detail_calls == [(REPO, 42)]
    assert github.check_calls == []
    assert store.get(REPO, 42).phase is Phase.done
    assert result.changed[0].phase is Phase.done
    assert result.active is False
    assert tuple(store.merges) == result.merged == merged
    assert instance.poll_once().merged == ()


def test_merged_line_names_the_pr_merged_on_github():
    assert merged_line(42) == "#42 was merged on GitHub"


@pytest.fixture(autouse=True)
def _close_calls(monkeypatch):
    calls = []
    monkeypatch.setattr("gitkeeper.relay.poller.close_issues", lambda g, m: calls.append(m))
    return calls


def test_a_merge_seen_by_the_poller_closes_the_linked_issue_once(_close_calls):
    instance, github, store = poller(store=FakeStore(record(phase=Phase.ready_to_merge)))
    github.details[(REPO, 42)] = details(is_open=False, is_merged=True)
    result = instance.poll_once()
    assert result.merged == ((REPO, 42),)
    assert _close_calls == [((REPO, 42),)]
    assert instance.poll_once().merged == ()
    assert _close_calls == [((REPO, 42),)]


def test_a_pr_closed_without_merging_leaves_its_issue_alone(_close_calls):
    instance, github, store = poller(store=FakeStore(record(phase=Phase.ready_to_merge)))
    github.details[(REPO, 42)] = details(is_open=False)
    result = instance.poll_once()
    assert result.merged == ()
    assert store.get(REPO, 42).phase is Phase.done
    assert _close_calls == []


def test_api_failure_preserves_state_and_backs_off_to_five_minutes():
    current = record()
    instance, github, store = poller(store=FakeStore(current), repos=(REPO, OTHER_REPO))
    github.pulls[REPO] = [snapshot()]
    github.pulls[OTHER_REPO] = [snapshot(repository=OTHER_REPO, head_repository=OTHER_REPO)]
    github.check_states[(OTHER_REPO, SHA)] = GitHubUnavailable()
    results = [instance.poll_once() for _ in range(5)]
    assert [result.delay for result in results] == [30, 60, 120, 240, 300]
    assert all(result.changed == () and result.active for result in results)
    assert store.get(REPO, 42) is current
    assert store.puts == []
    github.pulls[OTHER_REPO] = []
    github.check_states[(OTHER_REPO, SHA)] = checks(Conclusion.success)
    assert instance.poll_once().delay == 15


def test_a_missing_repository_is_a_named_problem_that_says_where_to_fix_it(tmp_path):
    github = FakeGitHub()
    github.missing.add(MISSING_REPO)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        instance = poller(github, store, repos=(MISSING_REPO, REPO))[0]

        result = instance.poll_once()

        assert result.error is None
        assert result.missing == (MISSING_REPO,)
        [problem] = store.problems()
        assert (problem.code, problem.repository) == ("github.repository_missing", MISSING_REPO)
        assert MISSING_REPO in problem.summary
        assert f"GitHub returned 404 for {MISSING_REPO}" in problem.detail
        step = Translator().text(explain(problem.code).step_key)
        assert "Settings" in step
        assert "remove" in step


def test_other_repositories_keep_going_when_one_is_missing(tmp_path):
    github = FakeGitHub()
    github.missing.add(MISSING_REPO)
    github.pulls[REPO] = [snapshot()]
    github.pulls[OTHER_REPO] = [snapshot(repository=OTHER_REPO, head_repository=OTHER_REPO)]
    github.check_states[(OTHER_REPO, SHA)] = checks(Conclusion.success)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.put(PrRecord(MISSING_REPO, 7, SHA, Phase.ci_pending, 0, 0, None, None))
        instance = poller(github, store, repos=(MISSING_REPO, REPO, OTHER_REPO))[0]

        result = instance.poll_once()

        assert {(item.repository, item.number) for item in result.changed} == {
            (REPO, 42),
            (OTHER_REPO, 42),
        }
        assert store.get(REPO, 42).phase is Phase.review_needed
        assert store.get(OTHER_REPO, 42).phase is Phase.review_needed
        assert store.get(MISSING_REPO, 7).phase is Phase.ci_pending
        assert github.detail_calls == []


def test_a_missing_repository_problem_closes_when_github_finds_it_again(tmp_path):
    github = FakeGitHub()
    github.missing.add(MISSING_REPO)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        instance = poller(github, store, repos=(MISSING_REPO, REPO))[0]
        assert instance.poll_once().missing == (MISSING_REPO,)
        assert store.open_problem_count() == 1

        github.missing.clear()
        result = instance.poll_once()

        assert result.missing == ()
        assert store.open_problem_count() == 0


def test_a_missing_repository_problem_closes_when_the_repository_is_removed_from_config(tmp_path):
    github = FakeGitHub()
    github.missing.add(MISSING_REPO)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        instance = poller(github, store, repos=(MISSING_REPO, REPO))[0]
        assert instance.poll_once().missing == (MISSING_REPO,)
        assert store.open_problem_count() == 1

        shorter = poller(github, store, repos=(REPO,))[0]
        result = shorter.poll_once()

        assert result.missing == ()
        assert store.open_problem_count() == 0


def test_a_real_connection_failure_still_reports_github_cannot_be_reached():
    github = FakeGitHub()
    github.missing.add(MISSING_REPO)
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = GitHubUnavailable()
    instance = poller(github, repos=(MISSING_REPO, REPO))[0]

    result = instance.poll_once()

    assert isinstance(result.error, GitHubUnavailable)
    assert classify(result.error) == "github.unavailable"


def test_open_prs_by_other_authors_are_reported():
    instance, github, store = poller()
    github.pulls[REPO] = [
        snapshot(1, author="Rakeshcool"),
        snapshot(2, author="Rakeshcool"),
        snapshot(3, author="someone"),
        snapshot(4, author="draft-author", is_draft=True),
        snapshot(5),
    ]

    result = instance.poll_once()

    assert result.ignored == {REPO: ("Rakeshcool", "someone")}


def test_ignored_line_names_the_authors_once():
    ignored = {REPO: ("Rakeshcool",)}
    line, previous = ignored_line(ignored, OWNER, "")

    assert line == (
        f"{REPO}: open PRs by @Rakeshcool are not watched; GitKeeper watches PRs by @SumukhaK."
    )
    assert ignored_line(ignored, OWNER, previous) == ("", previous)
    assert ignored_line({}, OWNER, previous) == ("", "")


SHA256 = "c" * 64
CHECKOUT_FAILURE = "The process '/usr/bin/git' failed with exit code 128"


def test_sha256_checkout_failure_blocks_at_once_without_retries():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot(head_sha=SHA256)]
    github.check_states[(REPO, SHA256)] = checks(Conclusion.failure, head_sha=SHA256)
    github.annotations[1] = (CHECKOUT_FAILURE,)
    store = FakeStore(record(head_sha=SHA256))

    poller(github, store)[0].poll_once()

    current = store.get(REPO, 42)
    assert (current.phase, current.blocked_reason, current.ci_attempts) == (
        Phase.blocked,
        "sha256_checkout",
        0,
    )


def test_a_sha256_head_with_an_ordinary_failure_still_retries():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot(head_sha=SHA256)]
    github.check_states[(REPO, SHA256)] = checks(Conclusion.failure, head_sha=SHA256)
    github.annotations[1] = ("AssertionError: 1 != 2",)
    store = FakeStore(record(head_sha=SHA256))

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).phase is Phase.ci_failed


def test_a_sha1_checkout_failure_still_retries():
    github = FakeGitHub()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.failure)
    github.annotations[1] = (CHECKOUT_FAILURE,)
    store = FakeStore(record())

    poller(github, store)[0].poll_once()

    assert store.get(REPO, 42).phase is Phase.ci_failed


def test_a_pr_waiting_for_review_slows_to_one_minute_and_running_ci_stays_fast():
    instance, github, store = poller()
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.success)
    waiting = [instance.poll_once().delay for _ in range(4)]
    store.put(record(phase=Phase.ci_pending))
    github.check_states[(REPO, SHA)] = checks(Conclusion.action_required)
    running = [instance.poll_once().delay for _ in range(3)]

    assert waiting == [15, 30, 60, 60]
    assert running == [15, 15, 15]


def test_nothing_open_slows_to_five_minutes_and_hurry_resets_once():
    instance, _, _ = poller()
    idle = [instance.poll_once().delay for _ in range(6)]
    instance.hurry()
    after = [instance.poll_once().delay for _ in range(2)]

    assert idle == [30, 60, 120, 240, 300, 300]
    assert after == [15, 30]


def test_a_stored_change_counts_as_activity():
    instance, github, store = poller(store=FakeStore(record(phase=Phase.review_needed)))
    github.pulls[REPO] = [snapshot()]
    github.check_states[(REPO, SHA)] = checks(Conclusion.success)
    instance.poll_once()
    instance.poll_once()
    github.pulls[REPO] = [snapshot(head_sha=NEW_SHA)]
    github.check_states[(REPO, NEW_SHA)] = checks(Conclusion.success, head_sha=NEW_SHA)

    assert instance.poll_once().delay == 15
