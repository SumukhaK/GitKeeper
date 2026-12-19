"""One autopilot fix run: run the worker ladder on a worktree and check for a new head."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from gitkeeper.relay import ladder
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, run_opencode
from gitkeeper.relay.prompts import autopilot_push_addendum
from gitkeeper.relay.state import Phase
from gitkeeper.relay.worker import run_worker

NO_PUSH_REST_MINUTES = 10


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


def _waiting(store, models, now: datetime) -> str:
    resting = store.resting_models(now)
    until = min(resting[model] for model in models if model in resting)
    return f"waiting: all worker models resting until {until.astimezone():%H:%M}"


def _prompt(actions, record) -> str:
    if record.phase is Phase.changes_requested:
        return actions.changes_prompt(record.repository, record.number)
    if record.phase is Phase.ci_failed:
        return actions.ci_fix_prompt(record.repository, record.number)
    raise ValueError(f"fix is not allowed from {record.phase.value}")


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
    progress: Callable[[str], None] | None = None,
    clock: Callable[[], datetime] | None = None,
    on_push: Callable[[], None] | None = None,
) -> str:
    autopilot = config.autopilot
    tick = clock or (lambda: now)
    notify = progress or (lambda _: None)
    wake_poller = on_push or (lambda: None)
    models = ladder.worker_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return _waiting(store, models, now)

    record = store.get(repository, number)
    prompt = _prompt(actions, record)
    pr = github.get_pr_details(repository, number)
    if pr.head_sha != record.head_sha:
        # The stored review or CI result is for an older commit: the next poll replaces it.
        return "waiting for GitKeeper to read the new commit"
    worktree = workspace.prepare(repository, number, pr.head_ref, pr.head_sha)
    message = f"{prompt}\n\n{autopilot_push_addendum(pr.head_ref)}"

    model, output, failure = run_worker(
        store,
        repository,
        number,
        models,
        message,
        worktree,
        runner,
        autopilot,
        now,
        notify,
        output_kind="fix_output",
        clock=tick,
    )
    at = tick()

    if model is None:
        if failure:
            store.record_event(repository, number, "fix_failed", failure[-800:], at=at)
            return f"fix failed: {failure}"
        detail = f"{pr.head_sha} {record.phase.value}"
        blocked = store.count_events(repository, number, "fix_no_push", detail) >= 1
        store.record_event(repository, number, "fix_no_push", detail, at=at)
        if blocked:
            actions.block(repository, number, "worker_no_progress")
            return "blocked: worker_no_progress"
        return _waiting(store, models, at)

    new_head = github.get_pr_details(repository, number).head_sha
    if new_head != pr.head_sha:
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · pushed · {new_head}"
        )
        wake_poller()
        return f"pushed by {_short(model)}"

    if output:
        store.record_event(
            repository, number, "fix_output", f"{_short(model)}: {output}"[-800:], at=at
        )
    detail = f"{pr.head_sha} {record.phase.value}"
    blocked = store.count_events(repository, number, "fix_no_push", detail) >= 1
    store.record_event(repository, number, "fix_no_push", detail, at=at)
    tail = f"\n\n{output[-600:]}" if output else ""
    if blocked:
        actions.block(repository, number, "worker_no_progress")
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · blocked · no push{tail}"
        )
        return "blocked: worker_no_progress"
    store.rest_model(model, at + timedelta(minutes=NO_PUSH_REST_MINUTES))
    github.post_pr_comment(
        repository, number, f"GitKeeper autopilot fix · {model} · failed · no push{tail}"
    )
    return f"no push by {_short(model)}"
