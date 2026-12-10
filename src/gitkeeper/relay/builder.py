"""Owner-triggered builder: claim one task, run one worker, open one PR, stop."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime

from gitkeeper.relay import ladder
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, run_opencode
from gitkeeper.relay.prompts import autopilot_push_addendum
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.worker import run_worker

_CLAIM = "builder_claim/"
_SLUG = re.compile(r"[^a-z0-9]+")
_MAX_SLUG = 40


def builder_branch(task: NextTask) -> str:
    slug = _SLUG.sub("-", task.title.lower()).strip("-")[:_MAX_SLUG].strip("-")
    return f"feature/{task.number}-{slug or 'task'}"


def claim(store, repository: str) -> dict | None:
    raw = store.get_setting(_CLAIM + repository, "")
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def reset_claim(store, repository: str) -> None:
    store.set_setting(_CLAIM + repository, "")


def _save(store, repository: str, data: dict) -> None:
    store.set_setting(_CLAIM + repository, json.dumps(data))


def builder_addendum(task: NextTask) -> str:
    return (
        f"You are the owner-triggered builder for #{task.number}. Implement only this task, "
        "run the project gates, commit on this branch, and stop. Never merge, never push to "
        "another branch, and never edit docs/status or guardrails."
    )


def _pr_body(task: NextTask, model: str, head: str, output: str) -> str:
    tail = f"\n\n{output[-600:]}" if output else ""
    return (
        f"Closes #{task.number}\n\n{task.title}\n\n"
        f"## Verification\n- Worker: {model}\n- Commit: {head}{tail}"
    )


def build_once(
    task: NextTask,
    store,
    workspace,
    github,
    *,
    config: Config,
    runner: Callable[..., RunResult] = run_opencode,
    now: datetime,
    progress: Callable[[str], None] | None = None,
    paused: Callable[[], bool] | None = None,
) -> str:
    repository, number = task.repository, task.number
    notify = progress or (lambda _: None)
    if paused is not None and paused():
        return "paused"
    if claim(store, repository) is not None:
        return "already building"
    models = ladder.worker_models(config, store)
    if ladder.all_unavailable(models, store):
        return ladder.PICK_MODELS
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return "waiting: all worker models resting"
    branch = builder_branch(task)
    base = github.integration_branch(repository)
    if branch == base:
        raise ValueError("the builder branch must differ from its base branch")

    data = {
        "number": number,
        "title": task.title,
        "branch": branch,
        "status": "running",
        "started_at": now.isoformat(),
        "model": "",
        "pr": "",
    }
    _save(store, repository, data)
    store.record_event(repository, number, "builder_start", branch, at=now)
    try:
        worktree, base_sha = workspace.prepare_new(repository, branch, base)
        message = f"{task.prompt}\n\n{autopilot_push_addendum(branch)}\n\n{builder_addendum(task)}"
        model, output, failure = run_worker(
            store,
            repository,
            number,
            models,
            message,
            worktree,
            runner,
            config.autopilot,
            now,
            notify,
            action="building",
            kind="build",
            output_kind="builder_output",
            paused=paused,
        )
        if model is None:
            reason = failure or "no worker ran"
            _save(store, repository, {**data, "status": "failed", "reason": reason})
            store.record_event(repository, number, "builder_failed", reason[-800:], at=now)
            return f"failed: {reason}"

        head = workspace.head(worktree)
        if head == base_sha:
            _save(store, repository, {**data, "status": "no_commit", "model": model})
            store.record_event(repository, number, "builder_no_commit", model, at=now)
            return "no commit"

        workspace.push(worktree, branch)
        url = github.create_pull_request(
            repository,
            title=f"#{number} {task.title}",
            body=_pr_body(task, model, head, output),
            head=branch,
            base=base,
        )
        _save(store, repository, {**data, "status": "pr_open", "model": model, "pr": url})
        store.record_event(repository, number, "builder_pr", url, at=now)
        reset_claim(store, repository)
        return f"opened {url}"
    except Exception as error:
        _save(store, repository, {**data, "status": "failed", "reason": str(error)})
        store.record_event(repository, number, "builder_failed", str(error)[-800:], at=now)
        raise
