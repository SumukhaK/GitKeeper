"""One worker ladder pass shared by fixes and the owner-triggered builder."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from gitkeeper.relay import ladder
from gitkeeper.relay.opencode import RunResult, build_argv
from gitkeeper.relay.worker_token import worker_environment


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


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
) -> tuple[str | None, str, str]:
    """Try each worker once; return (model, output, failure)."""
    env = environment()
    extra = {} if env is None else {"env": env}
    if env is None:
        notify(f"#{number}: no worker token saved; workers use your own GitHub login")
    tried: set[str] = set()
    failure = ""
    while True:
        if paused is not None and paused():
            return None, "", "paused"
        candidate = ladder.next_model(
            [m for m in models if m not in tried], store.resting_models(now), now
        )
        if candidate is None:
            return None, "", failure
        tried.add(candidate)
        notify(f"#{number}: {action} with {_short(candidate)}")
        argv = build_argv(candidate, message, directory=str(worktree), auto=True)
        result = runner(
            argv,
            timeout_s=autopilot.fix_timeout_s,
            limit_patterns=autopilot.limit_patterns,
            **extra,
        )
        store.record_run_usage(
            now, repository, number, kind, candidate, result.usage, result.error_kind
        )
        if result.error_kind == "limit":
            ladder.on_result(store, candidate, result, now, autopilot.retry_after_minutes)
            continue
        if result.error_kind != "none":
            failure = result.raw_error or result.text or "worker error"
            store.record_event(
                repository,
                number,
                output_kind,
                f"{_short(candidate)}: {failure}"[-800:],
                at=now,
            )
            continue
        store.set_last_model(repository, number, candidate)
        return candidate, (result.text or "").strip(), ""
