"""Tests for closing the linked issue after a merge into the integration branch."""

import logging
import threading
from contextlib import suppress
from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.github_reads import IssueDetails, pr_details
from gitkeeper.relay.issue_close import close_issues, close_linked_issue

REPO = "SumukhaK/GitKeeper"
HEAD = "a" * 40
BASE = "c" * 40
MERGE = "b" * 40
PR_NUMBER = 542
ISSUE_NUMBER = 548
COMMENT = f"Closed by PR #{PR_NUMBER}: merged into develop as {MERGE}."


def payload(*, body="Closes #548", base_ref="develop", is_merged=True):
    return {
        "number": PR_NUMBER,
        "title": "Close the linked issue",
        "body": body,
        "html_url": f"https://github.com/{REPO}/pull/{PR_NUMBER}",
        "state": "closed" if is_merged else "open",
        "merged": is_merged,
        "draft": False,
        "head": {"sha": HEAD, "ref": "feature/548-close", "repo": {"full_name": REPO}},
        "base": {"sha": BASE, "ref": base_ref},
        "user": {"login": "SumukhaK"},
        "merge_commit_sha": MERGE,
    }


class FakeGitHub:
    def __init__(
        self, *, pr=None, issue=None, default_branch="main", integration="develop", failure=None
    ):
        self.pr = pr if pr is not None else pr_details(payload(), PR_NUMBER)
        self.issue = issue if issue is not None else IssueDetails(ISSUE_NUMBER, "Task", "", True)
        self.default_branch_name = default_branch
        self.integration_branch_name = integration
        self.failure = failure
        self.comments = []
        self.closed = []
        self.detail_calls = []
        self.threads = []
        self.reads = None
        self.details_gate = threading.Event()
        self.details_gate.set()
        self.finished = threading.Event()

    def get_pr_details(self, repository, number):
        self.details_gate.wait()
        self.detail_calls.append((repository, number))
        self.worker = threading.current_thread()
        self.threads.append(self.worker.name)
        return self.pr

    def default_branch(self, repository):
        return self.default_branch_name

    def integration_branch(self, repository):
        return self.integration_branch_name

    def get_issue(self, repository, number):
        if self.reads is not None:
            with suppress(threading.BrokenBarrierError):
                self.reads.wait()
        return self.issue

    def post_issue_comment(self, repository, number, body):
        self.comments.append((repository, number, body))

    def close_issue(self, repository, number):
        self.finished.set()
        if self.failure is not None:
            raise self.failure
        self.closed.append((repository, number))


@pytest.mark.parametrize("body", ["Closes #548", "Fixes #548", "Resolves #548"])
def test_a_merge_into_develop_closes_the_linked_issue_naming_the_pr_and_commit(body):
    github = FakeGitHub(pr=pr_details(payload(body=body), PR_NUMBER))
    close_linked_issue(github, REPO, PR_NUMBER)
    assert github.detail_calls == [(REPO, PR_NUMBER)]
    assert github.comments == [(REPO, ISSUE_NUMBER, COMMENT)]
    assert github.closed == [(REPO, ISSUE_NUMBER)]


@pytest.mark.parametrize(
    ("pr", "issue", "default_branch", "integration"),
    [
        (pr_details(payload(base_ref="main"), PR_NUMBER), None, "main", "develop"),
        (pr_details(payload(base_ref="main"), PR_NUMBER), None, "main", "main"),
        (pr_details(payload(base_ref="release/1"), PR_NUMBER), None, "main", "develop"),
        (pr_details(payload(body="No reference"), PR_NUMBER), None, "main", "develop"),
        (pr_details(payload(is_merged=False), PR_NUMBER), None, "main", "develop"),
        (None, IssueDetails(ISSUE_NUMBER, "Task", "", False), "main", "develop"),
    ],
    ids=["default branch", "no develop", "other branch", "no linked issue", "not merged", "closed"],
)
def test_a_pr_that_does_not_qualify_leaves_its_issue_alone(pr, issue, default_branch, integration):
    github = FakeGitHub(pr=pr, issue=issue, default_branch=default_branch, integration=integration)
    close_linked_issue(github, REPO, PR_NUMBER)
    assert github.comments == []
    assert github.closed == []


def test_a_merge_without_a_merge_sha_is_logged_without_closing(caplog):
    github = FakeGitHub(pr=pr_details({**payload(), "merge_commit_sha": None}, PR_NUMBER))
    with caplog.at_level(logging.WARNING):
        close_linked_issue(github, REPO, PR_NUMBER)
    assert github.comments == [] and github.closed == []
    assert f"Could not close the issue linked to {REPO}#{PR_NUMBER}" in caplog.text


def test_a_failed_close_is_logged_without_raising(caplog):
    github = FakeGitHub(failure=GitHubUnavailable())
    with caplog.at_level(logging.WARNING):
        close_issues(github, ((REPO, PR_NUMBER),))
        github.worker.join(2)
    assert github.comments == [(REPO, ISSUE_NUMBER, COMMENT)]
    assert github.closed == []
    assert f"Could not close the issue linked to {REPO}#{PR_NUMBER}" in caplog.text


def test_a_failed_details_read_is_logged(caplog):
    github = FakeGitHub()
    github.get_pr_details = Mock(side_effect=GitHubUnavailable())
    with caplog.at_level(logging.WARNING):
        close_linked_issue(github, REPO, PR_NUMBER)
    assert f"Could not close the issue linked to {REPO}#{PR_NUMBER}" in caplog.text


def test_closing_linked_issues_runs_off_the_ui_thread():
    github = FakeGitHub()
    close_issues(github, ((REPO, PR_NUMBER),))
    assert github.finished.wait(2)
    assert github.threads == ["gitkeeper-close-issue"]


def test_a_poll_without_merges_starts_no_worker():
    github = FakeGitHub()
    close_issues(github, ())
    assert github.detail_calls == []


def test_a_second_poll_for_the_same_merge_starts_no_new_worker():
    github = FakeGitHub()
    github.details_gate.clear()
    github.reads = threading.Barrier(2)
    merges = ((REPO, PR_NUMBER),)
    close_issues(github, merges)
    close_issues(github, merges)
    assert [t.name for t in threading.enumerate()].count("gitkeeper-close-issue") == 1
    github.details_gate.set()
    github.reads.abort()
    assert github.finished.wait(2)
    assert github.comments == [(REPO, ISSUE_NUMBER, COMMENT)]
    assert github.closed == [(REPO, ISSUE_NUMBER)]


def test_a_later_merge_for_the_same_key_gets_a_fresh_worker():
    github = FakeGitHub()
    merges = ((REPO, PR_NUMBER),)
    close_issues(github, merges)
    assert github.finished.wait(2)
    github.finished.clear()
    close_issues(github, merges)
    assert github.finished.wait(2)
    assert github.comments == [(REPO, ISSUE_NUMBER, COMMENT)] * 2


def test_a_failed_comment_is_logged_without_closing_the_issue(caplog):
    github = FakeGitHub()
    github.post_issue_comment = Mock(side_effect=GitHubUnavailable())
    github.close_issue = Mock()
    with caplog.at_level(logging.WARNING):
        close_linked_issue(github, REPO, PR_NUMBER)
    github.close_issue.assert_not_called()
    assert f"Could not close the issue linked to {REPO}#{PR_NUMBER}" in caplog.text
