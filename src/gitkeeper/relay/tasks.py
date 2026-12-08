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
    branch: str
    prompt: str


def _branch(number: int, title: str) -> str:
    slug = _SLUG.sub("-", title.lower()).strip("-")[:_MAX_SLUG].strip("-")
    return f"feature/{slug or f'task-{number}'}"


def find_next_task(repository: str, github, templates: Mapping) -> NextTask | None:
    issue = github.next_task_issue(repository)
    if issue is None:
        return None
    repository_templates = templates.get(repository, {})
    if not isinstance(repository_templates, Mapping):
        repository_templates = {}
    prompt = task_prompt(
        repository_templates.get("task", ""),
        issue_number=issue.number,
        issue_title=issue.title,
        issue_body=issue.body,
    )
    return NextTask(
        repository,
        issue.number,
        issue.title,
        _branch(issue.number, issue.title),
        prompt,
    )
