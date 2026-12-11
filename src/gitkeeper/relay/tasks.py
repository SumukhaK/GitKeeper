"""Resolve the next ready task issue into the shape Home renders."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from gitkeeper.relay.prompts import task_prompt

_SLUG = re.compile(r"[^a-z0-9]+")
_MAX_SLUG = 50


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


def _branch(number: int, title: str) -> str:
    slug = _SLUG.sub("-", title.lower()).strip("-")[:_MAX_SLUG].strip("-")
    return f"feature/{slug or f'task-{number}'}"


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


def find_next_task(repository: str, github, templates: Mapping) -> NextTask | None:
    issue = github.next_task_issue(repository)
    if issue is None:
        return None
    template = _template(templates, repository)
    prompt = (
        render_task_prompt(template, issue, github.integration_branch(repository))
        if template.strip()
        else ""
    )
    blocked_by = tuple(github.blocked_by_issue_numbers(repository, issue.number))
    return NextTask(
        repository=repository,
        number=issue.number,
        title=issue.title,
        body=issue.body,
        url=f"https://github.com/{repository}/issues/{issue.number}",
        state="blocked" if blocked_by else "ready",
        blocked_by=blocked_by,
        branch=_branch(issue.number, issue.title),
        prompt=prompt,
        prompt_available=bool(prompt.strip()),
    )
