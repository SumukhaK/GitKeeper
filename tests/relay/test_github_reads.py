"""Public GitHub read tests for relay prompt templates."""

from __future__ import annotations

import base64
import json
from urllib.error import HTTPError

import pytest

from gitkeeper.queue.errors import GitHubResponseError
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay.github_reads import IssueDetails, TaskCandidate

API = "https://api.github.com"
REPOSITORY = "SumukhaK/Setu-mobile"
TOKEN = "ghp_test_token"
SHA = "a" * 40


class _Response:
    def __init__(self, body, headers=None):
        self.body = json.dumps(body).encode("utf-8")
        self.headers = headers or {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Opener:
    def __init__(self, *results):
        self._results = list(results)
        self.urls = []

    def __call__(self, request, timeout=None):
        self.urls.append(request.full_url)
        result = self._results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


def _client(*results):
    return GitHubRestClient(API, lambda: TOKEN, opener=_Opener(*results))


def _http_error(status=404):
    return HTTPError(f"{API}/repos/{REPOSITORY}/pulls", status, "boom", {}, None)


def _content(text):
    return {
        "type": "file",
        "encoding": "base64",
        "content": base64.b64encode(text.encode()).decode(),
    }


def test_default_branch_reads_repository_metadata():
    client = _client(_Response({"default_branch": "develop"}))

    assert client.default_branch(REPOSITORY) == "develop"


def test_integration_branch_is_develop_when_it_exists():
    client = _client(_Response({"ref": "refs/heads/develop", "object": {"sha": SHA}}))

    assert client.integration_branch(REPOSITORY) == "develop"


def test_integration_branch_falls_back_to_the_default_branch():
    client = _client(_http_error(404), _Response({"default_branch": "main"}))

    assert client.integration_branch(REPOSITORY) == "main"


def test_integration_branch_rejects_an_unexpected_ref():
    client = _client(_Response([{"ref": "refs/heads/develop-old"}]))

    try:
        client.integration_branch(REPOSITORY)
    except GitHubResponseError:
        return
    raise AssertionError("expected GitHubResponseError")


def test_get_prompt_templates_reads_default_branch_templates():
    metadata = {"default_branch": "main"}
    ref = {"object": {"type": "commit", "sha": SHA}}
    client = _client(
        _Response(metadata),
        _Response(ref),
        _Response(_content("remote review")),
        _Response(_content("remote changes")),
        _Response(_content("remote task")),
    )

    assert client.get_prompt_templates(REPOSITORY) == {
        "review": "remote review",
        "changes": "remote changes",
        "task": "remote task",
    }


def test_get_prompt_templates_omits_missing_templates():
    metadata = {"default_branch": "main"}
    ref = {"object": {"type": "commit", "sha": SHA}}
    client = _client(
        _Response(metadata),
        _Response(ref),
        _http_error(404),
        _Response(_content("remote changes")),
        _http_error(404),
    )

    assert client.get_prompt_templates(REPOSITORY) == {"changes": "remote changes"}


def test_get_prompt_templates_rejects_oversized_template():
    metadata = {"default_branch": "main"}
    ref = {"object": {"type": "commit", "sha": SHA}}
    oversized = "x" * (64 * 1024 + 1)
    client = _client(
        _Response(metadata),
        _Response(ref),
        _Response(_content(oversized)),
        _http_error(404),
        _http_error(404),
    )

    assert client.get_prompt_templates(REPOSITORY) == {}


def test_get_prompt_templates_rejects_bad_encoding():
    metadata = {"default_branch": "main"}
    ref = {"object": {"type": "commit", "sha": SHA}}
    client = _client(
        _Response(metadata),
        _Response(ref),
        _Response({"type": "file", "encoding": "base64", "content": "not-base64!!!"}),
        _http_error(404),
        _http_error(404),
    )

    assert client.get_prompt_templates(REPOSITORY) == {}


def test_get_prompt_templates_returns_empty_for_bad_default_branch():
    metadata = {"default_branch": "main"}
    ref = {"object": {"type": "commit", "sha": "not-a-sha"}}
    client = _client(_Response(metadata), _Response(ref))

    assert client.get_prompt_templates(REPOSITORY) == {}


def test_get_prompt_templates_returns_empty_for_missing_metadata():
    client = _client(_http_error(404))

    assert client.get_prompt_templates(REPOSITORY) == {}


def test_get_pr_comments_follows_pagination_and_keeps_oldest_first_order():
    first_page = f"{API}/repos/{REPOSITORY}/issues/37/comments?per_page=100"
    client = _client(
        _Response([{"body": "first page"}], {"Link": f'<{first_page}&page=2>; rel="next"'}),
        _Response([{"body": "second page"}]),
    )

    assert client.get_pr_comments(REPOSITORY, 37) == ("first page", "second page")


CREATED = "2026-12-14T09:00:00Z"


def _task(number, *, labels=("task",), open_blockers=0, **extra):
    return {
        "number": number,
        "title": f"Task {number}",
        "body": f"Body {number}",
        "state": "open",
        "created_at": CREATED,
        "labels": [{"name": label} for label in labels],
        "issue_dependencies_summary": {"blocked_by": open_blockers, "total_blocked_by": 3},
        **extra,
    }


def _candidate(number, open_blockers=0, blockers_known=True):
    return TaskCandidate(
        REPOSITORY,
        number,
        f"Task {number}",
        f"Body {number}",
        CREATED,
        open_blockers,
        blockers_known,
    )


def test_task_candidates_lists_every_open_task_in_order_with_its_open_blockers():
    client = _client(
        _Response([_task(60, open_blockers=2), _task(61)]), _Response([]), _Response([])
    )

    assert client.task_candidates(REPOSITORY) == [_candidate(60, 2), _candidate(61)]


def test_task_candidates_leaves_out_parked_linked_shipped_and_pull_requests():
    client = _client(
        _Response(
            [
                _task(60, labels=("task", "Queued")),
                _task(61, pull_request={"url": "pr"}),
                _task(62),
                _task(63),
                _task(64),
            ]
        ),
        _Response([{"number": 70, "body": "Closes #62"}]),
        _Response([{"number": 71, "merged_at": CREATED, "body": "Fixes #63"}]),
    )

    assert client.task_candidates(REPOSITORY) == [_candidate(64)]


@pytest.mark.parametrize("summary", [{}, {"issue_dependencies_summary": None}])
def test_a_task_without_a_dependency_summary_has_no_known_blockers(summary):
    task = _task(60)
    del task["issue_dependencies_summary"]
    client = _client(_Response([{**task, **summary}]), _Response([]), _Response([]))

    assert client.task_candidates(REPOSITORY) == [_candidate(60, 0, blockers_known=False)]


@pytest.mark.parametrize(
    "extra",
    [
        {"issue_dependencies_summary": {"blocked_by": "1"}},
        {"issue_dependencies_summary": {"blocked_by": -1}},
        {"issue_dependencies_summary": []},
        {"labels": {}},
        {"labels": [{"name": None}]},
        {"created_at": 7},
    ],
)
def test_task_candidates_rejects_unexpected_shapes(extra):
    client = _client(_Response([{**_task(60), **extra}]), _Response([]), _Response([]))

    with pytest.raises(GitHubResponseError):
        client.task_candidates(REPOSITORY)


def test_next_task_issue_is_the_first_candidate_and_never_a_parked_one():
    client = _client(
        _Response([_task(60, labels=("task", "queued")), _task(61, open_blockers=1), _task(62)]),
        _Response([]),
        _Response([]),
    )

    assert client.next_task_issue(REPOSITORY) == IssueDetails(61, "Task 61", "Body 61", True)


def test_parked_issues_lists_the_open_queued_issues_without_pull_requests():
    opener = _Opener(
        _Response([_task(60, labels=("queued",)), _task(61, pull_request={"url": "pr"})])
    )
    client = GitHubRestClient(API, lambda: TOKEN, opener=opener)

    assert client.parked_issues(REPOSITORY) == [IssueDetails(60, "Task 60", "Body 60", True)]
    assert opener.urls == [
        f"{API}/repos/{REPOSITORY}/issues"
        "?state=open&labels=queued&sort=created&direction=asc&per_page=100"
    ]


@pytest.mark.parametrize(
    ("status", "adds"),
    [("ahead", True), ("diverged", False), ("behind", False), ("identical", False)],
)
def test_adds_to_is_true_only_for_new_commits_on_top(status, adds):
    opener = _Opener(_Response({"status": status}))
    client = GitHubRestClient(API, lambda: TOKEN, opener=opener)

    assert client.adds_to(REPOSITORY, SHA, "b" * 40) is adds
    assert opener.urls == [f"{API}/repos/{REPOSITORY}/compare/{SHA}...{'b' * 40}?per_page=1"]
