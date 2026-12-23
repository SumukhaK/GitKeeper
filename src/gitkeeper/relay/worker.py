"""One worker ladder pass shared by fixes and the owner-triggered builder."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from gitkeeper.relay import ladder
from gitkeeper.relay.opencode import INTERRUPTED, RunResult, build_argv
from gitkeeper.relay.worker_token import worker_environment


def run_worker(
    store,
    repository: str,
    number: int,
    models,
    message: str,
    worktree,
    runner: Callable[..., RunResult],
    autopilot,
    now: datetime,
    notify: Callable[[str], None],
    *,
    action: str = "fixing",
    kind: str = "fix",
    output_kind: str = "worker_output",
    paused: Callable[[], bool] | None = None,
    environment: Callable[[], dict[str, str] | None] = worker_environment,
    clock: Callable[[], datetime] | None = None,
) -> tuple[str | None, str, str]:
    """Try each worker once; return (model, output, failure).

    When the owner stopped the run, failure is "paused" (between two models) or "interrupted"
    (during one), and output says why the model before it failed, if one did.
    """
    tick = clock or (lambda: now)
    env = environment()
    extra = {} if env is None else {"env": env}
    if env is None:
        notify(f"#{number}: no worker token saved; workers use your own GitHub login")
    tried: set[str] = set()
    failure = earlier = ""
    while True:
        at = tick()
        if paused is not None and paused():
            return None, earlier, "paused"
        candidate = ladder.next_model(
            [m for m in models if m not in tried], store.resting_models(at), at
        )
        if candidate is None:
            return None, "", failure
        tried.add(candidate)
        notify(f"#{number}: {action} with {ladder.short_name(candidate)}")
        argv = build_argv(candidate, message, directory=str(worktree), auto=True)
        result = runner(
            argv,
            timeout_s=autopilot.fix_timeout_s,
            limit_patterns=autopilot.limit_patterns,
            **extra,
        )
        at = tick()
        store.record_run_usage(
            at, repository, number, kind, candidate, result.usage, result.error_kind
        )
        if result.error_kind == INTERRUPTED:
            return None, earlier, INTERRUPTED
        if result.error_kind == "limit":
            failure = earlier = f"{ladder.short_name(candidate)}: {result.raw_error or 'limit'}"
            ladder.on_result(store, candidate, result, at, autopilot.retry_after_minutes)
            continue
        if result.error_kind != "none":
            failure = result.raw_error or result.text or "worker error"
            earlier = f"{ladder.short_name(candidate)}: {failure}"
            store.record_event(
                repository,
                number,
                output_kind,
                earlier[-800:],
                at=at,
            )
            continue
        store.set_last_model(repository, number, candidate)
        return candidate, (result.text or "").strip(), ""
