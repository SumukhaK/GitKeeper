"""One autopilot fix run: run the worker ladder on a worktree and check for a new head."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial

from gitkeeper.relay import ladder, live_steps
from gitkeeper.relay.check_outcome import check_outcome
from gitkeeper.relay.config import Config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.engine import Engine
from gitkeeper.relay.opencode import INTERRUPTED, OpenCodeEngine
from gitkeeper.relay.prompts import autopilot_push_addendum
from gitkeeper.relay.state import Phase, unreviewed
from gitkeeper.relay.worker import run_worker
from gitkeeper.relay.workspace import BranchMovedOn, PushRefused, WorkspaceError

NO_PUSH_REST_MINUTES = 10
_SIZE_CAP = re.compile(r"BLOCKED: size_cap ([0-9]+/[0-9]+)")


def _prompt(actions, record) -> str:
    if record.phase is Phase.changes_requested:
        return actions.changes_prompt(record.repository, record.number)
    if record.phase is Phase.ci_failed:
        return actions.ci_fix_prompt(record.repository, record.number)
    raise ValueError(f"fix is not allowed from {record.phase.value}")


def _size_cap(output: str) -> str:
    """The "<measured>/<limit>" a worker reports on its last line, or "" when it reports none."""
    lines = output.strip().splitlines()
    match = _SIZE_CAP.fullmatch(lines[-1].strip()) if lines else None
    return match.group(1) if match else ""


def _no_push_before(store, repository: str, number: int, detail: str) -> bool:
    """True when this head and phase already had a run without a push since the last Reset."""
    return store.count_events(repository, number, "fix_no_push", detail, after="owner_reset") >= 1


def _checks_outcome(actions, github, repository: str, number: int, head_sha: str) -> str:
    """The poller's outcome for the required checks of one commit now."""
    required = tuple(actions.required_checks[repository])
    state = github.get_check_state(repository, number, head_sha, required)
    return check_outcome(state)


def _waiting_for_checks(outcome: str) -> str:
    if outcome == "passed":
        return "waiting for GitKeeper to read the passing checks"
    return "waiting for the checks to finish"


def _checks_waiting(actions, github, record) -> str:
    """The waiting line when a failing-check fix is no longer needed, "" when it is."""
    if record.phase is not Phase.ci_failed:
        return ""
    outcome = _checks_outcome(actions, github, record.repository, record.number, record.head_sha)
    if outcome not in ("passed", "pending"):
        return ""
    return _waiting_for_checks(outcome)


def _without_a_push(
    actions,
    store,
    github,
    record,
    before,
    after,
    model: str,
    output: str,
    at: datetime,
    report,
    wake_poller,
) -> str:
    """Handle a run that pushed nothing; a better description earns the next review."""
    repository, number = record.repository, record.number
    if record.phase is Phase.changes_requested and after.body != before.body:
        store.put(unreviewed(replace(record, phase=Phase.awaiting_verdict, reviewed_sha=None)))
        wake_poller()
        return f"description updated by {ladder.short_name(model)}"
    if output:
        store.record_event(
            repository, number, "fix_output", f"{ladder.short_name(model)}: {output}"[-800:], at=at
        )
    detail = f"{record.head_sha} {record.phase.value}"
    blocked = _no_push_before(store, repository, number, detail)
    store.record_event(repository, number, "fix_no_push", detail, at=at)
    tail = f"\n\n{output[-600:]}" if output else ""
    size_cap = _size_cap(output)
    if size_cap:
        actions.block(repository, number, f"size_cap: {size_cap}")
        report(reason=f"size_cap: {size_cap}")
        github.post_pr_comment(
            repository,
            number,
            f"GitKeeper autopilot fix · {model} · blocked · size_cap {size_cap}{tail}",
        )
        return f"blocked: size_cap {size_cap}"
    if blocked:
        actions.block(repository, number, "worker_no_progress")
        report(reason="worker_no_progress")
        github.post_pr_comment(
            repository, number, f"GitKeeper autopilot fix · {model} · blocked · no push{tail}"
        )
        return "blocked: worker_no_progress"
    store.rest_model(model, at + timedelta(minutes=NO_PUSH_REST_MINUTES))
    github.post_pr_comment(
        repository, number, f"GitKeeper autopilot fix · {model} · failed · no push{tail}"
    )
    return f"no push by {ladder.short_name(model)}"


def _pushed(
    store, github, problems, repository: str, number: int, model: str, head_sha: str, wake
) -> str:
    github.post_pr_comment(
        repository, number, f"GitKeeper autopilot fix · {model} · pushed · {head_sha}"
    )
    store.finish_step(repository)
    problems.settle(repository, number)
    wake()
    return f"pushed by {ladder.short_name(model)}"


def _moved_on(model: str, reason: str = "the branch moved on") -> str:
    return f"not pushed by {ladder.short_name(model)}: {reason}"


def fix_once(*args, **kwargs) -> str:
    try:
        return _fix_once(*args, **kwargs)
    finally:
        live_steps.end("reviewer")


def _no_result(store, repository: str, number: int, failure: str, at: datetime) -> str:
    if failure == INTERRUPTED:
        return "fix stopped"
    store.record_event(repository, number, "fix_failed", failure[-800:], at=at)
    return f"fix failed: {failure}"


def _finish_fix(
    actions,
    store,
    workspace,
    github,
    record,
    pr,
    worktree,
    model: str,
    output: str,
    at: datetime,
    report,
    wake_poller,
    problems,
) -> str:
    """Handle a finished run: push local commits, accept a model push, or report no push."""
    repository, number = record.repository, record.number
    after = github.get_pr_details(repository, number)
    pushed = after.head_sha
    head = workspace.head(worktree)
    if head not in (pr.head_sha, pushed) and not _size_cap(output):
        try:
            if not workspace.on_branch(worktree, pr.head_ref, head):
                workspace.push(worktree, pr.head_ref)
                pushed = head
        except BranchMovedOn:
            return _moved_on(model)
        except WorkspaceError as error:
            problems.record(
                "fix", error, repository=repository, number=number, severity="warning", since=at
            )
            return _without_a_push(
                actions,
                store,
                github,
                record,
                pr,
                pr,
                model,
                str(error)
                if isinstance(error, PushRefused)
                else "GitKeeper could not push the commit.",
                at,
                report,
                wake_poller,
            )
    if pushed != pr.head_sha:
        return _pushed(store, github, problems, repository, number, model, pushed, wake_poller)

    waiting = _checks_waiting(actions, github, record)
    if waiting:
        wake_poller()
        return waiting
    return _without_a_push(
        actions, store, github, record, pr, after, model, output, at, report, wake_poller
    )


def _fix_once(
    actions,
    store,
    workspace,
    github,
    repository: str,
    number: int,
    *,
    config: Config,
    engine: Engine | None = None,
    now: datetime,
    progress: Callable[[str], None] | None = None,
    clock: Callable[[], datetime] | None = None,
    on_push: Callable[[], None] | None = None,
    problems: ProblemRecorder | None = None,
) -> str:
    autopilot = config.autopilot
    tick = clock or (lambda: now)
    notify = progress or (lambda _: None)
    wake_poller = on_push or (lambda: None)
    problems = problems or ProblemRecorder(store)
    models = ladder.worker_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return ladder.waiting("worker", store, models, now)

    record = store.get(repository, number)
    waiting = _checks_waiting(actions, github, record)
    if waiting:
        return waiting
    prompt = _prompt(actions, record)
    pr = github.get_pr_details(repository, number)
    if pr.head_sha != record.head_sha:
        # The stored review or CI result is for an older commit: the next poll replaces it.
        return "waiting for GitKeeper to read the new commit"
    worktree = workspace.prepare(repository, number, pr.head_ref, pr.head_sha)
    message = f"{prompt}\n\n{autopilot_push_addendum(pr.head_ref)}"

    store.record_event(repository, number, "fix_start", pr.head_sha, at=now)
    kind = "fix_ci" if record.phase is Phase.ci_failed else "fix"

    model, output, failure = run_worker(
        store,
        repository,
        number,
        models,
        message,
        worktree,
        engine or OpenCodeEngine(),
        autopilot,
        now,
        notify,
        output_kind="fix_output",
        clock=tick,
        problems=problems,
        on_model=lambda model: live_steps.begin_run(
            "reviewer", kind, model, repository, number, record.title
        ),
        on_step=partial(live_steps.step, "reviewer"),
    )
    at = tick()

    report = partial(
        problems.record,
        "fix",
        repository=repository,
        number=number,
        severity="stopped",
        code="worker.no_push",
        since=now,
    )

    if model is None:
        if failure:
            return _no_result(store, repository, number, failure, at)
        waiting = _checks_waiting(actions, github, record)
        if waiting:
            wake_poller()
            return waiting
        detail = f"{pr.head_sha} {record.phase.value}"
        blocked = _no_push_before(store, repository, number, detail)
        store.record_event(repository, number, "fix_no_push", detail, at=at)
        if blocked:
            actions.block(repository, number, "worker_no_progress")
            report(reason="worker_no_progress")
            return "blocked: worker_no_progress"
        return ladder.waiting("worker", store, models, at)

    return _finish_fix(
        actions,
        store,
        workspace,
        github,
        record,
        pr,
        worktree,
        model,
        output,
        at,
        report,
        wake_poller,
        problems,
    )
