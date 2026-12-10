"""One autopilot review: run the review ladder on a packet and record the verdict."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

from gitkeeper.relay import ladder
from gitkeeper.relay.config import Config
from gitkeeper.relay.opencode import RunResult, build_argv, run_opencode
from gitkeeper.relay.prompts import autopilot_review_addendum
from gitkeeper.relay.verdict import VerdictError, parse_verdict

AGENT = "gitkeeper-review"
_DENY = ("edit", "bash", "task", "webfetch", "websearch", "skill", "external_directory")
_ALLOW = ("read", "glob", "grep")


def review_agent_config() -> dict:
    permission = dict.fromkeys(_DENY, "deny")
    permission.update(dict.fromkeys(_ALLOW, "allow"))
    return {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            AGENT: {
                "description": "GitKeeper autopilot reviewer: reads the packet, changes nothing.",
                "mode": "primary",
                "permission": permission,
            }
        },
    }


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


def review_once(
    actions,
    store,
    repository: str,
    number: int,
    *,
    config: Config,
    runner: Callable[..., RunResult] = run_opencode,
    now: datetime,
    folder_root: Path,
    progress: Callable[[str], None] | None = None,
) -> str:
    autopilot = config.autopilot
    notify = progress or (lambda _: None)
    models = ladder.review_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return _waiting(store, models, now)

    folder_root.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix=f"{repository.replace('/', '__')}__pr{number}__", dir=folder_root))
    packet = folder / "packet.md"
    packet_text, head_sha = actions.pinned_review_packet(repository, number)
    packet.write_text(packet_text, encoding="utf-8")
    (folder / "opencode.json").write_text(
        json.dumps(review_agent_config(), indent=2), encoding="utf-8"
    )

    while (model := ladder.next_model(models, store.resting_models(now), now)) is not None:
        notify(f"#{number}: reviewing with {_short(model)}")
        argv = build_argv(
            model,
            autopilot_review_addendum(),
            directory=str(folder),
            files=(str(packet),),
            agent=AGENT,
        )
        for _attempt in range(2):
            result = runner(
                argv, timeout_s=autopilot.review_timeout_s, limit_patterns=autopilot.limit_patterns
            )
            store.record_run_usage(
                now, repository, number, "review", model, result.usage, result.error_kind
            )
            if result.error_kind == "limit":
                ladder.on_result(store, model, result, now, autopilot.retry_after_minutes)
                break
            store.set_last_model(repository, number, model)
            if result.error_kind != "none":
                actions.review_failed(repository, number, f"{_short(model)} failed")
                return f"review failed on {_short(model)}: {result.raw_error}"
            try:
                verdict = parse_verdict(result.text)
            except VerdictError:
                continue
            byline = f"GitKeeper autopilot review · {model} · {head_sha}"
            actions.submit_verdict(
                repository, number, result.text, byline=byline, reviewed_sha=head_sha
            )
            outcome = "approved" if verdict.approved else "changes requested"
            return f"{outcome} by {_short(model)}"
        else:
            actions.block(repository, number, "review_unreadable")
            return "blocked: review_unreadable"
    actions.review_failed(repository, number, "all review models are resting")
    return _waiting(store, models, now)


def _waiting(store, models, now: datetime) -> str:
    resting = store.resting_models(now)
    until = min(resting[model] for model in models if model in resting)
    return f"waiting: all review models resting until {until.astimezone():%H:%M}"
