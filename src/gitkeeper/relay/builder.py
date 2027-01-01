"""Owner-triggered builder: claim one task, run one worker, open one PR, stop."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from functools import partial

from gitkeeper.relay import ladder, live_steps
from gitkeeper.relay.config import Config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.engine import Engine
from gitkeeper.relay.opencode import INTERRUPTED, OpenCodeEngine
from gitkeeper.relay.prompts import builder_addendum
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.worker import run_worker

_CLAIM = "builder_claim/"
_MAX_RESUMES = 2  # in a row, so a bad attempt can't stick for ever
_MAX_BODY = 60_000  # GitHub refuses a body over 65,536 characters
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_NO_PROOF = "<!-- The worker sent no proof. Put the command and its output here. -->"


def claim(store, repository: str) -> dict | None:
    """The build running for this repository; outcomes live in the event log, not here."""
    raw = store.get_setting(_CLAIM + repository, "")
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def reset_claim(store, repository: str) -> None:
    """Release the claim after a build."""
    store.set_setting(_CLAIM + repository, "")


def end_cut_off_build(store, repository: str, problems: ProblemRecorder | None = None) -> None:
    """At startup no build can be running, so a claim is one that GitKeeper's exit cut off."""
    claimed = claim(store, repository) or {}
    number = claimed.get("number")
    if isinstance(number, int) and not store.build_ended(repository, number):
        started = ""
        with suppress(TypeError, ValueError):
            at = datetime.fromisoformat(claimed.get("started_at"))
            started = f" (started {at.astimezone():%Y-%m-%d %H:%M})"
        reason = f"GitKeeper closed while this build was running{started}."
        store.record_event(repository, number, "builder_failed", reason)
        _failed(problems or ProblemRecorder(store), repository, number, reason=reason)
    reset_claim(store, repository)


def _failed(problems: ProblemRecorder, repository: str, number: int, *args, **kwargs) -> None:
    problems.record(
        "build",
        *args,
        repository=repository,
        number=number,
        severity="stopped",
        otherwise="builder.failed",
        **kwargs,
    )


def _pr_body(task: NextTask, model: str, head: str, reply: str) -> str:
    """The worker's What changed and Verification sections, or a body the PR rules refuse."""
    linked = f"## Linked issue\nCloses #{task.number}"
    byline = f"Built by GitKeeper with {model} at {head}."
    sections = reply[reply.find("## What changed") :] if "## What changed" in reply else reply
    if _COMMENT.sub("", sections.partition("## Verification")[2]).strip():
        return f"{linked}\n\n{sections[:_MAX_BODY]}\n\n{byline}"
    said = _COMMENT.sub("", sections)
    for heading in ("## What changed", "## Verification"):
        said = said.replace(heading, "")
    parts = (
        linked,
        f"## What changed\n{task.title}",
        "**The worker sent no proof that this works.**",
        said.strip()[-600:],
        byline,  # Not under Verification: any text there passes for proof.
        f"## Verification\n{_NO_PROOF}",
    )
    return "\n\n".join(part for part in parts if part)


def _resumes_key(task: NextTask) -> str:
    return f"builder_resumes/{task.repository}#{task.number}"


def _open_folder(store, workspace, task: NextTask, base: str, notify, now: datetime):
    """The build folder as (path, base sha, resumed); counts how often a task was resumed."""
    resumes = int(store.get_setting(_resumes_key(task), "0"))
    worktree, base_sha, resumed = workspace.prepare_new(
        task.repository,
        task.branch,
        base,
        resume=resumes < _MAX_RESUMES,
        progress=lambda line: notify(f"#{task.number}: {line}"),
    )
    store.set_setting(_resumes_key(task), str(resumes + 1 if resumed else 0))
    if resumed:
        notify(f"#{task.number}: carrying on from the last build's files")
        store.record_event(task.repository, task.number, "builder_resumed", task.branch, at=now)
    return worktree, base_sha, resumed


def build_once(
    task: NextTask,
    store,
    workspace,
    github,
    *,
    config: Config,
    engine: Engine | None = None,
    now: datetime,
    progress: Callable[[str], None] | None = None,
    paused: Callable[[], bool] | None = None,
    clock: Callable[[], datetime] | None = None,
    problems: ProblemRecorder | None = None,
) -> str:
    repository, number = task.repository, task.number
    problems = problems or ProblemRecorder(store)
    tick = clock or (lambda: now)
    notify = progress or (lambda _: None)
    if paused is not None and paused():
        return "paused"
    if claim(store, repository) is not None:
        return "already building"
    models = ladder.worker_models(config, store)
    if reason := ladder.no_builds(models, store):
        return reason
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return "waiting: all worker models resting"
    branch = task.branch
    base = github.integration_branch(repository)
    if branch == base:
        raise ValueError("the builder branch must differ from its base branch")

    claimed = {"number": number, "branch": branch, "started_at": now.isoformat()}
    store.set_setting(_CLAIM + repository, json.dumps(claimed))
    store.record_event(repository, number, "builder_start", branch, at=now)
    try:
        worktree, base_sha, resumed = _open_folder(store, workspace, task, base, notify, now)
        message = f"{task.prompt}\n\n{builder_addendum(branch, base, resumed=resumed)}"
        model, output, failure = run_worker(
            store,
            repository,
            number,
            models,
            message,
            worktree,
            engine or OpenCodeEngine(),
            config.autopilot,
            now,
            notify,
            action="building",
            kind="build",
            output_kind="builder_output",
            paused=paused,
            clock=tick,
            problems=problems,
            on_model=lambda model: live_steps.begin_run(
                "builder", "build", model, repository, number, task.title
            ),
            on_step=partial(live_steps.step, "builder"),
        )
        at = tick()
        if model is None:
            if failure in ("paused", INTERRUPTED):
                # `output` is why the model before the stop failed, if one did.
                detail = f"Stopped by you · {output}" if output else "Stopped by you"
                store.record_event(repository, number, "builder_stopped", detail[-800:], at=at)
                return f"stopped: {output}" if output else "stopped"
            reason = failure or "no worker ran"
            store.record_event(repository, number, "builder_failed", reason[-800:], at=at)
            return f"failed: {reason}"

        head = workspace.head(worktree)
        if head == base_sha:
            last = (output or "the worker said nothing").splitlines()[-1][:200]
            status = f"no commit: {last}"
            detail = f"{status}\n{model}: {output[-700:]}"
            store.record_event(repository, number, "builder_no_commit", detail, at=at)
            _failed(problems, repository, number, reason="no commit", since=now)
            return status

        workspace.push(worktree, branch)
        url = github.create_pull_request(
            repository,
            title=f"#{number} {task.title}",
            body=_pr_body(task, model, head, output),
            head=branch,
            base=base,
        )
        store.set_setting(_resumes_key(task), "0")
        store.record_event(repository, number, "builder_pr", url, at=at)
        store.finish_step(repository)
        problems.settle(repository, number)
        return f"opened {url}"
    except Exception as error:
        store.record_event(repository, number, "builder_failed", str(error)[-800:], at=tick())
        _failed(problems, repository, number, error, since=now)
        raise
    finally:
        live_steps.end("builder")
        reset_claim(store, repository)
