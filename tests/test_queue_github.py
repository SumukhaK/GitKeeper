"""GitHub control-plane adapter tests.

The adapter is fenced to fixed queue error categories and performs exactly one
HTTP request per intended endpoint operation, because the poller owns backoff.
These tests pin the wire mapping, pagination, per-page observation timestamps,
error translation, default-branch configuration decoding, and relay writes
without any network access.
"""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote

import pytest

from gitkeeper.queue.checks import (
    CheckConclusion,
    PullRequestSnapshot,
)
from gitkeeper.queue.errors import (
    ErrorCategory,
    GitHubAuthorizationError,
    GitHubResponseError,
    GitHubUnavailable,
    MergeRefused,
    PullRequestNotFound,
    RepositoryNotFound,
)
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay.github_reads import PrDetails

API = "https://api.github.com"
REPOSITORY = "SumukhaK/Setu-mobile"
OTHER_REPOSITORY = "SumukhaK/Setu-web"
PR_NUMBER = 42
HEAD_SHA = "a153271a18241b3cf5b9d5ed7025916c6b11e9f8"
OTHER_SHA = "b153271a18241b3cf5b9d5ed7025916c6b11e9f8"
COMMIT_SHA = "c153271a18241b3cf5b9d5ed7025916c6b11e9f8"
BLOB_SHA = "d153271a18241b3cf5b9d5ed7025916c6b11e9f8"
BASE_SHA = "e153271a18241b3cf5b9d5ed7025916c6b11e9f8"
TOKEN = "ghp_test_token"
DEFAULT_BRANCH = "main"
RUN_ID = 901
SUITE_ID = 77
REQUIRED = ("ci/lint", "ci/test")
LABEL_QUEUED = "gitkeeper/worker-queued"
LABEL_RUNNING = "gitkeeper/worker-running"
LABEL_BLOCKED = "gitkeeper/worker-blocked"
UNRELATED_LABEL = "bug"

AUTHORIZATION_MESSAGE = "GitHub authorization failed."
UNAVAILABLE_MESSAGE = "GitHub is unavailable."
RESPONSE_MESSAGE = "GitHub returned an invalid response."
NOT_FOUND_MESSAGE = "The pull request was not found."
MERGE_REFUSED_MESSAGE = "GitHub refused the pull request merge."
COMMENT_URL = f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}#issuecomment-123"


class _Response:
    """Minimal stand-in for an ``http.client.HTTPResponse``."""

    def __init__(self, body, headers=None, status=200):
        if isinstance(body, bytes):
            self.body = body
        else:
            self.body = json.dumps(body).encode("utf-8")
        self.headers = headers if headers is not None else {}
        self.status = status
        self._offset = 0

    def read(self, size=-1):
        if size < 0:
            return self.body
        chunk = self.body[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _PlainResponse:
    """A response without context-manager support."""

    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")

    def read(self):
        return self.body


class _Opener:
    """Records every opener call and replays queued results or exceptions."""

    def __init__(self, *results):
        self._results = list(results)
        self.calls = []

    def __call__(self, request, timeout=None):
        self.calls.append(
            {
                "request": request,
                "url": request.full_url,
                "timeout": timeout,
                "called_at": datetime.now(timezone.utc),
            }
        )
        result = self._results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


def _client(*results, token=TOKEN, timeout_seconds=20.0):
    opener = _Opener(*results)
    client = GitHubRestClient(
        API,
        lambda: token,
        opener=opener,
        timeout_seconds=timeout_seconds,
    )
    return client, opener


def _pull(
    number,
    *,
    sha=HEAD_SHA,
    state="open",
    draft=False,
    author="SumukhaK",
    head_repository=REPOSITORY,
    title="A pull request",
):
    return {
        "number": number,
        "title": title,
        "state": state,
        "draft": draft,
        "user": None if author is None else {"login": author},
        "head": {
            "sha": sha,
            "repo": (None if head_repository is None else {"full_name": head_repository}),
        },
    }


def _check_run(
    name,
    *,
    run_id=RUN_ID,
    sha=HEAD_SHA,
    conclusion="success",
    suite_id=SUITE_ID,
):
    return {
        "id": run_id,
        "name": name,
        "head_sha": sha,
        "conclusion": conclusion,
        "check_suite": {"id": suite_id},
    }


def _check_page(*runs):
    return {"total_count": len(runs), "check_runs": list(runs)}


def _checks_url():
    return f"{API}/repos/{REPOSITORY}/commits/{HEAD_SHA}/check-runs?per_page=100"


def _config_payload(**overrides):
    payload = {
        "worker_enabled": True,
        "polling_preferences": {"mode": "adaptive"},
        "motion_preference": "reduced",
        "deterministic_check_ids": ["ci/lint", "ci/test"],
    }
    payload.update(overrides)
    return payload


def _contents_payload(body, *, content=None, encoding="base64"):
    if content is None:
        content = base64.b64encode(json.dumps(body).encode("utf-8")).decode("ascii")
    return {
        "type": "file",
        "name": "gitkeeper.json",
        "path": ".github/gitkeeper.json",
        "sha": BLOB_SHA,
        "encoding": encoding,
        "content": content,
    }


def _http_error(status, *, url=f"{API}/repos/{REPOSITORY}/pulls"):
    return HTTPError(url, status, "boom", {"X-Secret": TOKEN}, None)


def _label(name):
    return {"name": name}


def _delete_label_url(name):
    return f"{API}/repos/{REPOSITORY}/issues/{PR_NUMBER}/labels/{quote(name, safe='')}"


def _labels_url():
    return f"{API}/repos/{REPOSITORY}/issues/{PR_NUMBER}/labels?per_page=100"


def _add_labels_url():
    return f"{API}/repos/{REPOSITORY}/issues/{PR_NUMBER}/labels"


# --- tokens and shared request shape -------------------------------------


@pytest.mark.parametrize("token", [None, "", "   ", "\n\t "])
def test_missing_or_blank_token_is_authorization_failure(token):
    client, opener = _client(_Response([]), token=token)

    with pytest.raises(GitHubAuthorizationError) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert str(info.value) == AUTHORIZATION_MESSAGE
    assert info.value.args == (AUTHORIZATION_MESSAGE,)
    assert opener.calls == []


def test_surrounding_token_whitespace_is_trimmed():
    client, opener = _client(_Response([]), token=f"  {TOKEN}\n")

    client.list_open_pull_requests(REPOSITORY)

    headers = {key.lower(): value for key, value in opener.calls[0]["request"].header_items()}
    assert headers["authorization"] == f"Bearer {TOKEN}"


def test_requests_carry_fixed_headers_and_timeout():
    client, opener = _client(_Response([]), timeout_seconds=7.5)

    client.list_open_pull_requests(REPOSITORY)

    (call,) = opener.calls
    assert call["url"] == (f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100")
    assert call["timeout"] == 7.5
    assert call["request"].get_method() == "GET"
    assert {key.lower(): value for key, value in call["request"].header_items()} == {
        "accept": "application/vnd.github+json",
        "authorization": f"Bearer {TOKEN}",
        "user-agent": "GitKeeper",
    }


def test_default_timeout_is_twenty_seconds():
    client, opener = _client(_Response([]))

    client.list_open_pull_requests(REPOSITORY)

    assert opener.calls[0]["timeout"] == 20.0


def test_plain_response_without_context_manager_is_supported():
    client, _ = _client(_PlainResponse([_pull(PR_NUMBER)]))

    snapshots = client.list_open_pull_requests(REPOSITORY)

    assert [snapshot.pr_number for snapshot in snapshots] == [PR_NUMBER]


# --- list pull requests --------------------------------------------------


def test_list_open_pull_requests_maps_fields_and_follows_next_links():
    next_url = f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100&page=2"
    link = f'<{next_url}>; rel="next", <{next_url}>; rel="last"'
    first_page = [
        _pull(PR_NUMBER),
        _pull(7, sha=OTHER_SHA, draft=True, author=None, head_repository=None),
    ]
    second_page = [_pull(3, state="closed")]
    client, opener = _client(
        _Response(first_page, {"Link": link}),
        _Response(second_page),
    )

    snapshots = client.list_open_pull_requests(REPOSITORY)

    assert [snapshot.pr_number for snapshot in snapshots] == [
        PR_NUMBER,
        7,
        3,
    ]
    assert [call["url"] for call in opener.calls] == [
        f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100",
        next_url,
    ]
    assert all(isinstance(snapshot, PullRequestSnapshot) for snapshot in snapshots)
    opened, forked, closed = snapshots
    assert opened.repository == REPOSITORY
    assert opened.title == "A pull request"
    assert opened.author == "SumukhaK"
    assert opened.head_repository == REPOSITORY
    assert opened.head_sha == HEAD_SHA
    assert opened.is_open is True
    assert opened.is_draft is False
    assert forked.author is None
    assert forked.head_repository is None
    assert forked.head_sha == OTHER_SHA
    assert forked.is_draft is True
    assert closed.is_open is False


def test_list_observation_time_is_captured_before_each_page_request():
    next_url = f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100&page=2"
    client, opener = _client(
        _Response(
            [_pull(PR_NUMBER), _pull(7)],
            {"Link": f'<{next_url}>; rel="next"'},
        ),
        _Response([_pull(3)]),
    )

    snapshots = client.list_open_pull_requests(REPOSITORY)

    assert snapshots[0].observed_at == snapshots[1].observed_at
    assert snapshots[0].observed_at <= opener.calls[0]["called_at"]
    assert snapshots[2].observed_at <= opener.calls[1]["called_at"]
    assert snapshots[2].observed_at >= opener.calls[0]["called_at"]


@pytest.mark.parametrize(
    "page",
    [
        {"message": "not a list"},
        [_pull(PR_NUMBER), "not an object"],
        [{"number": PR_NUMBER}],
        [_pull(PR_NUMBER, sha="not-a-sha")],
        [_pull(PR_NUMBER, state=None)],
        [_pull("42")],
    ],
)
def test_list_rejects_malformed_pages(page):
    client, _ = _client(_Response(page))

    with pytest.raises(GitHubResponseError) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert str(info.value) == RESPONSE_MESSAGE


def test_list_rejects_non_boolean_draft():
    item = _pull(PR_NUMBER)
    item["draft"] = "true"
    client, _ = _client(_Response([item]))

    with pytest.raises(GitHubResponseError):
        client.list_open_pull_requests(REPOSITORY)


# --- transport failures --------------------------------------------------


def test_list_404_is_repository_not_found():
    client, _ = _client(_http_error(404))

    with pytest.raises(RepositoryNotFound) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert type(info.value) is RepositoryNotFound
    assert info.value.repository == REPOSITORY
    assert str(info.value) == f"GitHub returned 404 for {REPOSITORY}"


def test_check_state_404_is_response_error():
    client, _ = _client(_http_error(404, url=_checks_url()))

    with pytest.raises(GitHubResponseError) as info:
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert type(info.value) is GitHubResponseError
    assert str(info.value) == RESPONSE_MESSAGE


def test_check_suite_404_is_response_error():
    client, _ = _client(
        _Response(_check_page(_check_run(REQUIRED[0], conclusion=None))),
        _http_error(
            404,
            url=f"{API}/repos/{REPOSITORY}/check-suites/{SUITE_ID}",
        ),
    )

    with pytest.raises(GitHubResponseError) as info:
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert type(info.value) is GitHubResponseError
    assert str(info.value) == RESPONSE_MESSAGE


@pytest.mark.parametrize(
    ("status", "error_type", "message"),
    [
        (401, GitHubAuthorizationError, AUTHORIZATION_MESSAGE),
        (403, GitHubAuthorizationError, AUTHORIZATION_MESSAGE),
        (429, GitHubUnavailable, UNAVAILABLE_MESSAGE),
        (500, GitHubUnavailable, UNAVAILABLE_MESSAGE),
        (503, GitHubUnavailable, UNAVAILABLE_MESSAGE),
        (400, GitHubResponseError, RESPONSE_MESSAGE),
        (422, GitHubResponseError, RESPONSE_MESSAGE),
    ],
)
def test_http_status_translation(status, error_type, message):
    client, _ = _client(_http_error(status))

    with pytest.raises(error_type) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert type(info.value) is error_type
    assert str(info.value) == message


def _forbidden(headers=None, body=b""):
    return HTTPError(f"{API}/x?access_token={TOKEN}", 403, "boom", headers or {}, io.BytesIO(body))


@pytest.mark.parametrize(
    "error",
    [
        _forbidden({"x-ratelimit-remaining": "0"}),
        _forbidden({"Retry-After": "60"}),
        _forbidden(body=b'{"message": "You have exceeded a secondary Rate Limit. leak"}'),
        _http_error(429),
    ],
    ids=["nothing-remaining", "retry-after", "body-says-so", "429"],
)
def test_a_rate_limit_is_unavailable_and_not_a_sign_in_problem(error):
    client, opener = _client(error)

    with pytest.raises(GitHubUnavailable) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert (str(info.value), info.value.cause) == (UNAVAILABLE_MESSAGE, "rate limit")
    assert info.value.__cause__ is None
    assert "leak" not in repr(vars(info.value)) and TOKEN not in repr(vars(info.value))
    assert len(opener.calls) == 1


@pytest.mark.parametrize(
    ("error", "cause"),
    [
        (_http_error(401), "HTTP 401"),
        (_http_error(403), "HTTP 403"),
        (_forbidden({"x-ratelimit-remaining": "12"}, b"Resource not accessible"), "HTTP 403"),
        (_forbidden(body=b" " * 70_000 + b"rate limit"), "HTTP 403"),
    ],
    ids=["401", "403", "403-with-requests-left", "403-text-past-the-read-limit"],
)
def test_a_refused_sign_in_keeps_its_status_as_the_cause(error, cause):
    client, _ = _client(error)

    with pytest.raises(GitHubAuthorizationError) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert (str(info.value), info.value.cause) == (AUTHORIZATION_MESSAGE, cause)


def test_an_unreadable_403_body_is_still_a_refusal():
    error = _forbidden()
    error.read = lambda size: (_ for _ in ()).throw(ConnectionResetError("reset"))
    client, _ = _client(error)

    with pytest.raises(GitHubAuthorizationError) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert info.value.cause == "HTTP 403"


@pytest.mark.parametrize("error_type", [GitHubAuthorizationError, GitHubUnavailable])
def test_an_error_takes_only_a_cause_from_the_fixed_list(error_type):
    assert (error_type().cause, error_type("rate limit").cause) == ("", "rate limit")
    with pytest.raises(ValueError) as info:
        error_type(f"token {TOKEN}")
    assert TOKEN not in str(info.value)


@pytest.mark.parametrize(
    "error",
    [
        URLError("connection refused"),
        TimeoutError("timed out"),
        ConnectionResetError("reset"),
    ],
)
def test_network_failures_are_unavailable(error):
    client, _ = _client(error)

    with pytest.raises(GitHubUnavailable) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert str(info.value) == UNAVAILABLE_MESSAGE
    assert info.value.args == (UNAVAILABLE_MESSAGE,)


@pytest.mark.parametrize(
    "body",
    [
        b"{not json",
        b"",
        b"\xff\xfe\x00",
    ],
)
def test_malformed_json_is_response_error(body):
    client, _ = _client(_Response(body))

    with pytest.raises(GitHubResponseError) as info:
        client.list_open_pull_requests(REPOSITORY)

    assert str(info.value) == RESPONSE_MESSAGE


# --- check state ---------------------------------------------------------


def test_check_state_maps_success_and_failure_for_current_head():
    client, opener = _client(
        _Response(
            _check_page(
                _check_run(REQUIRED[0], conclusion="success"),
                _check_run(REQUIRED[1], run_id=902, conclusion="failure"),
            )
        )
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, REQUIRED)

    assert [call["url"] for call in opener.calls] == [_checks_url()]
    assert state.head_sha == HEAD_SHA
    assert state.required_check_ids == REQUIRED
    assert [
        (result.check_id, result.check_run_id, result.conclusion) for result in state.results
    ] == [
        (REQUIRED[0], str(RUN_ID), CheckConclusion.success),
        (REQUIRED[1], "902", CheckConclusion.failure),
    ]


def test_missing_required_check_stays_unknown():
    client, _ = _client(_Response(_check_page(_check_run(REQUIRED[0]))))

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, REQUIRED)

    assert [result.check_id for result in state.results] == [REQUIRED[0]]


def test_duplicate_current_head_results_keep_only_the_newest():
    client, _ = _client(
        _Response(
            _check_page(
                _check_run(REQUIRED[0], run_id=901),
                _check_run(REQUIRED[0], run_id=902),
            )
        )
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert [(result.check_run_id, result.conclusion) for result in state.results] == [
        ("902", CheckConclusion.success)
    ]


def test_an_older_failure_followed_by_a_newer_pass_is_a_pass():
    client, _ = _client(
        _Response(
            _check_page(
                _check_run(REQUIRED[0], run_id=901, conclusion="failure"),
                _check_run(REQUIRED[0], run_id=903, conclusion="success"),
                _check_run(REQUIRED[0], run_id=902, conclusion="failure"),
            )
        )
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert [
        (result.check_id, result.check_run_id, result.conclusion) for result in state.results
    ] == [(REQUIRED[0], "903", CheckConclusion.success)]


@pytest.mark.parametrize(
    ("conclusion", "expected", "suite"),
    [
        ("failure", CheckConclusion.failure, None),
        (None, CheckConclusion.action_required, {"id": SUITE_ID, "conclusion": "neutral"}),
    ],
    ids=["newer-failure", "newer-run-still-going"],
)
def test_an_older_pass_does_not_hide_a_newer_run(conclusion, expected, suite):
    responses = [
        _Response(
            _check_page(
                _check_run(REQUIRED[0], run_id=901, conclusion="success"),
                _check_run(REQUIRED[0], run_id=902, conclusion=conclusion),
            )
        )
    ]
    if suite is not None:
        responses.append(_Response(suite))
    client, _ = _client(*responses)

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert [(result.check_run_id, result.conclusion) for result in state.results] == [
        ("902", expected)
    ]


def test_stale_check_evidence_is_not_success():
    client, _ = _client(
        _Response(_check_page(_check_run(REQUIRED[0], sha=OTHER_SHA, conclusion="success")))
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert state.results[0].conclusion is CheckConclusion.stale
    assert state.results[0].head_sha == OTHER_SHA


@pytest.mark.parametrize(
    "conclusion",
    ["neutral", "cancelled", "skipped", "timed_out", "action_required"],
)
def test_non_deterministic_conclusions_map_verbatim(conclusion):
    client, opener = _client(_Response(_check_page(_check_run(REQUIRED[0], conclusion=conclusion))))

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert state.results[0].conclusion is CheckConclusion(conclusion)
    assert len(opener.calls) == 1


def test_undetermined_conclusion_uses_suite_failure_and_caches_suite():
    client, opener = _client(
        _Response(
            _check_page(
                _check_run(REQUIRED[0], conclusion=None),
                _check_run(REQUIRED[1], run_id=902, conclusion=None),
            )
        ),
        _Response({"id": SUITE_ID, "conclusion": "failure"}),
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, REQUIRED)

    assert [result.conclusion for result in state.results] == [
        CheckConclusion.startup_failure,
        CheckConclusion.startup_failure,
    ]
    assert [call["url"] for call in opener.calls] == [
        _checks_url(),
        f"{API}/repos/{REPOSITORY}/check-suites/{SUITE_ID}",
    ]


def test_undetermined_conclusion_without_suite_failure_is_not_deterministic():
    client, _ = _client(
        _Response(_check_page(_check_run(REQUIRED[0], conclusion=None))),
        _Response({"id": SUITE_ID, "conclusion": "neutral"}),
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert state.results[0].conclusion is CheckConclusion.action_required


def test_undetermined_conclusion_requires_a_linked_suite():
    run = _check_run(REQUIRED[0], conclusion=None)
    del run["check_suite"]
    client, opener = _client(_Response(_check_page(run)))

    with pytest.raises(GitHubResponseError):
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))

    assert len(opener.calls) == 1


def test_check_state_follows_next_links():
    next_url = f"{API}/repos/{REPOSITORY}/commits/{HEAD_SHA}/check-runs?per_page=100&page=2"
    client, opener = _client(
        _Response(
            _check_page(_check_run(REQUIRED[0])),
            {"Link": f'<{next_url}>; rel="next"'},
        ),
        _Response(_check_page(_check_run(REQUIRED[1], run_id=902, conclusion="success"))),
    )

    state = client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, REQUIRED)

    assert [result.check_id for result in state.results] == list(REQUIRED)
    assert [call["url"] for call in opener.calls] == [_checks_url(), next_url]


@pytest.mark.parametrize(
    "page",
    [
        [],
        {"total_count": 0},
        {"check_runs": {}},
        {"check_runs": ["not an object"]},
    ],
)
def test_check_state_rejects_malformed_pages(page):
    client, _ = _client(_Response(page))

    with pytest.raises(GitHubResponseError):
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))


@pytest.mark.parametrize("run_id", [0, -1, "901", True, 1.5, None])
def test_check_state_rejects_bad_run_ids(run_id):
    client, _ = _client(_Response(_check_page(_check_run(REQUIRED[0], run_id=run_id))))

    with pytest.raises(GitHubResponseError):
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))


def test_check_state_rejects_duplicate_run_ids():
    client, _ = _client(
        _Response(
            _check_page(
                _check_run(REQUIRED[0], run_id=901),
                _check_run(REQUIRED[1], run_id=901, conclusion="failure"),
            )
        )
    )

    with pytest.raises(GitHubResponseError):
        client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, REQUIRED)


# --- error hygiene and request accounting -------------------------------


def test_response_errors_never_leak_token_url_body_or_headers():
    body = json.dumps({"message": f"leak {TOKEN}"}).encode("utf-8")
    client, _ = _client(_Response(body))

    with pytest.raises(GitHubResponseError) as info:
        client.list_open_pull_requests(REPOSITORY)

    error = info.value
    assert str(error) == RESPONSE_MESSAGE
    assert error.args == (RESPONSE_MESSAGE,)
    assert error.__cause__ is None
    representation = repr(error)
    assert TOKEN not in representation
    assert API not in representation
    assert "leak" not in representation


def test_authorization_errors_never_leak_http_details():
    client, _ = _client(
        _http_error(401, url=f"{API}/repos/{REPOSITORY}/pulls?access_token={TOKEN}")
    )

    with pytest.raises(GitHubAuthorizationError) as info:
        client.list_open_pull_requests(REPOSITORY)

    representation = repr(info.value)
    assert str(info.value) == AUTHORIZATION_MESSAGE
    assert info.value.__cause__ is None
    assert TOKEN not in representation
    assert API not in representation


def test_each_operation_issues_one_request_per_endpoint():
    list_client, list_opener = _client(_Response([]))
    list_client.list_open_pull_requests(REPOSITORY)
    assert len(list_opener.calls) == 1

    checks_client, checks_opener = _client(_Response(_check_page(_check_run(REQUIRED[0]))))
    checks_client.get_check_state(REPOSITORY, PR_NUMBER, HEAD_SHA, (REQUIRED[0],))
    assert len(checks_opener.calls) == 1


def test_failures_are_not_retried():
    client, opener = _client(_http_error(500), _Response([]))

    with pytest.raises(GitHubUnavailable):
        client.list_open_pull_requests(REPOSITORY)

    assert len(opener.calls) == 1


# --- relay reads ---------------------------------------------------------


def _pr_payload(body="Closes #61"):
    return {
        "number": PR_NUMBER,
        "title": "Relay reads",
        "body": body,
        "html_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        "state": "open",
        "merged": False,
        "draft": False,
        "head": {"sha": HEAD_SHA, "ref": "feature/relay", "repo": {"full_name": REPOSITORY}},
        "base": {"sha": BASE_SHA, "ref": "develop"},
        "user": {"login": "SumukhaK"},
        "merge_commit_sha": COMMIT_SHA,
    }


def _issue_payload(number, *, body=None):
    return {"number": number, "title": f"Task {number}", "body": body, "state": "open"}


def _replace(payload, path, value):
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return payload


_RELAY_READS = (
    ("get_pr_details", (REPOSITORY, PR_NUMBER)),
    ("get_issue", (REPOSITORY, PR_NUMBER)),
    ("get_commit_diff", (REPOSITORY, BASE_SHA, HEAD_SHA)),
    ("get_check_annotations", (REPOSITORY, RUN_ID)),
    ("task_candidates", (REPOSITORY,)),
)


def test_get_pr_details_maps_fields_and_first_closing_reference():
    client, opener = _client(_Response(_pr_payload("Fixes #7; Closes #61")))
    assert client.get_pr_details(REPOSITORY, PR_NUMBER) == PrDetails(
        PR_NUMBER,
        "Relay reads",
        "Fixes #7; Closes #61",
        f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        HEAD_SHA,
        "feature/relay",
        REPOSITORY,
        "SumukhaK",
        False,
        True,
        False,
        7,
        BASE_SHA,
        "develop",
        COMMIT_SHA,
    )
    assert opener.calls[0]["url"] == f"{API}/repos/{REPOSITORY}/pulls/{PR_NUMBER}"


def test_get_pr_details_reads_the_size():
    size = {"changed_files": 4, "additions": 133, "deletions": 9}
    client, _ = _client(_Response(_pr_payload() | size))
    pr = client.get_pr_details(REPOSITORY, PR_NUMBER)
    assert (pr.changed_files, pr.additions, pr.deletions) == (4, 133, 9)


@pytest.mark.parametrize(
    ("body", "linked"),
    [(None, None), ("No reference", None), ("resolves #61", 61), ("Closes #0", None)],
)
def test_get_pr_details_handles_null_body_and_closing_keywords(body, linked):
    client, _ = _client(_Response(_pr_payload(body)))
    assert client.get_pr_details(REPOSITORY, PR_NUMBER).linked_issue == linked


def test_get_pr_details_maps_closed_merged_state():
    payload = _replace(_replace(_pr_payload(), ("state",), "closed"), ("merged",), True)
    payload = _replace(payload, ("draft",), True)
    client, _ = _client(_Response(payload))
    details = client.get_pr_details(REPOSITORY, PR_NUMBER)
    assert (details.is_open, details.is_merged, details.is_draft) == (False, True, True)


def test_get_issue_maps_fields_and_rejects_pull_requests():
    client, opener = _client(_Response(_issue_payload(61)))
    issue = client.get_issue(REPOSITORY, 61)
    assert (issue.number, issue.title, issue.body, issue.is_open) == (61, "Task 61", "", True)
    assert opener.calls[0]["url"] == f"{API}/repos/{REPOSITORY}/issues/61"
    pull = _replace(_issue_payload(61), ("pull_request",), {"url": "pr"})
    client, _ = _client(_Response(pull))
    with pytest.raises(GitHubResponseError):
        client.get_issue(REPOSITORY, 61)


def test_get_commit_diff_compares_base_to_the_pinned_head():
    client, opener = _client(_Response(b"diff --git a/a b/a\n"))
    assert client.get_commit_diff(REPOSITORY, BASE_SHA, HEAD_SHA) == "diff --git a/a b/a\n"
    assert opener.calls[0]["url"] == f"{API}/repos/{REPOSITORY}/compare/{BASE_SHA}...{HEAD_SHA}"
    assert opener.calls[0]["request"].get_header("Accept") == "application/vnd.github.diff"


@pytest.mark.parametrize(
    ("base", "head"), [("", HEAD_SHA), (BASE_SHA, "develop"), (BASE_SHA, HEAD_SHA[:7])]
)
def test_get_commit_diff_refuses_anything_but_full_shas(base, head):
    client, opener = _client()
    with pytest.raises(GitHubResponseError):
        client.get_commit_diff(REPOSITORY, base, head)
    assert opener.calls == []


def test_get_pr_details_requires_the_base_sha():
    payload = _replace(_pr_payload(), ("base",), {"ref": "develop"})
    client, _ = _client(_Response(payload))
    with pytest.raises(GitHubResponseError):
        client.get_pr_details(REPOSITORY, PR_NUMBER)


def test_get_pr_details_allows_a_missing_merge_commit_sha():
    payload = _pr_payload()
    del payload["merge_commit_sha"]
    client, _ = _client(_Response(payload))
    assert client.get_pr_details(REPOSITORY, PR_NUMBER).merge_commit_sha == ""


def test_get_pr_details_allows_a_null_merge_commit_sha():
    payload = _replace(_pr_payload(), ("merge_commit_sha",), None)
    client, _ = _client(_Response(payload))
    assert client.get_pr_details(REPOSITORY, PR_NUMBER).merge_commit_sha == ""


@pytest.mark.parametrize("value", ["", "bad", COMMIT_SHA.upper(), 7])
def test_get_pr_details_rejects_an_invalid_merge_commit_sha(value):
    payload = _replace(_pr_payload(), ("merge_commit_sha",), value)
    client, _ = _client(_Response(payload))
    with pytest.raises(GitHubResponseError):
        client.get_pr_details(REPOSITORY, PR_NUMBER)


@pytest.mark.parametrize("size,valid", [(2 * 1024 * 1024, True), (2 * 1024 * 1024 + 1, False)])
def test_get_commit_diff_enforces_two_megabyte_limit(size, valid):
    client, _ = _client(_Response(b"a" * size))
    if valid:
        assert len(client.get_commit_diff(REPOSITORY, BASE_SHA, HEAD_SHA)) == size
    else:
        with pytest.raises(GitHubResponseError):
            client.get_commit_diff(REPOSITORY, BASE_SHA, HEAD_SHA)


def test_get_commit_diff_rejects_invalid_utf8():
    client, _ = _client(_Response(b"\xff"))
    with pytest.raises(GitHubResponseError):
        client.get_commit_diff(REPOSITORY, BASE_SHA, HEAD_SHA)


def test_get_check_annotations_formats_and_caps_at_fifty():
    payload = [
        {"path": f"src/{i}.py", "start_line": i + 1, "message": f"failure {i}"} for i in range(55)
    ]
    client, opener = _client(_Response(payload))
    annotations = client.get_check_annotations(REPOSITORY, RUN_ID)
    assert len(annotations) == 50
    assert annotations[0] == "src/0.py:1 failure 0"
    assert annotations[-1] == "src/49.py:50 failure 49"
    assert opener.calls[0]["url"] == (
        f"{API}/repos/{REPOSITORY}/check-runs/{RUN_ID}/annotations?per_page=50"
    )


def test_task_candidates_skips_all_issues_linked_by_open_prs():
    pull = _replace(_issue_payload(61), ("pull_request",), {"url": "pr"})
    client, opener = _client(
        _Response([_issue_payload(60), pull, _issue_payload(62)]),
        _Response([{"number": PR_NUMBER, "body": "Closes #60\nFixes #61"}]),
        _Response([]),
    )
    assert client.task_candidates(REPOSITORY)[0].number == 62
    assert [call["url"] for call in opener.calls] == [
        f"{API}/repos/{REPOSITORY}/issues?state=open&labels=task&sort=created&direction=asc",
        f"{API}/repos/{REPOSITORY}/pulls?state=open&per_page=100",
        f"{API}/repos/{REPOSITORY}/pulls?state=closed&sort=updated&direction=desc&per_page=100",
    ]


def test_task_candidates_skips_tasks_already_merged_into_develop():
    client, _ = _client(
        _Response([_issue_payload(60), _issue_payload(61), _issue_payload(62)]),
        _Response([]),
        _Response(
            [
                {"number": 70, "merged_at": "2026-12-10T10:00:00Z", "body": "Closes #60"},
                {"number": 71, "merged_at": None, "body": "Closes #61"},
                {"number": 72, "merged_at": "2026-12-10T11:00:00Z", "body": None},
            ]
        ),
    )
    assert client.task_candidates(REPOSITORY)[0].number == 61


def test_task_candidates_are_empty_when_every_task_has_shipped():
    client, opener = _client(
        _Response([_issue_payload(60)]),
        _Response([]),
        _Response([{"number": 70, "merged_at": "2026-12-10T10:00:00Z", "body": "Fixes #60"}]),
    )
    assert client.task_candidates(REPOSITORY) == []
    assert len(opener.calls) == 3


@pytest.mark.parametrize("closed", [{}, [[]]])
def test_task_candidates_rejects_unexpected_closed_pull_shapes(closed):
    client, _ = _client(_Response([_issue_payload(60)]), _Response([]), _Response(closed))
    with pytest.raises(GitHubResponseError):
        client.task_candidates(REPOSITORY)


def test_create_pull_request_posts_the_branch_and_returns_the_url():
    client, opener = _client(_Response({"html_url": "https://github.com/x/pull/400"}))

    url = client.create_pull_request(
        REPOSITORY, title="t", body="b", head="feature/x", base="develop"
    )

    assert url == "https://github.com/x/pull/400"
    assert opener.calls[0]["url"].endswith("/pulls")
    assert opener.calls[0]["request"].get_method() == "POST"


def test_blocked_by_issue_numbers_keeps_only_open_blockers():
    blocked = [
        _issue_payload(300),
        _replace(_issue_payload(302), ("state",), "closed"),
        _issue_payload(305),
    ]
    client, opener = _client(_Response(blocked))

    assert client.blocked_by_issue_numbers(REPOSITORY, 306) == (300, 305)
    assert opener.calls[0]["url"] == (
        f"{API}/repos/{REPOSITORY}/issues/306/dependencies/blocked_by?per_page=100"
    )


def test_task_candidates_are_empty_when_tasks_are_empty_or_all_linked():
    client, _ = _client(_Response([]))
    assert client.task_candidates(REPOSITORY) == []
    client, _ = _client(
        _Response([_issue_payload(61)]),
        _Response([{"number": PR_NUMBER, "body": "Resolves #61"}]),
    )
    assert client.task_candidates(REPOSITORY) == []


def test_task_candidates_follows_pagination_for_tasks_and_open_prs():
    task_page = f"{API}/repos/{REPOSITORY}/issues?state=open&page=2"
    pr_page = f"{API}/repos/{REPOSITORY}/pulls?state=open&page=2"
    client, opener = _client(
        _Response([], {"Link": f'<{task_page}>; rel="next"'}),
        _Response([_issue_payload(61)]),
        _Response([{"number": PR_NUMBER, "body": None}], {"Link": f'<{pr_page}>; rel="next"'}),
        _Response([{"number": 43, "body": "Closes #61"}]),
    )
    assert client.task_candidates(REPOSITORY) == []
    assert len(opener.calls) == 4


def _file_payload(text, *, encoding="base64"):
    return {
        "type": "file",
        "encoding": encoding,
        "content": base64.b64encode(text).decode("ascii"),
    }


@pytest.mark.parametrize(
    ("path", "quoted"),
    [("tests/test_package_data.py", "tests/test_package_data.py"), ("src/a b.py", "src/a%20b.py")],
)
def test_read_file_at_reads_the_whole_file_at_the_pinned_head(path, quoted):
    client, opener = _client(_Response(_file_payload(b"import tomllib\n")))

    assert client.read_file_at(REPOSITORY, path, HEAD_SHA) == "import tomllib\n"
    assert opener.calls[0]["url"] == (f"{API}/repos/{REPOSITORY}/contents/{quoted}?ref={HEAD_SHA}")


@pytest.mark.parametrize(
    "result",
    [
        _http_error(404),
        _Response({"type": "file", "encoding": "none", "content": ""}),
        _Response(_file_payload(b"\xff\xfe\x00")),
        _Response(b"not json"),
        _Response({"type": "dir", "encoding": "base64", "content": ""}),
    ],
    ids=["not-found", "no-content", "not-text", "unreadable", "not-a-file"],
)
def test_read_file_at_returns_none_when_github_cannot_give_the_text(result):
    client, _ = _client(result)
    assert client.read_file_at(REPOSITORY, "a.py", HEAD_SHA) is None


@pytest.mark.parametrize(
    ("result", "error"),
    [(_http_error(401), GitHubAuthorizationError), (_http_error(503), GitHubUnavailable)],
)
def test_read_file_at_lets_sign_in_and_connection_failures_stop_the_review(result, error):
    client, _ = _client(result)
    with pytest.raises(error):
        client.read_file_at(REPOSITORY, "a.py", HEAD_SHA)


@pytest.mark.parametrize(
    ("method", "payload"),
    [
        ("get_pr_details", []),
        ("get_pr_details", _replace(_pr_payload(), ("number",), 0)),
        ("get_pr_details", _replace(_pr_payload(), ("head", "sha"), "bad")),
        ("get_pr_details", _replace(_pr_payload(), ("user", "login"), 7)),
        ("get_issue", []),
        ("get_issue", _replace(_issue_payload(61), ("state",), "unknown")),
        ("get_issue", _replace(_issue_payload(61), ("body",), 1)),
        ("get_check_annotations", {}),
        ("get_check_annotations", [{"path": "a", "start_line": 0, "message": "bad"}]),
        ("task_candidates", {}),
        ("task_candidates", ([_issue_payload(61)], [{}])),
    ],
)
def test_relay_reads_reject_unexpected_shapes(method, payload):
    args = (
        (REPOSITORY, RUN_ID)
        if method == "get_check_annotations"
        else (REPOSITORY,)
        if method == "task_candidates"
        else (REPOSITORY, 61)
    )
    responses = payload if isinstance(payload, tuple) else (payload,)
    client, _ = _client(*(_Response(p) for p in responses))
    with pytest.raises(GitHubResponseError):
        getattr(client, method)(*args)


@pytest.mark.parametrize(
    ("method", "args"),
    [entry for entry in _RELAY_READS if entry[0] != "get_commit_diff"],
)
def test_relay_reads_reject_malformed_json(method, args):
    client, _ = _client(_Response(b"not json"))
    with pytest.raises(GitHubResponseError):
        getattr(client, method)(*args)


@pytest.mark.parametrize(
    ("method", "args", "error"),
    [
        (*_RELAY_READS[0], PullRequestNotFound),
        (*_RELAY_READS[1], GitHubResponseError),
        (*_RELAY_READS[2], PullRequestNotFound),
        (*_RELAY_READS[3], GitHubResponseError),
        (*_RELAY_READS[4], GitHubResponseError),
    ],
)
def test_relay_reads_map_404_errors_without_retries(method, args, error):
    client, opener = _client(_http_error(404))
    with pytest.raises(error):
        getattr(client, method)(*args)
    assert len(opener.calls) == 1


# R9 relay writes.
def test_post_pr_comment_sends_exact_request_and_returns_url():
    body = "VERDICT: APPROVE\nChecks are green."
    client, opener = _client(_Response({"html_url": COMMENT_URL}))

    assert client.post_pr_comment(REPOSITORY, PR_NUMBER, body) == COMMENT_URL

    assert len(opener.calls) == 1
    call = opener.calls[0]
    assert call["request"].get_method() == "POST"
    assert call["url"] == f"{API}/repos/{REPOSITORY}/issues/{PR_NUMBER}/comments"
    assert call["request"].data == (b'{"body":"VERDICT: APPROVE\\nChecks are green."}')
    assert {key.lower(): value for key, value in call["request"].header_items()} == {
        "accept": "application/vnd.github+json",
        "authorization": f"Bearer {TOKEN}",
        "content-type": "application/json",
        "user-agent": "GitKeeper",
    }


@pytest.mark.parametrize(
    "body", ["", "a" * 60_001, None, 7], ids=["empty", "too_long", "none", "number"]
)
def test_post_pr_comment_rejects_invalid_bodies_without_request(body):
    client, opener = _client()
    with pytest.raises(ValueError):
        client.post_pr_comment(REPOSITORY, PR_NUMBER, body)
    assert opener.calls == []


def test_post_pr_comment_accepts_maximum_length():
    body = "a" * 60_000
    client, opener = _client(_Response({"html_url": COMMENT_URL}))
    assert client.post_pr_comment(REPOSITORY, PR_NUMBER, body) == COMMENT_URL
    assert json.loads(opener.calls[0]["request"].data) == {"body": body}


@pytest.mark.parametrize("payload", [[], {}, {"html_url": ""}, {"html_url": 7}])
def test_post_pr_comment_rejects_unexpected_response_shapes(payload):
    client, _ = _client(_Response(payload))
    with pytest.raises(GitHubResponseError):
        client.post_pr_comment(REPOSITORY, PR_NUMBER, "VERDICT: APPROVE")


def test_post_issue_comment_sends_exact_request_and_returns_url():
    body = "Closed by PR #542"
    client, opener = _client(_Response({"html_url": COMMENT_URL}))
    assert client.post_issue_comment(REPOSITORY, 548, body) == COMMENT_URL
    assert len(opener.calls) == 1
    call = opener.calls[0]
    assert call["request"].get_method() == "POST"
    assert call["url"] == f"{API}/repos/{REPOSITORY}/issues/548/comments"
    assert json.loads(call["request"].data) == {"body": body}


def test_close_issue_sends_exact_request():
    client, opener = _client(_Response({"number": 548, "state": "closed"}))
    client.close_issue(REPOSITORY, 548)
    assert len(opener.calls) == 1
    call = opener.calls[0]
    assert call["request"].get_method() == "PATCH"
    assert call["url"] == f"{API}/repos/{REPOSITORY}/issues/548"
    assert json.loads(call["request"].data) == {"state": "closed"}


@pytest.mark.parametrize("number", [0, -1, True, "548"])
def test_close_issue_rejects_invalid_numbers_without_request(number):
    client, opener = _client()
    with pytest.raises(GitHubResponseError):
        client.close_issue(REPOSITORY, number)
    assert opener.calls == []


def test_merge_pull_request_sends_exact_request_and_returns_commit_sha():
    merge_sha = "b" * 40
    client, opener = _client(_Response({"sha": merge_sha}))

    assert (
        client.merge_pull_request(
            REPOSITORY,
            PR_NUMBER,
            expected_head_sha=HEAD_SHA,
        )
        == merge_sha
    )

    assert len(opener.calls) == 1
    call = opener.calls[0]
    assert call["request"].get_method() == "PUT"
    assert call["url"] == f"{API}/repos/{REPOSITORY}/pulls/{PR_NUMBER}/merge"
    assert call["request"].data == (
        b'{"merge_method":"squash","sha":"a153271a18241b3cf5b9d5ed7025916c6b11e9f8"}'
    )
    assert {key.lower(): value for key, value in call["request"].header_items()} == {
        "accept": "application/vnd.github+json",
        "authorization": f"Bearer {TOKEN}",
        "content-type": "application/json",
        "user-agent": "GitKeeper",
    }


@pytest.mark.parametrize("status", [405, 409])
def test_merge_pull_request_maps_refusal_without_retry(status):
    client, opener = _client(_http_error(status), _Response({"sha": "b" * 40}))

    with pytest.raises(MergeRefused) as caught:
        client.merge_pull_request(REPOSITORY, PR_NUMBER, expected_head_sha=HEAD_SHA)

    error = caught.value
    assert error.category is ErrorCategory.merge_refused
    assert str(error) == MERGE_REFUSED_MESSAGE
    assert len(opener.calls) == 1


@pytest.mark.parametrize("payload", [[], {}, {"sha": ""}, {"sha": 7}])
def test_merge_pull_request_rejects_unexpected_response_shapes(payload):
    client, _ = _client(_Response(payload))
    with pytest.raises(GitHubResponseError):
        client.merge_pull_request(REPOSITORY, PR_NUMBER, expected_head_sha=HEAD_SHA)


@pytest.mark.parametrize("body", [b"not json", b'{"sha":7}', b'{"sha":"bad"}'])
def test_merge_pull_request_rejects_invalid_merge_sha_responses(body):
    client, opener = _client(_Response(body))
    with pytest.raises(GitHubResponseError):
        client.merge_pull_request(REPOSITORY, PR_NUMBER, expected_head_sha=HEAD_SHA)
    assert len(opener.calls) == 1


@pytest.mark.parametrize("head_sha", ["", "bad", HEAD_SHA.upper()])
def test_merge_pull_request_rejects_invalid_expected_head_without_request(head_sha):
    client, opener = _client()
    with pytest.raises(GitHubResponseError):
        client.merge_pull_request(REPOSITORY, PR_NUMBER, expected_head_sha=head_sha)
    assert opener.calls == []


def test_post_commit_status_writes_the_status_on_the_given_sha():
    client, opener = _client(_Response({"id": 1}))

    client.post_commit_status(
        REPOSITORY,
        HEAD_SHA,
        state="success",
        description="Approved",
        target_url=COMMENT_URL,
        context="gitkeeper/review",
    )

    request = opener.calls[0]["request"]
    assert opener.calls[0]["url"] == f"{API}/repos/{REPOSITORY}/statuses/{HEAD_SHA}"
    assert request.get_method() == "POST"
    assert json.loads(request.data) == {
        "state": "success",
        "description": "Approved",
        "target_url": COMMENT_URL,
        "context": "gitkeeper/review",
    }


@pytest.mark.parametrize(
    "sha, state, description, target_url",
    [
        ("not-a-sha", "success", "Approved", COMMENT_URL),
        (HEAD_SHA, "approved", "Approved", COMMENT_URL),
        (HEAD_SHA, "success", "x" * 141, COMMENT_URL),
        (HEAD_SHA, "success", "Approved", "http://github.com/x"),
    ],
)
def test_post_commit_status_rejects_invalid_values_before_any_request(
    sha, state, description, target_url
):
    client, opener = _client()

    with pytest.raises(ValueError):
        client.post_commit_status(
            REPOSITORY,
            sha,
            state=state,
            description=description,
            target_url=target_url,
            context="gitkeeper/review",
        )

    assert opener.calls == []


_LOG_URL = f"{API}/repos/{REPOSITORY}/actions/jobs/{RUN_ID}/logs"
_SIGNED_URL = "https://results.blob.core.windows.net/logs/job.txt?sig=abc"


def _redirect(location):
    return HTTPError(_LOG_URL, 302, "Found", {"Location": location}, None)


def _log_client(first, *downloads):
    redirects = _Opener(first)
    downloader = _Opener(*downloads)
    client = GitHubRestClient(API, lambda: TOKEN, opener=downloader, redirect_opener=redirects)
    return client, redirects, downloader


def test_get_job_log_follows_the_redirect_without_the_token():
    client, redirects, downloader = _log_client(
        _redirect(_SIGNED_URL), _Response(b"line 1\nline 2\n")
    )

    assert client.get_job_log(REPOSITORY, RUN_ID) == "line 1\nline 2\n"
    assert redirects.calls[0]["url"] == _LOG_URL
    assert redirects.calls[0]["request"].get_header("Authorization") == f"Bearer {TOKEN}"
    assert downloader.calls[0]["url"] == _SIGNED_URL
    assert downloader.calls[0]["request"].get_header("Authorization") is None


def test_get_job_log_keeps_only_the_tail_of_a_large_log():
    body = b"x" * 3_000_000 + b"\nthe end\n"
    client, _, _ = _log_client(_redirect(_SIGNED_URL), _Response(body))

    log = client.get_job_log(REPOSITORY, RUN_ID)

    assert len(log.encode()) <= 1_048_576
    assert log.endswith("the end\n")


@pytest.mark.parametrize("status", [404, 410])
def test_a_check_without_a_job_log_has_an_empty_log(status):
    client, _, downloader = _log_client(_http_error(status, url=_LOG_URL))

    assert client.get_job_log(REPOSITORY, RUN_ID) == ""
    assert downloader.calls == []


def test_a_redirect_off_https_is_refused_before_download():
    client, _, downloader = _log_client(_redirect("http://results.example/job.txt"))

    with pytest.raises(GitHubResponseError):
        client.get_job_log(REPOSITORY, RUN_ID)
    assert downloader.calls == []


def test_workflow_run_of_job_reads_the_run_and_whether_it_finished():
    client, opener = _client(
        _Response({"id": 11, "run_id": 4872}), _Response({"id": 4872, "status": "in_progress"})
    )

    assert client.workflow_run_of_job(REPOSITORY, 11) == (4872, False)

    assert [call["url"] for call in opener.calls] == [
        f"{API}/repos/{REPOSITORY}/actions/jobs/11",
        f"{API}/repos/{REPOSITORY}/actions/runs/4872",
    ]


def test_a_completed_run_is_reported_finished():
    client, _ = _client(_Response({"run_id": 7}), _Response({"status": "completed"}))
    assert client.workflow_run_of_job(REPOSITORY, 11) == (7, True)


def test_rerun_failed_jobs_posts_once_for_the_run():
    client, opener = _client(_Response({}))

    client.rerun_failed_jobs(REPOSITORY, 4872)

    request = opener.calls[0]["request"]
    assert opener.calls[0]["url"] == f"{API}/repos/{REPOSITORY}/actions/runs/4872/rerun-failed-jobs"
    assert request.get_method() == "POST"


@pytest.mark.parametrize("run_id", [0, -1, "12", True])
def test_rerun_failed_jobs_rejects_a_bad_run_id_without_request(run_id):
    client, opener = _client()
    with pytest.raises(ValueError):
        client.rerun_failed_jobs(REPOSITORY, run_id)
    assert opener.calls == []
