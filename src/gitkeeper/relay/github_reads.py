"""Strict response mappings for the synchronous relay GitHub reads."""

import base64
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote

from gitkeeper.queue.errors import GitHubResponseError, PullRequestNotFound, QueueError

_CLOSING_REFERENCE = re.compile(r"\b(?:closes|fixes|resolves)\s+#([1-9]\d*)\b", re.IGNORECASE)
_SHA_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


@dataclass(frozen=True)
class PrDetails:
    number: int
    title: str
    body: str
    url: str
    head_sha: str
    head_ref: str
    head_repository: str
    author: str
    is_draft: bool
    is_open: bool
    is_merged: bool
    linked_issue: int | None
    base_sha: str = ""
    base_ref: str = ""
    merge_commit_sha: str = ""
    changed_files: int = 0
    additions: int = 0
    deletions: int = 0
    closed_at: str = ""


@dataclass(frozen=True)
class IssueDetails:
    number: int
    title: str
    body: str
    is_open: bool


@dataclass(frozen=True)
class TaskCandidate:
    """An open task that may be built; blockers_known is False when GitHub sent no count."""

    repository: str
    number: int
    title: str
    body: str
    created_at: str
    open_blockers: int
    blockers_known: bool = True


_PARKED_LABEL = "queued"
_MAX_DIFF_BYTES = 2 * 1024 * 1024
# Repositories that keep this branch merge feature PRs into it, not the default branch.
INTEGRATION_BRANCH = "develop"


class GitHubReads:
    def get_pr_details(self, repository: str, number: int) -> PrDetails:
        number = _number(number)
        payload, _ = self._get(
            f"{self._repository_url(repository)}/pulls/{number}",
            not_found_is_missing=True,
        )
        return pr_details(payload, number)

    def get_issue(self, repository: str, number: int) -> IssueDetails:
        number = _number(number)
        payload, _ = self._get(f"{self._repository_url(repository)}/issues/{number}")
        if isinstance(payload, Mapping) and "pull_request" in payload:
            raise GitHubResponseError()
        return _common(payload)

    def get_pr_comments(self, repository: str, number: int) -> tuple[str, ...]:
        """The PR's issue comments, oldest first, as GitHub returns them."""
        number = _number(number)
        items = self._collection(
            f"{self._repository_url(repository)}/issues/{number}/comments?per_page=100"
        )
        comments: list[str] = []
        for item in items:
            if not isinstance(item, Mapping):
                raise GitHubResponseError()
            comments.append(_text(item.get("body"), nullable=True))
        return tuple(comments)

    def get_commit_diff(self, repository: str, base_sha: str, head_sha: str) -> str:
        """The diff a pull request shows, pinned to head_sha so a later push can't change it."""
        if any(_SHA_PATTERN.fullmatch(sha) is None for sha in (base_sha, head_sha)):
            raise GitHubResponseError()
        raw, _ = self._request(
            f"{self._repository_url(repository)}/compare/{base_sha}...{head_sha}",
            method="GET",
            accept="application/vnd.github.diff",
            not_found_is_missing=True,
        )
        if not isinstance(raw, (bytes, bytearray)) or len(raw) > _MAX_DIFF_BYTES:
            raise GitHubResponseError()
        try:
            return bytes(raw).decode("utf-8")
        except UnicodeDecodeError:
            raise GitHubResponseError() from None

    def read_file_at(self, repository: str, path: str, sha: str) -> str | None:
        """A whole text file at a commit, or None when GitHub can't give it as text."""
        if _SHA_PATTERN.fullmatch(sha) is None:
            return None
        url = f"{self._repository_url(repository)}/contents/{quote(path, safe='/')}?ref={sha}"
        try:
            payload, _ = self._get(url, not_found_is_missing=True)
        except GitHubResponseError:
            return None
        if not isinstance(payload, Mapping) or (payload.get("type"), payload.get("encoding")) != (
            "file",
            "base64",
        ):
            return None
        content = payload.get("content")
        if not isinstance(content, str):
            return None
        try:
            return base64.b64decode("".join(content.split()), validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None

    def adds_to(self, repository: str, base_sha: str, head_sha: str) -> bool:
        """Whether head_sha is base_sha plus new commits, with nothing of base_sha dropped."""
        if any(_SHA_PATTERN.fullmatch(sha) is None for sha in (base_sha, head_sha)):
            raise GitHubResponseError()
        payload, _ = self._get(
            f"{self._repository_url(repository)}/compare/{base_sha}...{head_sha}?per_page=1",
            not_found_is_missing=True,
        )
        if not isinstance(payload, Mapping):
            raise GitHubResponseError()
        return payload.get("status") == "ahead"

    def get_check_annotations(self, repository: str, check_run_id: int) -> tuple[str, ...]:
        check_run_id = _number(check_run_id)
        payload, _ = self._get(
            f"{self._repository_url(repository)}/check-runs/{check_run_id}/annotations?per_page=50"
        )
        if not isinstance(payload, list):
            raise GitHubResponseError()
        return tuple(annotation_text(item) for item in payload[:50])

    def get_check_names(self, repository: str, head_sha: str) -> tuple[str, ...]:
        if _SHA_PATTERN.fullmatch(head_sha) is None:
            raise GitHubResponseError()
        payload, _ = self._get(
            f"{self._repository_url(repository)}/commits/{head_sha}/check-runs?per_page=100"
        )
        if not isinstance(payload, Mapping) or not isinstance(payload.get("check_runs"), list):
            raise GitHubResponseError()
        names = [
            item.get("name") if isinstance(item, Mapping) else None
            for item in payload["check_runs"]
        ]
        if not all(isinstance(name, str) and name for name in names):
            raise GitHubResponseError()
        return tuple(dict.fromkeys(names))

    def get_prompt_templates(self, repository: str) -> dict[str, str]:
        sha = self._default_branch_sha(repository)
        if sha is None:
            return {}
        result: dict[str, str] = {}
        for name in ("review", "changes", "task"):
            text = self._read_prompt_template(repository, name, sha)
            if text is not None:
                result[name] = text
        return result

    def default_branch(self, repository: str) -> str:
        payload, _ = self._get(self._repository_url(repository))
        if not isinstance(payload, Mapping):
            raise GitHubResponseError()
        branch = payload.get("default_branch")
        if not isinstance(branch, str) or not branch.strip():
            raise GitHubResponseError()
        return branch

    def integration_branch(self, repository: str) -> str:
        """The branch feature PRs start from and merge into: develop when it exists."""
        ref_url = f"{self._repository_url(repository)}/git/ref/heads/{INTEGRATION_BRANCH}"
        try:
            ref, _ = self._get(ref_url, not_found_is_missing=True)
        except PullRequestNotFound:
            return self.default_branch(repository)
        if not isinstance(ref, Mapping) or ref.get("ref") != f"refs/heads/{INTEGRATION_BRANCH}":
            raise GitHubResponseError()
        return INTEGRATION_BRANCH

    def _default_branch_sha(self, repository: str) -> str | None:
        try:
            metadata, _ = self._get(
                f"{self._repository_url(repository)}",
                not_found_is_missing=True,
            )
        except QueueError:
            return None
        if not isinstance(metadata, Mapping):
            return None
        branch = metadata.get("default_branch")
        if not isinstance(branch, str) or not branch.strip():
            return None
        try:
            ref, _ = self._get(
                f"{self._repository_url(repository)}/git/ref/heads/{quote(branch, safe='/')}",
                not_found_is_missing=True,
            )
        except QueueError:
            return None
        if not isinstance(ref, Mapping):
            return None
        target = ref.get("object")
        if not isinstance(target, Mapping):
            return None
        if "type" in target and target.get("type") != "commit":
            return None
        sha = target.get("sha")
        if not isinstance(sha, str) or _SHA_PATTERN.fullmatch(sha) is None:
            return None
        return sha

    def _read_prompt_template(self, repository: str, name: str, sha: str) -> str | None:
        try:
            payload, _ = self._get(
                f"{self._repository_url(repository)}/contents/prompts/{name}.md?ref={sha}",
                not_found_is_missing=True,
            )
        except QueueError:
            return None
        if not isinstance(payload, Mapping):
            return None
        if (payload.get("type"), payload.get("encoding")) != ("file", "base64"):
            return None
        content = payload.get("content")
        if not isinstance(content, str):
            return None
        try:
            raw = base64.b64decode("".join(content.split()), validate=True)
            text = raw.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
        if not raw or len(raw) > 64 * 1024 or not text.strip():
            return None
        return text

    def task_candidates(self, repository: str) -> list[TaskCandidate]:
        """Every open task, oldest first, that is not parked, in an open PR or shipped."""
        base = self._repository_url(repository)
        items = self._collection(f"{base}/issues?state=open&labels=task&sort=created&direction=asc")
        tasks = [
            _task_candidate(repository, item)
            for item in items
            if not _is_pull_request(item) and _PARKED_LABEL not in _labels(item)
        ]
        if tasks:
            linked = self._issues_in_open_pulls(base)
            tasks = [task for task in tasks if task.number not in linked]
        if tasks:
            shipped = self._shipped_issues(base)
            tasks = [task for task in tasks if task.number not in shipped]
        return tasks

    def parked_issues(self, repository: str) -> list[IssueDetails]:
        """Open issues labeled queued, oldest first."""
        items = self._collection(
            f"{self._repository_url(repository)}/issues"
            f"?state=open&labels={_PARKED_LABEL}&sort=created&direction=asc&per_page=100"
        )
        return [_common(item) for item in items if not _is_pull_request(item)]

    def _issues_in_open_pulls(self, base: str) -> set[int]:
        pulls = self._collection(f"{base}/pulls?state=open&per_page=100")
        linked: set[int] = set()
        for pull in pulls:
            if not isinstance(pull, Mapping):
                raise GitHubResponseError()
            number = pull.get("number")
            if type(number) is not int or number < 1:
                raise GitHubResponseError()
            linked.update(linked_issues(pull.get("body")))
        return linked

    def _shipped_issues(self, base: str) -> set[int]:
        """Issues named by recently merged PRs.

        "Closes #N" only fires when a PR merges into the default branch, so a task
        shipped into develop stays open until the release. One page of recently
        updated closed PRs is enough to keep those tasks from being offered again.
        """
        recent = "state=closed&sort=updated&direction=desc&per_page=100"
        payload, _ = self._get(f"{base}/pulls?{recent}")
        if not isinstance(payload, list):
            raise GitHubResponseError()
        shipped: set[int] = set()
        for pull in payload:
            if not isinstance(pull, Mapping):
                raise GitHubResponseError()
            if pull.get("merged_at"):
                shipped.update(linked_issues(pull.get("body")))
        return shipped

    def blocked_by_issue_numbers(self, repository: str, number: int) -> tuple[int, ...]:
        """Open issues that block this issue, in GitHub's dependency order."""
        number = _number(number)
        base = self._repository_url(repository)
        blocked = self._collection(f"{base}/issues/{number}/dependencies/blocked_by?per_page=100")
        numbers = []
        for item in blocked:
            issue = _common(item)
            if issue.is_open:
                numbers.append(issue.number)
        return tuple(numbers)


def _number(value: object) -> int:
    if type(value) is not int or value < 1:
        raise GitHubResponseError()
    return value


def _text(value: object, *, nullable: bool = False) -> str:
    if value is None and nullable:
        return ""
    if not isinstance(value, str):
        raise GitHubResponseError()
    return value


def _common(item: object) -> IssueDetails:
    if not isinstance(item, Mapping):
        raise GitHubResponseError()
    number = item.get("number")
    if type(number) is not int or number < 1:
        raise GitHubResponseError()
    state = item.get("state")
    if state not in ("open", "closed"):
        raise GitHubResponseError()
    return IssueDetails(
        number,
        _text(item.get("title")),
        _text(item.get("body"), nullable=True),
        state == "open",
    )


def _is_pull_request(item: object) -> bool:
    return isinstance(item, Mapping) and "pull_request" in item


def _labels(item: object) -> set[str]:
    labels = item.get("labels", []) if isinstance(item, Mapping) else None
    if not isinstance(labels, list) or not all(isinstance(label, Mapping) for label in labels):
        raise GitHubResponseError()
    return {_text(label.get("name")).lower() for label in labels}


def _task_candidate(repository: str, item: object) -> TaskCandidate:
    issue = _common(item)
    summary = item.get("issue_dependencies_summary")
    blockers = 0
    if summary is not None:
        blockers = summary.get("blocked_by") if isinstance(summary, Mapping) else None
        if type(blockers) is not int or blockers < 0:
            raise GitHubResponseError()
    return TaskCandidate(
        repository,
        issue.number,
        issue.title,
        issue.body,
        _text(item.get("created_at"), nullable=True),
        blockers,
        summary is not None,
    )


def pr_details(item: object, number: int) -> PrDetails:
    issue = _common(item)
    if issue.number != number or not isinstance(item, Mapping):
        raise GitHubResponseError()
    head, base = item.get("head"), item.get("base")
    user = item.get("user")
    if not all(isinstance(part, Mapping) for part in (head, base, user)):
        raise GitHubResponseError()
    repository = head.get("repo")
    if not isinstance(repository, Mapping):
        raise GitHubResponseError()
    sha, base_sha = head.get("sha"), base.get("sha")
    for value in (sha, base_sha):
        if not isinstance(value, str) or _SHA_PATTERN.fullmatch(value) is None:
            raise GitHubResponseError()
    draft, merged = item.get("draft"), item.get("merged")
    if type(draft) is not bool or type(merged) is not bool:
        raise GitHubResponseError()
    merge_sha = item.get("merge_commit_sha")
    if merge_sha is None:
        merge_sha = ""
    elif not isinstance(merge_sha, str) or _SHA_PATTERN.fullmatch(merge_sha) is None:
        raise GitHubResponseError()
    match = _CLOSING_REFERENCE.search(issue.body)
    return PrDetails(
        issue.number,
        issue.title,
        issue.body,
        _text(item.get("html_url")),
        sha,
        _text(head.get("ref")),
        _text(repository.get("full_name")),
        _text(user.get("login")),
        draft,
        issue.is_open,
        merged,
        int(match[1]) if match else None,
        base_sha,
        _text(base.get("ref")),
        merge_sha,
        *(item.get(key) or 0 for key in ("changed_files", "additions", "deletions")),
        _text(item.get("closed_at"), nullable=True),
    )


def linked_issues(body: object) -> set[int]:
    text = _text(body, nullable=True)
    return {int(match[1]) for match in _CLOSING_REFERENCE.finditer(text)}


def annotation_text(item: object) -> str:
    if not isinstance(item, Mapping):
        raise GitHubResponseError()
    line = item.get("start_line")
    if type(line) is not int or line < 1:
        raise GitHubResponseError()
    return f"{_text(item.get('path'))}:{line} {_text(item.get('message'))}"
