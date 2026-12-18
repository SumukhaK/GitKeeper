"""One autopilot review: run the review ladder on a packet and record the verdict."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from gitkeeper.relay import ladder
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.opencode import RunResult, build_argv, run_opencode
from gitkeeper.relay.prompts import autopilot_review_addendum
from gitkeeper.relay.verdict import VerdictError, parse_asks, parse_verdict

AGENT = "gitkeeper-review"
MAX_FAILURES = 3
_ASK_STATUSES = frozenset({"done", "open", "waived"})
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
    models = ladder.review_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return _waiting(store, models, now)

    packet, head_sha = actions.pinned_review_packet(repository, number)

    def give_back(reason: str) -> bool:
        """Requeue the PR, or block it once this head has failed too often; True if blocked."""
        if store.get(repository, number).head_sha != head_sha:
            return False  # A new push already restarted the PR.
        store.record_event(repository, number, "review_failed", head_sha, at=now)
        if store.count_events(repository, number, "review_failed", head_sha) >= MAX_FAILURES:
            actions.block(repository, number, "review_failing")
            return True
        actions.review_failed(repository, number, reason)
        return False

    folder_root.mkdir(parents=True, exist_ok=True)
    prefix = f"{repository.replace('/', '__')}__pr{number}__"
    with TemporaryDirectory(prefix=prefix, dir=folder_root, ignore_cleanup_errors=True) as folder:
        argv_for = _prepare(Path(folder), packet)
        try:
            return _run_ladder(
                actions,
                store,
                repository,
                number,
                head_sha,
                models,
                argv_for,
                runner,
                config.autopilot,
                now,
                progress or (lambda _: None),
                give_back,
            )
        except Exception:
            give_back("review failed")
            raise


def _prepare(folder: Path, packet_text: str) -> Callable[..., list[str]]:
    """Write the packet and the read-only agent; return how to run a model on them."""
    packet = folder / "packet.md"
    packet.write_text(packet_text, encoding="utf-8")
    (folder / "opencode.json").write_text(
        json.dumps(review_agent_config(), indent=2), encoding="utf-8"
    )

    def argv_for(model: str, message: str | None = None) -> list[str]:
        return build_argv(
            model,
            autopilot_review_addendum() if message is None else message,
            directory=str(folder),
            files=(str(packet),),
            agent=AGENT,
        )

    return argv_for


@dataclass(frozen=True)
class _CallOutcome:
    result: RunResult | None = None
    status: str | None = None
    limited: bool = False


def _run_review_call(
    store,
    repository: str,
    number: int,
    model: str,
    argv: list[str],
    runner: Callable[..., RunResult],
    autopilot: AutopilotConfig,
    now: datetime,
    give_back: Callable[[str], bool],
) -> _CallOutcome:
    result = runner(
        argv,
        timeout_s=autopilot.review_timeout_s,
        limit_patterns=autopilot.limit_patterns,
    )
    store.record_run_usage(
        now, repository, number, "review", model, result.usage, result.error_kind
    )
    if result.error_kind == "limit":
        ladder.on_result(store, model, result, now, autopilot.retry_after_minutes)
        return _CallOutcome(limited=True)
    store.set_last_model(repository, number, model)
    if result.error_kind != "none":
        if give_back(f"{_short(model)} failed"):
            return _CallOutcome(status=f"blocked: review_failing ({result.raw_error})")
        return _CallOutcome(status=f"review failed on {_short(model)}: {result.raw_error}")
    return _CallOutcome(result=result)


def _ask_labels(numbers: tuple[int, ...]) -> str:
    return ", ".join(f"Ask {number}" for number in numbers)


def _asks_follow_up(expected: tuple[int, ...], reply: str) -> str:
    return (
        f"You left out the ASKS list. Reply with only the ASKS list for "
        f"{_ask_labels(expected)}: one line per ask, `N. done`, `N. open` or `N. waived`, "
        f"and nothing else. Answer for the review you wrote:\n\n{reply}"
    )


def _with_asks(reply: str, asks: tuple[tuple[int, str], ...]) -> str:
    """The reply with an ASKS block put just before its VERDICT line."""
    lines = reply.splitlines()
    verdict = max(i for i, line in enumerate(lines) if line.strip().startswith("VERDICT:"))
    block = ["ASKS:", *(f"{number}. {status}" for number, status in asks), ""]
    return "\n".join([*lines[:verdict], *block, *lines[verdict:]])


def _follow_up_asks(
    actions,
    store,
    repository: str,
    number: int,
    head_sha: str,
    model: str,
    expected: tuple[int, ...],
    result: RunResult,
    argv_for: Callable[..., list[str]],
    runner: Callable[..., RunResult],
    autopilot: AutopilotConfig,
    now: datetime,
    give_back: Callable[[str], bool],
) -> tuple[str | None, bool]:
    outcome = _run_review_call(
        store,
        repository,
        number,
        model,
        argv_for(model, _asks_follow_up(expected, result.text)),
        runner,
        autopilot,
        now,
        give_back,
    )
    if outcome.limited:
        return None, True
    if outcome.status is not None:
        return outcome.status, False
    assert outcome.result is not None
    follow_up = outcome.result
    try:
        asks = parse_asks(follow_up.text)
    except VerdictError as error:
        actions.block(repository, number, f"asks_invalid: {error}")
        return f"blocked: asks_invalid: {error}", False
    invalid_statuses = tuple(status for _number, status in asks if status not in _ASK_STATUSES)
    if invalid_statuses:
        detail = ", ".join(invalid_statuses)
        actions.block(repository, number, f"asks_invalid: invalid status {detail}")
        return f"blocked: asks_invalid: invalid status {detail}", False
    listed = [number for number, _status in asks]
    duplicates = tuple(sorted({number for number in listed if listed.count(number) > 1}))
    if duplicates:
        detail = _ask_labels(duplicates)
        actions.block(repository, number, f"asks_invalid: duplicate {detail}")
        return f"blocked: asks_invalid: duplicate {detail}", False
    missing = tuple(number for number in expected if number not in listed)
    if missing:
        detail = _ask_labels(missing)
        actions.block(repository, number, f"asks_missing: {detail}")
        return f"blocked: asks_missing: {detail}", False
    extra = tuple(sorted(number for number in listed if number not in expected))
    if extra:
        detail = _ask_labels(extra)
        actions.block(repository, number, f"asks_extra: {detail}")
        return f"blocked: asks_extra: {detail}", False
    combined = _with_asks(result.text, asks)
    try:
        combined_verdict = parse_verdict(combined)
        byline = f"GitKeeper autopilot review · {model} · {head_sha}"
        actions.submit_verdict(repository, number, combined, byline=byline, reviewed_sha=head_sha)
    except VerdictError as error:
        actions.block(repository, number, f"asks_invalid: {error}")
        return f"blocked: asks_invalid: {error}", False
    outcome = "approved" if combined_verdict.approved else "changes requested"
    return f"{outcome} by {_short(model)}", False


def _run_attempt(
    actions,
    store,
    repository: str,
    number: int,
    head_sha: str,
    model: str,
    expected: tuple[int, ...],
    argv_for: Callable[..., list[str]],
    runner: Callable[..., RunResult],
    autopilot: AutopilotConfig,
    now: datetime,
    give_back: Callable[[str], bool],
) -> tuple[str | None, bool]:
    outcome = _run_review_call(
        store,
        repository,
        number,
        model,
        argv_for(model),
        runner,
        autopilot,
        now,
        give_back,
    )
    if outcome.limited:
        return None, True
    if outcome.status is not None:
        return outcome.status, False
    assert outcome.result is not None
    result = outcome.result
    try:
        verdict = parse_verdict(result.text)
    except VerdictError:
        return None, False
    if expected and not verdict.asks:
        return _follow_up_asks(
            actions,
            store,
            repository,
            number,
            head_sha,
            model,
            expected,
            result,
            argv_for,
            runner,
            autopilot,
            now,
            give_back,
        )
    try:
        byline = f"GitKeeper autopilot review · {model} · {head_sha}"
        actions.submit_verdict(
            repository, number, result.text, byline=byline, reviewed_sha=head_sha
        )
    except VerdictError:
        return None, False
    outcome = "approved" if verdict.approved else "changes requested"
    return f"{outcome} by {_short(model)}", False


def _run_ladder(
    actions,
    store,
    repository: str,
    number: int,
    head_sha: str,
    models,
    argv_for: Callable[..., list[str]],
    runner: Callable[..., RunResult],
    autopilot: AutopilotConfig,
    now: datetime,
    notify: Callable[[str], None],
    give_back: Callable[[str], bool],
) -> str:
    remaining = tuple(models)
    unreadable = False
    expected = actions.expected_asks(repository, number)
    while True:
        model = ladder.next_model(remaining, store.resting_models(now), now)
        if model is None:
            break
        remaining = tuple(candidate for candidate in remaining if candidate != model)
        notify(f"#{number}: reviewing with {_short(model)}")
        for _attempt in range(2):
            status, limited = _run_attempt(
                actions,
                store,
                repository,
                number,
                head_sha,
                model,
                expected,
                argv_for,
                runner,
                autopilot,
                now,
                give_back,
            )
            if limited:
                break
            if status is not None:
                return status
            unreadable = True
    if unreadable:
        actions.block(repository, number, "review_unreadable")
        return "blocked: review_unreadable"
    actions.review_failed(repository, number, "all review models are resting")
    return _waiting(store, models, now)


def _waiting(store, models, now: datetime) -> str:
    resting = store.resting_models(now)
    until = min(resting[model] for model in models if model in resting)
    return f"waiting: all review models resting until {until.astimezone():%H:%M}"
