"""One autopilot fix run: run the worker ladder on a worktree and check for a new head."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from gitkeeper.relay import ladder
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, build_argv, run_opencode
from gitkeeper.relay.prompts import autopilot_push_addendum
from gitkeeper.relay.state import Phase

NO_PUSH_REST_MINUTES = 10


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


def _waiting(store, models, now: datetime) -> str:
    resting = store.resting_models(now)
    until = min(resting[model] for model in models if model in resting)
    return f"waiting: all worker models resting until {until.astimezone():%H:%M}"


def _attempt_models(
    store, repository, number, models, message, worktree, runner, autopilot, now, notify
) -> tuple[str | None, str, str]:
    """Try each worker once; return (model, output, failure)."""
    tried: set[str] = set()
    failure = ""
    while True:
        candidate = ladder.next_model(
            [m for m in models if m not in tried], store.resting_models(now), now
        )
        if candidate is None:
            return None, "", failure
        tried.add(candidate)
        notify(f"#{number}: fixing with {_short(candidate)}")
        argv = build_argv(candidate, message, directory=str(worktree), auto=True)
        result = runner(
            argv, timeout_s=autopilot.fix_timeout_s, limit_patterns=autopilot.limit_patterns
        )
        if result.error_kind == "limit":
            ladder.on_result(store, candidate, result, now, autopilot.retry_after_minutes)
            continue
        if result.error_kind != "none":
            failure = result.raw_error or result.text or "worker error"
            store.record_event(
                repository,
                number,
                "fix_output",
                f"{_short(candidate)}: {failure}"[-800:],
                at=now,
            )
            continue
        store.set_last_model(repository, number, candidate)
        return candidate, (result.text or "").strip(), ""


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
) -> str:
    autopilot = config.autopilot
    notify = progress or (lambda _: None)
    models = ladder.worker_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return _waiting(store, models, now)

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

    model, output, failure = _attempt_models(
        store, repository, number, models, message, worktree, runner, autopilot, now, notify
    )

    if model is None:
        detail = f"{pr.head_sha} {record.phase.value}"
        blocked = store.count_events(repository, number, "fix_no_push", detail) >= 1
        store.record_event(repository, number, "fix_no_push", detail, at=now)
        if blocked:
            actions.block(repository, number, "worker_no_progress")
            return "blocked: worker_no_progress"
        return f"fix failed: {failure}" if failure else _waiting(store, models, now)

    new_head = github.get_pr_details(repository, number).head_sha
    if new_head != pr.head_sha:
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · pushed · {new_head}"
        )
        return f"pushed by {_short(model)}"

    if output:
        store.record_event(
            repository, number, "fix_output", f"{_short(model)}: {output}"[-800:], at=now
        )
    detail = f"{pr.head_sha} {record.phase.value}"
    blocked = store.count_events(repository, number, "fix_no_push", detail) >= 1
    store.record_event(repository, number, "fix_no_push", detail, at=now)
    tail = f"\n\n{output[-600:]}" if output else ""
    if blocked:
        actions.block(repository, number, "worker_no_progress")
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · blocked · no push{tail}"
        )
        return "blocked: worker_no_progress"
    store.rest_model(model, now + timedelta(minutes=NO_PUSH_REST_MINUTES))
    github.post_pr_comment(
        repository, number, f"GitKeeper autopilot fix · {model} · failed · no push{tail}"
    )
    return f"no push by {_short(model)}"
