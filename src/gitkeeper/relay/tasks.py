"""Resolve the next ready task issue into the shape Home renders."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from itertools import islice

from gitkeeper.queue.errors import ErrorCategory, GitHubUnavailable, QueueError
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.prompts import task_prompt

_SLUG = re.compile(r"[^a-z0-9]+")
_MAX_SLUG = 40


@dataclass(frozen=True)
class NextTask:
    repository: str
    number: int
    title: str
    body: str
    url: str
    state: str
    blocked_by: tuple[int, ...]
    branch: str
    prompt: str
    prompt_available: bool
    skipped_blocked: tuple[tuple[str, int], ...] = ()
    following: tuple[tuple[str, int], ...] = ()  # at most two ready tasks after this one
    queue_count: int = 0  # every task in the queue, this one and the blocked ones included


def _branch(number: int, title: str) -> str:
    slug = _SLUG.sub("-", title.lower()).strip("-")[:_MAX_SLUG].strip("-")
    return f"feature/{number}-{slug or 'task'}"


def _template(templates: Mapping, repository: str) -> str:
    repository_templates = templates.get(repository, {})
    if not isinstance(repository_templates, Mapping):
        return ""
    template = repository_templates.get("task", "")
    return template if isinstance(template, str) else ""


def render_task_prompt(template: str, issue, base_branch: str) -> str:
    """The one place an issue becomes a task prompt; actions reuse it."""
    return task_prompt(
        template,
        issue_number=issue.number,
        issue_title=issue.title,
        issue_body=issue.body,
        base_branch=base_branch,
    )


def worker_prompt(task, github, templates: Mapping) -> str:
    """The prompt a worker gets for a task; empty when its repository has no template."""
    template = _template(templates, task.repository)
    if not template.strip():
        return ""
    return render_task_prompt(template, task, github.integration_branch(task.repository))


class TasksUnavailable(QueueError):
    """No task was found and at least one repository could not be read."""

    def __init__(self, errors: Mapping[str, QueueError]) -> None:
        super().__init__(ErrorCategory.github_unavailable)
        self.args = ("; ".join(f"{name}: {text}" for name, text in errors.items()),)
        self.offline = any(isinstance(error, GitHubUnavailable) for error in errors.values())


def all_candidates(
    repositories: Iterable[str], github
) -> tuple[list[TaskCandidate], dict[str, QueueError]]:
    """Every repository's tasks, oldest first, and why a repository could not be read."""
    candidates: list[TaskCandidate] = []
    errors: dict[str, QueueError] = {}
    for repository in repositories:
        try:
            candidates.extend(github.task_candidates(repository))
        except QueueError as error:
            errors[repository] = error
    return sorted(candidates, key=lambda task: task.created_at), errors


def blockers(task: TaskCandidate, github) -> tuple[int, ...]:
    """The open issues that block a task; asks GitHub only when there may be some."""
    if task.blockers_known and task.open_blockers == 0:
        return ()
    return tuple(github.blocked_by_issue_numbers(task.repository, task.number))


def pick_next(candidates: Iterable[TaskCandidate], github, templates: Mapping) -> NextTask | None:
    """The first task that can start, or the first of all when every one is blocked."""
    candidates = tuple(candidates)
    blocked: list[tuple[TaskCandidate, tuple[int, ...]]] = []
    for index, task in enumerate(candidates):
        blocked_by = blockers(task, github)
        if not blocked_by:
            skipped = tuple((item.repository, item.number) for item, _ in blocked)
            found = _next_task(task, (), skipped, github, templates)
            following = _ready(candidates[index + 1 :])
            return replace(found, following=following, queue_count=len(candidates))
        blocked.append((task, blocked_by))
    if not blocked:
        return None
    return replace(_next_task(*blocked[0], (), github, templates), queue_count=len(candidates))


def _ready(candidates: Iterable[TaskCandidate]) -> tuple[tuple[str, int], ...]:
    """The first two tasks known to be ready, without asking GitHub again."""
    ready = (task for task in candidates if task.blockers_known and not task.open_blockers)
    return tuple((task.repository, task.number) for task in islice(ready, 2))


def _next_task(
    task: TaskCandidate,
    blocked_by: tuple[int, ...],
    skipped_blocked: tuple[tuple[str, int], ...],
    github,
    templates: Mapping,
) -> NextTask:
    prompt = worker_prompt(task, github, templates)
    return NextTask(
        repository=task.repository,
        number=task.number,
        title=task.title,
        body=task.body,
        url=f"https://github.com/{task.repository}/issues/{task.number}",
        state="blocked" if blocked_by else "ready",
        blocked_by=blocked_by,
        branch=_branch(task.number, task.title),
        prompt=prompt,
        prompt_available=bool(prompt.strip()),
        skipped_blocked=skipped_blocked,
    )
