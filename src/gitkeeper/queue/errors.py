"""Fixed-category operational failures for the queue control plane."""

from __future__ import annotations

from enum import Enum


class ErrorCategory(str, Enum):
    storage_unavailable = "storage_unavailable"
    schema_mismatch = "schema_mismatch"
    github_unavailable = "github_unavailable"
    github_authorization = "github_authorization"
    github_response = "github_response"
    pull_request_not_found = "pull_request_not_found"
    merge_refused = "merge_refused"
    stale_head = "stale_head"


_ERROR_MESSAGES = {
    ErrorCategory.storage_unavailable: "Local queue storage is unavailable.",
    ErrorCategory.schema_mismatch: "Local queue storage schema is incompatible.",
    ErrorCategory.github_unavailable: "GitHub is unavailable.",
    ErrorCategory.github_authorization: "GitHub authorization failed.",
    ErrorCategory.github_response: "GitHub returned an invalid response.",
    ErrorCategory.pull_request_not_found: "The pull request was not found.",
    ErrorCategory.merge_refused: "GitHub refused the pull request merge.",
    ErrorCategory.stale_head: "The pull request head is stale.",
}


class QueueError(Exception):
    """A typed exception carrying only a fixed operational category."""

    category: ErrorCategory

    def __init__(self, category: ErrorCategory) -> None:
        if not isinstance(category, ErrorCategory):
            raise ValueError("Queue errors require an ErrorCategory.")
        self.category = category
        super().__init__(_ERROR_MESSAGES[category])


class StorageUnavailable(QueueError):
    category = ErrorCategory.storage_unavailable

    def __init__(self) -> None:
        super().__init__(self.category)


class SchemaMismatch(StorageUnavailable):
    category = ErrorCategory.schema_mismatch

    def __init__(self) -> None:
        QueueError.__init__(self, self.category)


class GitHubUnavailable(QueueError):
    category = ErrorCategory.github_unavailable

    def __init__(self) -> None:
        super().__init__(self.category)


class GitHubAuthorizationError(QueueError):
    category = ErrorCategory.github_authorization

    def __init__(self) -> None:
        super().__init__(self.category)


class GitHubResponseError(QueueError):
    category = ErrorCategory.github_response

    def __init__(self) -> None:
        super().__init__(self.category)


class PullRequestNotFound(GitHubResponseError):
    """Reserved for a 404 returned by the single-pull-request endpoint."""

    category = ErrorCategory.pull_request_not_found

    def __init__(self) -> None:
        QueueError.__init__(self, self.category)


class MergeRefused(GitHubResponseError):
    """GitHub declined a merge because the pull request is not mergeable."""

    category = ErrorCategory.merge_refused

    def __init__(self) -> None:
        QueueError.__init__(self, self.category)


class StaleHead(QueueError):
    category = ErrorCategory.stale_head

    def __init__(self) -> None:
        super().__init__(self.category)
