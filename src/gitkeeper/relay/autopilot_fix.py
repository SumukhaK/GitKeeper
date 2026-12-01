"""One autopilot fix run: run the worker ladder on a worktree and check for a new head."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime

from gitkeeper.relay import ladder
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, build_argv, run_opencode
from gitkeeper.relay.prompts import autopilot_push_addendum
from gitkeeper.relay.state import Phase


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


def _waiting(store, now: datetime) -> str:
    until = min(store.resting_models(now).values())
    return f"waiting: all worker models resting until {until:%H:%M}"


def _no_push_count(store, repository: str, number: int, detail: str) -> int:
    db = sqlite3.connect(store.path)
    try:
        row = db.execute(
            "SELECT COUNT(*) FROM events"
            " WHERE repository = ? AND number = ? AND kind = 'fix_no_push' AND detail = ?",
            (repository, number, detail),
        ).fetchone()
    finally:
        db.close()
    return int(row[0])


def fix_once(
    actions,
    store,
    workspace,
    github,
    repository: str,
    number: int,
    *,
    config: Config,
    runner: Callable[..., RunResult] = run_opencode,
    now: datetime,
) -> str:
    autopilot = config.autopilot
    if ladder.next_model(autopilot.worker_models, store.resting_models(now), now) is None:
        return _waiting(store, now)

    record = store.get(repository, number)
    if record.phase is Phase.changes_requested:
        prompt = actions.changes_prompt(repository, number)
    elif record.phase is Phase.ci_failed:
        prompt = actions.ci_fix_prompt(repository, number)
    else:
        raise ValueError(f"fix is not allowed from {record.phase.value}")
    pr = github.get_pr_details(repository, number)
    worktree = workspace.prepare(repository, number, pr.head_ref, pr.head_sha)
    message = f"{prompt}\n\n{autopilot_push_addendum(pr.head_ref)}"

    while (
        model := ladder.next_model(autopilot.worker_models, store.resting_models(now), now)
    ) is not None:
        argv = build_argv(model, message, directory=str(worktree), auto=True)
        result = runner(
            argv, timeout_s=autopilot.fix_timeout_s, limit_patterns=autopilot.limit_patterns
        )
        if result.error_kind == "limit":
            ladder.on_result(store, model, result, now, autopilot.retry_after_minutes)
            continue
        break
    if model is None:
        return _waiting(store, now)

    new_head = github.get_pr_details(repository, number).head_sha
    if new_head != pr.head_sha:
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · pushed · {new_head}"
        )
        return f"pushed by {_short(model)}"

    detail = f"{pr.head_sha} {record.phase.value}"
    blocked = _no_push_count(store, repository, number, detail) >= 1
    store.record_event(repository, number, "fix_no_push", detail, at=now)
    if blocked:
        actions.block(repository, number, "worker_no_progress")
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · blocked · no push"
        )
        return "blocked: worker_no_progress"
    github.post_pr_comment(
        repository, number, f"GitKeeper autopilot fix · {model} · failed · no push"
    )
    return f"no push by {_short(model)}"
