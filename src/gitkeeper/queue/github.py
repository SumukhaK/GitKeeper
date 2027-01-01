"""GitHub control-plane REST adapter.

Every public operation issues the minimum HTTP requests the endpoint requires
and raises only the fixed queue error categories. JSON reads are conditional:
the client remembers each answer's ETag, and a 304 (free against GitHub's rate
limit) replays the remembered answer. Backoff belongs to the
poller, so nothing is retried or logged here, and no response detail, URL, or
credential ever reaches an error message. Relay writes validate their inputs
and response shapes at the boundary.
"""

from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
from typing import Any, NoReturn
from urllib.error import HTTPError, URLError
from urllib.request import Request

from gitkeeper.queue.checks import (
    CheckConclusion,
    CheckResult,
    CheckState,
    PullRequestSnapshot,
)
from gitkeeper.queue.errors import (
    GitHubAuthorizationError,
    GitHubResponseError,
    GitHubUnavailable,
    MergeRefused,
    PullRequestNotFound,
    RepositoryNotFound,
)
from gitkeeper.relay.github_reads import GitHubReads
from gitkeeper.relay.http import https_open, https_open_no_redirect

_ACCEPT = "application/vnd.github+json"
_USER_AGENT = "GitKeeper"
_REMEMBERED_LIMIT = 256
_SHA_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_MAX_LOG_BYTES = 1_048_576
_LOG_CHUNK = 65_536
_MAX_ERROR_BYTES = 65_536
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_STATUS_STATES = frozenset({"pending", "success", "failure", "error"})
_CONCLUSIONS = {
    "success": CheckConclusion.success,
    "failure": CheckConclusion.failure,
    "neutral": CheckConclusion.neutral,
    "cancelled": CheckConclusion.cancelled,
    "skipped": CheckConclusion.skipped,
    "timed_out": CheckConclusion.timed_out,
    "action_required": CheckConclusion.action_required,
}


@dataclass(frozen=True)
class _Remembered:
    etag: str
    body: object
    headers: object


class _NotModified(Exception):
    pass


@dataclass(frozen=True)
class _CheckRun:
    run_id: int
    name: str
    head_sha: str
    conclusion: str | None
    suite_id: int | None


class GitHubRestClient(GitHubReads):
    """GitHub REST reads, queue-label writes, and relay writes."""

    def __init__(
        self,
        api_url: str,
        token_provider: Callable[[], str],
        opener: Callable[..., object] = https_open,
        timeout_seconds: float = 20.0,
        redirect_opener: Callable[..., object] = https_open_no_redirect,
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._token_provider = token_provider
        self._opener = opener
        self._redirect_opener = redirect_opener
        self._timeout_seconds = timeout_seconds
        self._remembered: OrderedDict[str, _Remembered] = OrderedDict()
        self._remembered_lock = threading.Lock()

    def _repository_url(self, repository: str) -> str:
        _repository_parts(repository)
        return f"{self._api_url}/repos/{repository}"

    def _collection(self, url: str) -> list[object]:
        visited: set[str] = set()
        entries: list[object] = []
        while url is not None:
            _guard_page(url, visited)
            payload, headers = self._get(url)
            if not isinstance(payload, list):
                raise GitHubResponseError()
            entries.extend(payload)
            url = _next_link(_header(headers, "Link"))
        return entries

    def list_open_pull_requests(self, repository: str) -> list[PullRequestSnapshot]:
        owner, name = _repository_parts(repository)
        url: str | None = f"{self._api_url}/repos/{owner}/{name}/pulls?state=open&per_page=100"
        visited: set[str] = set()
        snapshots: list[PullRequestSnapshot] = []
        while url is not None:
            _guard_page(url, visited)
            observed_at = _now()
            payload, headers = self._get(url, repository=repository)
            if not isinstance(payload, list):
                raise GitHubResponseError()
            for item in payload:
                snapshots.append(_snapshot(item, repository, observed_at))
            url = _next_link(_header(headers, "Link"))
        return snapshots

    def _check_runs(self, owner: str, name: str, sha: str) -> list[_CheckRun]:
        url: str | None = (
            f"{self._api_url}/repos/{owner}/{name}/commits/{sha}/check-runs?per_page=100"
        )
        visited: set[str] = set()
        runs: list[_CheckRun] = []
        while url is not None:
            _guard_page(url, visited)
            payload, headers = self._get(url)
            if not isinstance(payload, Mapping):
                raise GitHubResponseError()
            page_runs = payload.get("check_runs")
            if not isinstance(page_runs, list):
                raise GitHubResponseError()
            runs.extend(_check_run(item) for item in page_runs)
            url = _next_link(_header(headers, "Link"))
        if len({run.run_id for run in runs}) != len(runs):
            raise GitHubResponseError()
        return runs

    def get_check_state(
        self,
        repository: str,
        pr_number: int,
        head_sha: str,
        required_check_ids: tuple[str, ...],
    ) -> CheckState:
        owner, name = _repository_parts(repository)
        _pr_number(pr_number)
        sha = _requested_sha(head_sha)
        required = _required_check_ids(required_check_ids)
        runs = self._check_runs(owner, name, sha)
        newest: dict[str, _CheckRun] = {}
        for run in runs:
            if run.name in required and (
                run.name not in newest or run.run_id > newest[run.name].run_id
            ):
                newest[run.name] = run
        suites: dict[int, str | None] = {}
        results: list[CheckResult] = []
        for run in newest.values():
            if run.head_sha != sha:
                conclusion = CheckConclusion.stale
            else:
                conclusion = _CONCLUSIONS.get(run.conclusion)
                if conclusion is None:
                    conclusion = self._undetermined_conclusion(owner, name, run, suites)
            try:
                results.append(
                    CheckResult(
                        check_id=run.name,
                        check_run_id=str(run.run_id),
                        head_sha=run.head_sha,
                        conclusion=conclusion,
                    )
                )
            except (TypeError, ValueError):
                raise GitHubResponseError() from None
        try:
            return CheckState(
                head_sha=sha,
                required_check_ids=required_check_ids,
                results=tuple(results),
            )
        except (TypeError, ValueError):
            raise GitHubResponseError() from None

    def post_pr_comment(self, repository: str, pr_number: int, body: str) -> str:
        return self.post_issue_comment(repository, pr_number, body)

    def post_issue_comment(self, repository: str, number: int, body: str) -> str:
        if not isinstance(body, str) or not 1 <= len(body) <= 60_000:
            raise ValueError("A comment body must contain 1 to 60,000 characters.")
        raw, _ = self._write(
            f"{self._repository_url(repository)}/issues/{_pr_number(number)}/comments",
            method="POST",
            payload={"body": body},
        )
        return _response_string(_decode_json(raw), "html_url")

    def close_issue(self, repository: str, number: int) -> None:
        self._write(
            f"{self._repository_url(repository)}/issues/{_pr_number(number)}",
            method="PATCH",
            payload={"state": "closed"},
        )

    def get_job_log(self, repository: str, job_id: int) -> str:
        """The tail of a GitHub Actions job log; empty when the check has no job log."""
        response = self._stored(
            f"{self._repository_url(repository)}/actions/jobs/{_pr_number(job_id)}/logs"
        )
        return "" if response is None else _read_tail(response).decode("utf-8", errors="replace")

    def find_artifact(self, repository: str, head_sha: str, name: str) -> int | None:
        """The newest artifact of this name that an Actions run of exactly this commit made."""
        sha = _requested_sha(head_sha)
        base = f"{self._repository_url(repository)}/actions"
        runs, _ = self._get(f"{base}/runs?head_sha={sha}&per_page=100")
        found = []
        for run in _entries(runs, "workflow_runs"):
            if run.get("head_sha") == sha:
                url = f"{base}/runs/{_pr_number(run.get('id'))}/artifacts?name={name}"
                made = _entries(self._get(url)[0], "artifacts")
                found += [_pr_number(item.get("id")) for item in made if item.get("name") == name]
        return max(found, default=None)

    def download_artifact(self, repository: str, artifact_id: int, max_bytes: int) -> bytes:
        """The artifact's zip; an error when it is gone or larger than max_bytes."""
        url = f"{self._repository_url(repository)}/actions/artifacts/{_pr_number(artifact_id)}/zip"
        response = self._stored(url)
        if response is None:
            raise GitHubResponseError()
        try:
            with response as stream:
                data = stream.read(max_bytes + 1)
        except (OSError, HTTPException):
            raise GitHubUnavailable() from None
        if len(data) > max_bytes:
            raise GitHubResponseError()
        return data

    def _stored(self, url: str) -> Any:
        """The open answer of a file GitHub keeps elsewhere; None when it has none.

        GitHub redirects to a signed storage URL on another host. The redirect is
        followed by hand, without the Authorization header, so the token stays on GitHub.
        """
        request = Request(url, headers=self._headers(), method="GET")
        try:
            response = self._redirect_opener(request, timeout=self._timeout_seconds)
        except HTTPError as error:
            code = getattr(error, "code", None)
            if code in (404, 410):
                return None
            if code not in _REDIRECTS:
                self._raise_http_error(error, False)
            location = _header(getattr(error, "headers", None), "Location")
            if not location or not location.startswith("https://"):
                raise GitHubResponseError() from None
            download = Request(location, headers={"User-Agent": _USER_AGENT}, method="GET")
            try:
                response = self._opener(download, timeout=self._timeout_seconds)
            except HTTPError:
                raise GitHubResponseError() from None
            except (URLError, TimeoutError, ConnectionError):
                raise GitHubUnavailable() from None
        except (URLError, TimeoutError, ConnectionError):
            raise GitHubUnavailable() from None
        return response

    def post_commit_status(
        self,
        repository: str,
        sha: str,
        *,
        state: str,
        description: str,
        target_url: str,
        context: str,
    ) -> None:
        if not isinstance(sha, str) or _SHA_PATTERN.fullmatch(sha) is None:
            raise ValueError("A commit status needs a full commit SHA.")
        if state not in _STATUS_STATES:
            raise ValueError("A commit status state must be pending, success, failure or error.")
        if not isinstance(description, str) or not 1 <= len(description) <= 140:
            raise ValueError("A commit status description must contain 1 to 140 characters.")
        if not isinstance(target_url, str) or not target_url.startswith("https://"):
            raise ValueError("A commit status link must be an https URL.")
        if not isinstance(context, str) or not 1 <= len(context) <= 255:
            raise ValueError("A commit status context must contain 1 to 255 characters.")
        self._write(
            f"{self._repository_url(repository)}/statuses/{sha}",
            method="POST",
            payload={
                "state": state,
                "description": description,
                "target_url": target_url,
                "context": context,
            },
        )

    def workflow_run_of_job(self, repository: str, job_id: int) -> tuple[int, bool]:
        """The Actions run a job (check run) belongs to, and whether every job in it finished."""
        base = self._repository_url(repository)
        job, _ = self._get(f"{base}/actions/jobs/{_pr_number(job_id)}")
        run_id = job.get("run_id") if isinstance(job, Mapping) else None
        if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id <= 0:
            raise GitHubResponseError()
        run, _ = self._get(f"{base}/actions/runs/{run_id}")
        if not isinstance(run, Mapping) or not isinstance(run.get("status"), str):
            raise GitHubResponseError()
        return run_id, run["status"] == "completed"

    def rerun_failed_jobs(self, repository: str, run_id: int) -> None:
        """Re-run the failed and cancelled jobs of one finished Actions run, in one call."""
        if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id <= 0:
            raise ValueError("A run id must be a positive integer.")
        url = f"{self._repository_url(repository)}/actions/runs/{run_id}/rerun-failed-jobs"
        self._write(url, method="POST")

    def create_pull_request(
        self, repository: str, *, title: str, body: str, head: str, base: str
    ) -> str:
        for value, limit in ((title, 256), (body, 60_000), (head, 250), (base, 250)):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError("A pull request field is empty or too long.")
        raw, _ = self._write(
            f"{self._repository_url(repository)}/pulls",
            method="POST",
            payload={"title": title, "body": body, "head": head, "base": base},
        )
        return _response_string(_decode_json(raw), "html_url")

    def merge_pull_request(self, repository: str, pr_number: int, *, expected_head_sha: str) -> str:
        number = _pr_number(pr_number)
        head_sha = _requested_sha(expected_head_sha)
        raw, _ = self._write(
            f"{self._repository_url(repository)}/pulls/{number}/merge",
            method="PUT",
            payload={"merge_method": "squash", "sha": head_sha},
            merge_refused=True,
        )
        return _requested_sha(_response_string(_decode_json(raw), "sha"))

    def _get(
        self,
        url: str,
        *,
        not_found_is_missing: bool = False,
        repository: str | None = None,
    ) -> tuple[object, object]:
        with self._remembered_lock:
            remembered = self._remembered.get(url)
        try:
            body, headers = self._request(
                url,
                method="GET",
                not_found_is_missing=not_found_is_missing,
                repository=repository,
                if_none_match=remembered.etag if remembered else None,
            )
        except _NotModified:
            body, headers = remembered.body, remembered.headers
            with self._remembered_lock:
                if url in self._remembered:
                    self._remembered.move_to_end(url)
        else:
            self._remember(url, body, headers)
        return _decode_json(body), headers

    def _remember(self, url: str, body: object, headers: object) -> None:
        etag = _header(headers, "ETag")
        with self._remembered_lock:
            self._remembered.pop(url, None)
            if etag:
                self._remembered[url] = _Remembered(etag, body, headers)
            while len(self._remembered) > _REMEMBERED_LIMIT:
                self._remembered.popitem(last=False)

    def _write(
        self,
        url: str,
        *,
        method: str,
        payload: object | None = None,
        merge_refused: bool = False,
    ) -> tuple[object, object]:
        body = None
        if payload is not None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return self._request(url, method=method, body=body, merge_refused=merge_refused)

    def _request(
        self,
        url: str,
        *,
        method: str,
        body: bytes | None = None,
        not_found_is_missing: bool = False,
        repository: str | None = None,
        accept: str | None = None,
        merge_refused: bool = False,
        if_none_match: str | None = None,
    ) -> tuple[object, object]:
        headers = self._headers()
        if accept is not None:
            headers["Accept"] = accept
        if if_none_match is not None:
            headers["If-None-Match"] = if_none_match
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(url, data=body, headers=headers, method=method)
        try:
            response = self._opener(request, timeout=self._timeout_seconds)
        except HTTPError as error:
            if if_none_match is not None and getattr(error, "code", None) == 304:
                raise _NotModified() from None
            self._raise_http_error(error, not_found_is_missing, merge_refused, repository)
        except (URLError, TimeoutError, ConnectionError):
            raise GitHubUnavailable() from None
        return _read_body(response), getattr(response, "headers", None)

    def _headers(self) -> dict[str, str]:
        token = self._token_provider()
        if not isinstance(token, str) or not token.strip():
            raise GitHubAuthorizationError("no token")
        token = token.strip()
        if any(character.isspace() for character in token):
            raise GitHubAuthorizationError()
        return {
            "Accept": _ACCEPT,
            "Authorization": f"Bearer {token}",
            "User-Agent": _USER_AGENT,
        }

    def _raise_http_error(
        self,
        error: HTTPError,
        not_found_is_missing: bool,
        merge_refused: bool = False,
        repository: str | None = None,
    ) -> NoReturn:
        code = getattr(error, "code", None)
        if code == 429 or (code == 403 and _is_rate_limit(error)):
            raise GitHubUnavailable("rate limit") from None
        if code in (401, 403):
            raise GitHubAuthorizationError(f"HTTP {code}") from None
        if code == 404:
            if repository is not None:
                raise RepositoryNotFound(repository) from None
            if not_found_is_missing:
                raise PullRequestNotFound() from None
            raise GitHubResponseError() from None
        if merge_refused and code in (405, 409):
            raise MergeRefused() from None
        if isinstance(code, int) and 500 <= code <= 599:
            raise GitHubUnavailable() from None
        raise GitHubResponseError() from None

    def _undetermined_conclusion(
        self,
        owner: str,
        name: str,
        run: _CheckRun,
        suites: dict[int, str | None],
    ) -> CheckConclusion:
        if run.suite_id is None:
            raise GitHubResponseError()
        if run.suite_id not in suites:
            payload, _ = self._get(
                f"{self._api_url}/repos/{owner}/{name}/check-suites/{run.suite_id}"
            )
            if not isinstance(payload, Mapping):
                raise GitHubResponseError()
            conclusion = payload.get("conclusion")
            if conclusion is not None and not isinstance(conclusion, str):
                raise GitHubResponseError()
            suites[run.suite_id] = conclusion
        if suites[run.suite_id] == "failure":
            return CheckConclusion.startup_failure
        # ``CheckConclusion`` has no ``blocked`` member; ``action_required`` is
        # the conservative non-deterministic evidence value: neither passed nor failed.
        return CheckConclusion.action_required


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _guard_page(url: str, visited: set[str]) -> None:
    if url in visited:
        raise GitHubResponseError()
    visited.add(url)


def _header(headers: object, name: str) -> str | None:
    if headers is None:
        return None
    getter = getattr(headers, "get", None)
    if callable(getter):
        value = getter(name)
        if isinstance(value, str):
            return value
    items = getattr(headers, "items", None)
    if callable(items):
        for key, value in items():
            if isinstance(key, str) and key.lower() == name.lower() and isinstance(value, str):
                return value
    return None


def _is_rate_limit(error: HTTPError) -> bool:
    headers = getattr(error, "headers", None)
    if _header(headers, "x-ratelimit-remaining") == "0" or _header(headers, "retry-after"):
        return True
    if error.fp is None:
        return False
    try:
        return b"rate limit" in error.read(_MAX_ERROR_BYTES).lower()
    except (OSError, HTTPException):
        return False


def _next_link(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    for part in value.split(","):
        target, _, parameters = part.partition(";")
        target = target.strip()
        if not (target.startswith("<") and target.endswith(">")):
            continue
        for parameter in parameters.split(";"):
            key, _, rel = parameter.partition("=")
            if key.strip().lower() != "rel":
                continue
            if rel.strip().strip('"').lower() == "next":
                return target[1:-1]
    return None


def _read_tail(response: Any) -> bytes:
    tail = b""
    try:
        with response as stream:
            while chunk := stream.read(_LOG_CHUNK):
                tail = (tail + chunk)[-_MAX_LOG_BYTES:]
    except (OSError, HTTPException):
        raise GitHubUnavailable() from None
    return tail


def _read_body(response: object) -> object:
    read = getattr(response, "read", None)
    if not callable(read):
        raise GitHubResponseError()
    try:
        if hasattr(response, "__enter__") and hasattr(response, "__exit__"):
            with response as stream:
                return stream.read()
        return read()
    except (OSError, HTTPException):
        raise GitHubUnavailable() from None


def _decode_json(raw: object) -> object:
    if isinstance(raw, (bytes, bytearray)):
        try:
            text = bytes(raw).decode("utf-8")
        except UnicodeDecodeError:
            raise GitHubResponseError() from None
    elif isinstance(raw, str):
        text = raw
    else:
        raise GitHubResponseError()
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        raise GitHubResponseError() from None


def _response_string(payload: object, field: str) -> str:
    if not isinstance(payload, Mapping):
        raise GitHubResponseError()
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise GitHubResponseError()
    return value


def _repository_parts(repository: object) -> tuple[str, str]:
    if not isinstance(repository, str):
        raise GitHubResponseError()
    owner, separator, name = repository.partition("/")
    if not separator or not owner or not name or "/" in name:
        raise GitHubResponseError()
    return owner, name


def _pr_number(pr_number: object) -> int:
    if type(pr_number) is not int or pr_number < 1:
        raise GitHubResponseError()
    return pr_number


def _requested_sha(head_sha: object) -> str:
    if not isinstance(head_sha, str) or _SHA_PATTERN.fullmatch(head_sha) is None:
        raise GitHubResponseError()
    return head_sha


def _required_check_ids(
    required_check_ids: object,
) -> frozenset[str]:
    if not isinstance(required_check_ids, tuple):
        raise GitHubResponseError()
    required = set()
    for check_id in required_check_ids:
        if not isinstance(check_id, str) or not check_id.strip():
            raise GitHubResponseError()
        required.add(check_id)
    if len(required) != len(required_check_ids):
        raise GitHubResponseError()
    return frozenset(required)


def _entries(payload: object, key: str) -> list[Mapping[str, Any]]:
    entries = payload.get(key) if isinstance(payload, Mapping) else None
    if not isinstance(entries, list) or not all(isinstance(e, Mapping) for e in entries):
        raise GitHubResponseError()
    return entries


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise GitHubResponseError()
    return value


def _snapshot(item: object, repository: str, observed_at: datetime) -> PullRequestSnapshot:
    """Read one pull request; ``PullRequestSnapshot`` validates the field types."""
    item = _mapping(item)
    user, head = item.get("user"), _mapping(item.get("head"))
    head_repo = head.get("repo")  # null once the fork is deleted
    if item.get("state") not in ("open", "closed"):
        raise GitHubResponseError()
    try:
        return PullRequestSnapshot(
            repository=repository,
            pr_number=item.get("number"),
            author=None if user is None else _mapping(user).get("login"),
            head_repository=None if head_repo is None else _mapping(head_repo).get("full_name"),
            head_sha=head.get("sha"),
            is_open=item["state"] == "open",
            is_draft=item.get("draft", False),
            observed_at=observed_at,
            title=item.get("title", ""),
        )
    except (TypeError, ValueError):
        raise GitHubResponseError() from None


def _check_run(item: object) -> _CheckRun:
    if not isinstance(item, Mapping):
        raise GitHubResponseError()
    run_id = item.get("id")
    if type(run_id) is not int or run_id <= 0:
        raise GitHubResponseError()
    name = item.get("name")
    if not isinstance(name, str) or not name.strip():
        raise GitHubResponseError()
    head_sha = item.get("head_sha")
    if not isinstance(head_sha, str) or _SHA_PATTERN.fullmatch(head_sha) is None:
        raise GitHubResponseError()
    conclusion = item.get("conclusion")
    if conclusion is not None and not isinstance(conclusion, str):
        raise GitHubResponseError()
    suite_id: int | None = None
    suite = item.get("check_suite")
    if suite is not None:
        if not isinstance(suite, Mapping):
            raise GitHubResponseError()
        raw_suite_id = suite.get("id")
        if type(raw_suite_id) is not int or raw_suite_id <= 0:
            raise GitHubResponseError()
        suite_id = raw_suite_id
    return _CheckRun(
        run_id=run_id,
        name=name,
        head_sha=head_sha,
        conclusion=conclusion,
        suite_id=suite_id,
    )
