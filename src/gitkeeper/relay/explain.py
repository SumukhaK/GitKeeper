"""Name every failure GitKeeper knows with a code, its texts and at most one action."""

from __future__ import annotations

import sqlite3
import subprocess
from dataclasses import dataclass

from gitkeeper.queue.errors import (
    GitHubAuthorizationError,
    GitHubResponseError,
    GitHubUnavailable,
    MergeRefused,
    RepositoryNotFound,
    StaleHead,
    StorageUnavailable,
)
from gitkeeper.relay.verdict import VerdictError
from gitkeeper.relay.workspace import WorkspaceError

ACTIONS = ("start", "sign_in", "open_models", "reset", "open_pr", "open_logs", "none")

_ACTION_FOR = {
    "crash.thread": "start",
    "review.unreadable": "reset",
    "review.asks_missing": "reset",
    "review.failing": "open_models",
    "review.screens": "open_models",
    "review.rounds": "reset",
    "review.model_failed": "open_models",
    "review.models_resting": "open_models",
    "model.limit": "open_models",
    "model.timeout": "open_models",
    "opencode.version": "none",
    "worker.failed": "open_logs",
    "worker.no_push": "open_pr",
    "fix.size": "open_pr",
    "ci.infra": "open_pr",
    "ci.attempts": "reset",
    "ci.missing": "reset",
    "ci.checkout": "open_pr",
    "github.auth": "sign_in",
    "github.unavailable": "none",
    "github.repository_missing": "none",
    "github.stale_head": "none",
    "github.merge_refused": "open_pr",
    "workspace.error": "open_logs",
    "storage.error": "open_logs",
    "builder.failed": "open_logs",
    "unknown": "open_logs",
}
CODES = tuple(_ACTION_FOR)
# The blocks that follow from a PR's checks and reviews, so no failed run reports them.
RELAY_BLOCKS = frozenset({"review.rounds", "ci.infra", "ci.attempts", "ci.missing", "ci.checkout"})

# The first match wins, so a subclass comes before its base class.
_ERRORS: tuple[tuple[type[BaseException], str], ...] = (
    (GitHubAuthorizationError, "github.auth"),
    (MergeRefused, "github.merge_refused"),
    (StaleHead, "github.stale_head"),
    (GitHubUnavailable, "github.unavailable"),
    (RepositoryNotFound, "github.repository_missing"),
    (GitHubResponseError, "github.unavailable"),
    (WorkspaceError, "workspace.error"),
    (StorageUnavailable, "storage.error"),
    (sqlite3.Error, "storage.error"),
    (subprocess.TimeoutExpired, "model.timeout"),
)
# A status line may wrap these in more words, such as "blocked: review_failing (...)".
_REASONS = (
    ("review_unreadable", "review.unreadable"),
    ("review_failing", "review.failing"),
    ("asks_missing", "review.asks_missing"),
    ("asks_invalid", "review.asks_missing"),
    ("proof_missing", "review.unreadable"),
    ("screens_", "review.screens"),
    ("worker_no_progress", "worker.no_push"),
    ("size_cap", "fix.size"),
    ("review_rounds_exhausted", "review.rounds"),
    ("ci_infrastructure", "ci.infra"),
    ("ci_attempts_exhausted", "ci.attempts"),
    ("checks_missing", "ci.missing"),
    ("sha256_checkout", "ci.checkout"),
    ("all review models are resting", "review.models_resting"),
    ("GitKeeper needs OpenCode", "opencode.version"),
)


@dataclass(frozen=True)
class Explanation:
    """What the owner is told: two catalogue texts and one thing to press."""

    code: str
    title_key: str
    step_key: str
    action: str


def explain(code: str) -> Explanation:
    code = code if code in _ACTION_FOR else "unknown"
    return Explanation(code, f"problem.{code}.title", f"problem.{code}.step", _ACTION_FOR[code])


def classify(error: BaseException | None = None, reason: str = "") -> str:
    """The code for an error, or for a reason string when the error says nothing."""
    if isinstance(error, VerdictError):
        return "review.asks_missing" if "ASKS" in str(error) else "review.unreadable"
    for kind, code in _ERRORS:
        if isinstance(error, kind):
            return code
    if reason == "timeout":
        return "model.timeout"
    return next((code for text, code in _REASONS if text in reason), "unknown")
