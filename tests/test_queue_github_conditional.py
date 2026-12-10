"""Conditional GETs: the client remembers ETags and replays the answer on 304.

GitHub does not count a ``304 Not Modified`` against the REST rate limit, so a
poll that finds nothing new costs no quota. These tests pin when the client
sends ``If-None-Match``, what a 304 returns, and that the memory is bounded.
"""

from __future__ import annotations

import pytest

import gitkeeper.queue.github as github_module
from gitkeeper.queue.errors import GitHubResponseError
from gitkeeper.queue.github import GitHubRestClient
from tests.test_queue_github import (
    API,
    COMMENT_URL,
    HEAD_SHA,
    PR_NUMBER,
    REPOSITORY,
    TOKEN,
    _http_error,
    _Opener,
    _pull,
    _Response,
)

PULLS_URL = f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100"
PAGE_TWO = f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100&page=2"
ETAG = 'W/"first"'


def _client(*results):
    opener = _Opener(*results)
    return GitHubRestClient(API, lambda: TOKEN, opener=opener), opener


def _sent_etag(call):
    return call["request"].get_header("If-none-match")


def _not_modified(url=PULLS_URL):
    return _http_error(304, url=url)


def test_first_read_is_unconditional_and_a_304_replays_the_remembered_answer():
    client, opener = _client(
        _Response([_pull(1)], headers={"ETag": ETAG}),
        _not_modified(),
    )

    first = client.list_open_pull_requests(REPOSITORY)
    second = client.list_open_pull_requests(REPOSITORY)

    assert [_sent_etag(call) for call in opener.calls] == [None, ETAG]
    assert [(pr.pr_number, pr.head_sha) for pr in second] == [(1, HEAD_SHA)]
    assert [pr.pr_number for pr in first] == [pr.pr_number for pr in second]
    assert second[0].observed_at >= first[0].observed_at


def test_a_304_keeps_following_the_remembered_next_link():
    link = f'<{PAGE_TWO}>; rel="next"'
    client, opener = _client(
        _Response([_pull(1)], headers={"ETag": ETAG, "Link": link}),
        _Response([_pull(2)], headers={"ETag": '"two"'}),
        _not_modified(),
        _not_modified(PAGE_TWO),
    )

    client.list_open_pull_requests(REPOSITORY)
    again = client.list_open_pull_requests(REPOSITORY)

    assert [pr.pr_number for pr in again] == [1, 2]
    assert [(call["url"], _sent_etag(call)) for call in opener.calls[2:]] == [
        (PULLS_URL, ETAG),
        (PAGE_TWO, '"two"'),
    ]


def test_a_changed_answer_replaces_the_remembered_one():
    client, opener = _client(
        _Response([_pull(1)], headers={"ETag": ETAG}),
        _Response([_pull(2)], headers={"ETag": '"second"'}),
        _not_modified(),
    )

    client.list_open_pull_requests(REPOSITORY)
    client.list_open_pull_requests(REPOSITORY)
    third = client.list_open_pull_requests(REPOSITORY)

    assert [_sent_etag(call) for call in opener.calls] == [None, ETAG, '"second"']
    assert [pr.pr_number for pr in third] == [2]


def test_an_answer_without_an_etag_is_not_remembered():
    client, opener = _client(
        _Response([_pull(1)], headers={"ETag": ETAG}),
        _Response([_pull(1)]),
        _Response([_pull(1)]),
    )

    for _ in range(3):
        client.list_open_pull_requests(REPOSITORY)

    assert [_sent_etag(call) for call in opener.calls] == [None, ETAG, None]


def test_a_304_without_a_remembered_answer_is_a_response_error():
    client, _ = _client(_not_modified())

    with pytest.raises(GitHubResponseError):
        client.list_open_pull_requests(REPOSITORY)


def test_the_memory_is_bounded_and_forgets_the_least_recently_used(monkeypatch):
    monkeypatch.setattr(github_module, "_REMEMBERED_LIMIT", 2)
    client, opener = _client(
        _Response([], headers={"ETag": '"pulls"'}),
        _Response({"id": 1}, headers={"ETag": '"suite-1"'}),
        _not_modified(),
        _Response({"id": 2}, headers={"ETag": '"suite-2"'}),
        _Response([], headers={"ETag": '"pulls-again"'}),
        _Response({"id": 1}),
    )
    suite = f"{API}/repos/{REPOSITORY}/check-suites/"

    client.list_open_pull_requests(REPOSITORY)
    client._get(suite + "1")
    client.list_open_pull_requests(REPOSITORY)  # pulls is now the most recent
    client._get(suite + "2")  # evicts suite 1
    client.list_open_pull_requests(REPOSITORY)
    client._get(suite + "1")

    assert [_sent_etag(call) for call in opener.calls] == [
        None,
        None,
        '"pulls"',
        None,
        '"pulls"',
        None,
    ]


def test_writes_and_diffs_are_never_conditional():
    diff_url = f"{API}/repos/{REPOSITORY}/compare/{'b' * 40}...{'a' * 40}"
    client, opener = _client(
        _Response({"html_url": COMMENT_URL}, headers={"ETag": '"post"'}),
        _Response({"html_url": COMMENT_URL}, headers={"ETag": '"post"'}),
        _Response(b"diff --git a b", headers={"ETag": '"diff"'}),
        _Response(b"diff --git a b", headers={"ETag": '"diff"'}),
    )

    client.post_pr_comment(REPOSITORY, PR_NUMBER, "hi")
    client.post_pr_comment(REPOSITORY, PR_NUMBER, "hi")
    client.get_commit_diff(REPOSITORY, "b" * 40, "a" * 40)
    client.get_commit_diff(REPOSITORY, "b" * 40, "a" * 40)

    assert [_sent_etag(call) for call in opener.calls] == [None] * 4
    assert opener.calls[2]["url"] == diff_url
