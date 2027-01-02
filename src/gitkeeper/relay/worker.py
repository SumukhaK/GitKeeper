"""One worker ladder pass shared by fixes and the owner-triggered builder."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from shutil import which

from gitkeeper.relay import ladder, process
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.engine import Engine, Run, RunResult
from gitkeeper.relay.engines import engine_for
from gitkeeper.relay.opencode import INTERRUPTED
from gitkeeper.relay.run_archive import record_run
from gitkeeper.relay.worker_token import worker_environment

_INDEX_TIMEOUT_S = 120


def _index_for_cgrep(folder: Path) -> str:
    """Index `folder` when cgrep is installed; return why it failed, or "".

    The index cgrep builds by itself on a first search finds nothing, and only --force repairs it.
    """
    cgrep = which("cgrep")
    if cgrep is None:
        return ""
    argv = [cgrep, "index", "--force"]
    try:
        done = process.run(
            argv, cwd=folder, capture_output=True, text=True, timeout=_INDEX_TIMEOUT_S
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    return (done.stderr.strip()[-200:] or f"exit {done.returncode}") if done.returncode else ""


def _keep_installs_out(env: Mapping[str, str], folder: Path) -> dict[str, str]:
    """A worker shares the owner's Python: pip may only install into a virtual environment."""
    env = {**env, "PIP_REQUIRE_VIRTUALENV": "1"}
    source = folder / "src"
    if source.is_dir():
        paths = (str(source), env.get("PYTHONPATH", ""))
        env["PYTHONPATH"] = os.pathsep.join(filter(None, paths))
    return env


def error_line(result: RunResult) -> str:
    """The last line of a run's error: the rest is OpenCode's log, which stays in the archive."""
    lines = result.raw_error.strip().splitlines()
    return lines[-1] if lines else "no error message"


def _gave_up(name: str, result: RunResult, timeout_s: int) -> str:
    """Why the next model takes over. The error itself stays in the store: it can quote a reply."""
    if result.error_kind == "limit":
        return f"{name} is at its limit or can't be used"
    if result.raw_error == "timeout":
        return f"{name} ran out of time after {timeout_s // 60} min"
    return f"{name} ended without a result"


def _announce(notify, number: int, *lines: str) -> None:
    for line in filter(None, lines):
        notify(f"#{number}: {line}")


def run_worker(
    store,
    repository: str,
    number: int,
    models,
    message: str,
    worktree,
    engine: Engine,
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
    problems: ProblemRecorder | None = None,
    on_model: Callable[[str], None] = lambda _: None,
    on_step: Callable[..., None] | None = None,
) -> tuple[str | None, str, str]:
    """Try each worker once; return (model, output, failure).

    When the owner stopped the run, failure is "paused" (between two models) or "interrupted"
    (during one), and output says why the model before it failed, if one did.
    """
    tick = clock or (lambda: now)
    env = environment()
    if env is None:
        notify(f"#{number}: no worker token saved; workers use your own GitHub login")
        env = os.environ
    env = _keep_installs_out(env, Path(worktree))
    problem = _index_for_cgrep(Path(worktree))
    if problem:
        notify(f"#{number}: cgrep could not index the folder: {problem}")
    tried: set[str] = set()
    failure = earlier = code = why_next = ""
    cause = "no worker ran"
    while True:
        at = tick()
        if paused is not None and paused():
            return None, earlier, "paused"
        candidate = ladder.next_model(
            [m for m in models if m not in tried], store.resting_models(at), at
        )
        if candidate is None:
            if failure or kind == "build":
                (problems or ProblemRecorder(store)).record(
                    kind,
                    reason=cause,
                    repository=repository,
                    number=number,
                    severity="stopped" if kind == "build" else "warning",
                    code=code,
                    otherwise="builder.failed" if kind == "build" else "worker.failed",
                    since=now,
                )
            return None, "", failure
        tried.add(candidate)
        _announce(notify, number, why_next, f"{action} with {ladder.short_name(candidate)}")
        on_model(candidate)
        runs_on, model = engine_for(candidate, engine)
        request = Run(
            model=model,
            message=message,
            directory=Path(worktree),
            timeout_s=autopilot.fix_timeout_s,
            limit_patterns=(*autopilot.limit_patterns, *runs_on.extra_limit_patterns),
            env=env,
        )
        result = runs_on.run(request, on_step)
        started, at = at, tick()
        record_run(store, kind, repository, number, candidate, result.argv, result, started, at)
        if result.error_kind == INTERRUPTED:
            return None, earlier, INTERRUPTED
        why_next = _gave_up(ladder.short_name(candidate), result, autopilot.fix_timeout_s)
        if result.error_kind == "limit":
            failure = earlier = f"{ladder.short_name(candidate)}: {result.raw_error or 'limit'}"
            gone = "model not found" in result.raw_error.lower()
            code, cause = "" if gone else "model.limit", error_line(result)
            ladder.on_result(store, candidate, result, at, autopilot.retry_after_minutes)
            continue
        if result.error_kind != "none":
            code, cause = "", error_line(result)
            # The status line goes to the log and to bug reports, so it has no model reply.
            failure = result.raw_error or cause
            name = ladder.short_name(candidate)
            earlier = f"{name}: {failure}"
            detail = f"{name}: {result.raw_error or result.text or cause}"[-800:]
            store.record_event(repository, number, output_kind, detail, at=at)
            continue
        store.set_last_model(repository, number, candidate)
        return candidate, (result.text or "").strip(), ""
