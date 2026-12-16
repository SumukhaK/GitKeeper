"""Public GitHub read tests for relay prompt templates."""

from __future__ import annotations

import base64
import json
from urllib.error import HTTPError

from gitkeeper.queue.errors import GitHubResponseError
from gitkeeper.queue.github import GitHubRestClient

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

    def __call__(self, request, timeout=None):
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


def test_get_pr_comments_reads_issue_comments_in_order():
    client = _client(
        _Response([{"body": "first review"}, {"body": "second review"}]),
    )

    assert client.get_pr_comments(REPOSITORY, 37) == ("first review", "second review")


def test_get_pr_comments_follows_pagination_and_keeps_oldest_first_order():
    first_page = f"{API}/repos/{REPOSITORY}/issues/37/comments?per_page=100"
    second_page = f"{first_page}&page=2"
    client = _client(
        _Response([{"body": "first page"}], {"Link": f'<{second_page}>; rel="next"'}),
        _Response([{"body": "second page"}]),
    )

    assert client.get_pr_comments(REPOSITORY, 37) == ("first page", "second page")


def test_get_pr_comments_rejects_a_non_list_response():
    client = _client(_Response({"body": "not a list"}))

    try:
        client.get_pr_comments(REPOSITORY, 37)
    except GitHubResponseError:
        return
    raise AssertionError("expected GitHubResponseError")
