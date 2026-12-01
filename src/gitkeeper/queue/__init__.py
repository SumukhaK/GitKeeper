"""Public queue domain contracts used by the v1 relay.

Worker execution is intentionally not implemented by this package.
"""

from gitkeeper.queue.checks import (
    CheckConclusion,
    CheckState,
    PullRequestSnapshot,
)
from gitkeeper.queue.errors import (
    ErrorCategory,
    GitHubAuthorizationError,
    GitHubResponseError,
    GitHubUnavailable,
    PullRequestNotFound,
    QueueError,
    SchemaMismatch,
    StaleHead,
    StorageUnavailable,
)

__all__ = [
    "CheckConclusion",
    "CheckState",
    "ErrorCategory",
    "GitHubAuthorizationError",
    "GitHubResponseError",
    "GitHubUnavailable",
    "PullRequestNotFound",
    "PullRequestSnapshot",
    "QueueError",
    "SchemaMismatch",
    "StaleHead",
    "StorageUnavailable",
]
