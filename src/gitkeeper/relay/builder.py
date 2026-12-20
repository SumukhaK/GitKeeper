"""Owner-triggered builder: claim one task, run one worker, open one PR, stop."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from functools import partial

from gitkeeper.relay import ladder, live_steps
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, run_opencode
from gitkeeper.relay.prompts import builder_addendum
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.worker import run_worker

_CLAIM = "builder_claim/"
_MAX_BODY = 60_000  # GitHub refuses a body over 65,536 characters


def claim(store, repository: str) -> dict | None:
    """The build running for this repository; outcomes live in the event log, not here."""
    raw = store.get_setting(_CLAIM + repository, "")
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def reset_claim(store, repository: str) -> None:
    """Release the claim: after every build, and at startup, when no build can be running."""
    store.set_setting(_CLAIM + repository, "")


def _pr_body(task: NextTask, model: str, head: str, reply: str) -> str:
    """Use the What changed and Verification sections the prompt asked the worker for."""
    sections = reply[reply.find("## What changed") :] if "## What changed" in reply else reply
    if not sections.partition("## Verification")[2].strip():
        sections = (
            f"## What changed\n{task.title}\n\n## Verification\nThe worker sent no proof; "
            f"rely on CI and the review.\n\n{reply.replace('## Verification', '').strip()[-600:]}"
        ).rstrip()
    return (
        f"## Linked issue\nCloses #{task.number}\n\n{sections[:_MAX_BODY]}\n\n"
        f"Built by GitKeeper with {model} at {head}."
    )


def _live_runner(runner, repo, num, title):
    def run_model(argv, **kwargs):
        live_steps.begin(
            "builder",
            kind="build",
            model=argv[argv.index("-m") + 1],
            repository=repo,
            number=num,
            title=title,
        )
        return runner(argv, on_step=partial(live_steps.step, "builder"), **kwargs)

    return run_model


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
    clock: Callable[[], datetime] | None = None,
) -> str:
    repository, number = task.repository, task.number
    tick = clock or (lambda: now)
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
    branch = task.branch
    base = github.integration_branch(repository)
    if branch == base:
        raise ValueError("the builder branch must differ from its base branch")

    claimed = {"number": number, "branch": branch, "started_at": now.isoformat()}
    store.set_setting(_CLAIM + repository, json.dumps(claimed))
    store.record_event(repository, number, "builder_start", branch, at=now)
    try:
        worktree, base_sha = workspace.prepare_new(repository, branch, base)
        message = f"{task.prompt}\n\n{builder_addendum(branch, base)}"

        run_model = _live_runner(runner, repository, number, task.title)
        model, output, failure = run_worker(
            store,
            repository,
            number,
            models,
            message,
            worktree,
            run_model,
            config.autopilot,
            now,
            notify,
            action="building",
            kind="build",
            output_kind="builder_output",
            paused=paused,
            clock=tick,
        )
        at = tick()
        if model is None:
            if failure == "paused":
                return "paused"
            reason = failure or "no worker ran"
            store.record_event(repository, number, "builder_failed", reason[-800:], at=at)
            return f"failed: {reason}"

        head = workspace.head(worktree)
        if head == base_sha:
            store.record_event(
                repository, number, "builder_no_commit", f"{model}: {output[-700:]}", at=at
            )
            return f"no commit: {(output or 'the worker said nothing').splitlines()[-1][:200]}"

        workspace.push(worktree, branch)
        url = github.create_pull_request(
            repository,
            title=f"#{number} {task.title}",
            body=_pr_body(task, model, head, output),
            head=branch,
            base=base,
        )
        store.record_event(repository, number, "builder_pr", url, at=at)
        return f"opened {url}"
    except Exception as error:
        store.record_event(repository, number, "builder_failed", str(error)[-800:], at=tick())
        raise
    finally:
        live_steps.end("builder")
        reset_claim(store, repository)
