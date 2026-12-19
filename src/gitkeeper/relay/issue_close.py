"""Close the linked issue when a watched PR merges into the integration branch."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterable

from gitkeeper.queue.errors import QueueError

_log = logging.getLogger(__name__)


def close_linked_issue(github, repository: str, pr_number: int) -> None:
    """Comment on and close the issue a merged PR references; log any failure."""
    try:
        pr = github.get_pr_details(repository, pr_number)
        if not pr.is_merged or pr.linked_issue is None:
            return
        if pr.base_ref == github.default_branch(repository):
            return
        if pr.base_ref != github.integration_branch(repository):
            return
        issue = github.get_issue(repository, pr.linked_issue)
        if not issue.is_open:
            return
        github.post_issue_comment(
            repository,
            issue.number,
            f"Closed by PR #{pr.number}: merged into {pr.base_ref} as {pr.merge_commit_sha}.",
        )
        github.close_issue(repository, issue.number)
    except (QueueError, ValueError) as error:
        _log.warning("Could not close the issue linked to %s#%s: %s", repository, pr_number, error)


def close_issues(github, merged: Iterable[tuple[str, int]]) -> None:
    """Start one background worker per merge, so no GitHub write runs on the UI thread."""
    for repository, number in merged:
        threading.Thread(
            target=close_linked_issue,
            args=(github, repository, number),
            name="gitkeeper-close-issue",
            daemon=True,
        ).start()
