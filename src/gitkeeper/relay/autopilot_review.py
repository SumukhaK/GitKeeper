"""One autopilot review: run the review ladder on a packet and record the verdict."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from gitkeeper.relay import ladder, live_steps
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.explain import CODES
from gitkeeper.relay.opencode import INTERRUPTED, RunResult, build_argv, run_opencode
from gitkeeper.relay.prompts import autopilot_review_addendum
from gitkeeper.relay.run_archive import record_run
from gitkeeper.relay.verdict import (
    VerdictError,
    parse_follow_up_asks,
    parse_verdict,
)
from gitkeeper.relay.worker import error_line

AGENT = "gitkeeper-review"
MAX_FAILURES = 3
# What a review that was read and posted proves to be over.
_SETTLED = (
    *(code for code in CODES if code.startswith("review.")),
    "model.limit",
    "model.timeout",
    "github.stale_head",
    "github.unavailable",
)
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
    clock: Callable[[], datetime] | None = None,
    problems: ProblemRecorder | None = None,
) -> str:
    tick = clock or (lambda: now)
    problems = problems or ProblemRecorder(store)
    # Every problem of this review names the PR and the run it came from.
    report = partial(problems.record, "review", repository=repository, number=number, since=now)
    models = ladder.review_models(config, store)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return ladder.waiting("review", store, models, now)

    packet, head_sha = actions.pinned_review_packet(repository, number)

    def give_back(reason: str, error: str = "") -> bool:
        """Requeue the PR, or block it once this head has failed too often; True if blocked."""
        if store.get(repository, number).head_sha != head_sha:
            return False  # A new push already restarted the PR.
        store.record_event(repository, number, "review_failed", head_sha, at=tick())
        if store.count_events(repository, number, "review_failed", head_sha) >= MAX_FAILURES:
            actions.block(repository, number, "review_failing")
            detail = f"{reason}: {error}" if error else reason
            report(reason=detail, code="review.failing", severity="stopped")
            return True
        actions.review_failed(repository, number, reason)
        return False

    folder_root.mkdir(parents=True, exist_ok=True)
    prefix = f"{repository.replace('/', '__')}__pr{number}__"
    with TemporaryDirectory(prefix=prefix, dir=folder_root, ignore_cleanup_errors=True) as folder:
        argv_for = _prepare(Path(folder), packet)
        try:
            review = _Review(
                actions=actions,
                store=store,
                repository=repository,
                number=number,
                head_sha=head_sha,
                expected=actions.expected_asks(repository, number),
                argv_for=argv_for,
                runner=runner,
                autopilot=config.autopilot,
                notify=progress or (lambda _: None),
                give_back=give_back,
                tick=tick,
                report=report,
                settle=partial(problems.resolve, *_SETTLED, repository=repository, number=number),
            )
            return review.run_ladder(models)
        except Exception:
            give_back("review failed")
            raise
        finally:
            live_steps.end("reviewer")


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
    limit: str | None = None


def _ask_labels(numbers: tuple[int, ...]) -> str:
    return ", ".join(f"Ask {number}" for number in numbers)


def _asks_follow_up(expected: tuple[int, ...], reply: str) -> str:
    exact = "\n".join(["ASKS:", *(f"{number}. <done, open or waived>" for number in expected)])
    return (
        f"You left out the ASKS list. Reply with only this ASKS list, filled in, for "
        f"{_ask_labels(expected)} and nothing else:\n\n{exact}\n\n"
        "Use one of the three words for each ask, and done only if it is fixed. "
        "The numbers are the earlier reviews' Ask labels in the packet, not the "
        f"findings in your new review. Answer for the review you wrote:\n\n{reply}"
    )


def _with_asks(reply: str, asks: tuple[tuple[int, str], ...]) -> str:
    """The reply with an ASKS block put just before its VERDICT line."""
    lines = reply.splitlines()
    verdict = max(i for i, line in enumerate(lines) if line.strip().startswith("VERDICT:"))
    block = ["ASKS:", *(f"{number}. {status}" for number, status in asks), ""]
    return "\n".join([*lines[:verdict], *block, *lines[verdict:]])


@dataclass(frozen=True)
class _Review:
    """What stays the same while one review works through its model ladder."""

    actions: object
    store: object
    repository: str
    number: int
    head_sha: str
    expected: tuple[int, ...]
    argv_for: Callable[..., list[str]]
    runner: Callable[..., RunResult]
    autopilot: AutopilotConfig
    notify: Callable[[str], None]
    give_back: Callable[..., bool]
    tick: Callable[[], datetime]
    report: Callable[..., int]
    settle: Callable[[], None]

    def _call(self, model: str, argv: list[str]) -> _CallOutcome:
        record = self.store.get(self.repository, self.number)
        repo, num = self.repository, self.number
        live_steps.begin_run("reviewer", "review", model, repo, num, record.title)
        started = self.tick()
        result = self.runner(
            argv,
            timeout_s=self.autopilot.review_timeout_s,
            limit_patterns=self.autopilot.limit_patterns,
            on_step=lambda text: live_steps.step("reviewer", text),
        )
        at = self.tick()
        record_run(self.store, "review", repo, num, model, argv, result, started, at)
        if result.error_kind == INTERRUPTED:
            self.actions.review_failed(self.repository, self.number, "stopped by the owner")
            return _CallOutcome(status="review stopped")
        name = ladder.short_name(model)
        if result.error_kind == "limit":
            ladder.on_result(self.store, model, result, at, self.autopilot.retry_after_minutes)
            return _CallOutcome(limit=f"{name}: {result.raw_error or 'limit'}")
        self.store.set_last_model(self.repository, self.number, model)
        if result.error_kind != "none":
            error = error_line(result)
            self.report(reason=error, otherwise="review.model_failed", severity="warning")
            if self.give_back(f"{name} failed", error):
                return _CallOutcome(status=f"blocked: review_failing ({result.raw_error})")
            return _CallOutcome(status=f"review failed on {name}: {result.raw_error}")
        return _CallOutcome(result=result)

    def _block(self, reason: str) -> str:
        self.actions.block(self.repository, self.number, reason)
        self.report(reason=reason, severity="stopped")
        return f"blocked: {reason}"

    def _submit(self, model: str, reply: str) -> str:
        """Post the reply as this head's verdict; VerdictError when it can't be read."""
        verdict = parse_verdict(reply)
        byline = f"GitKeeper autopilot review · {model} · {self.head_sha}"
        self.actions.submit_verdict(
            self.repository, self.number, reply, byline=byline, reviewed_sha=self.head_sha
        )
        self.settle()
        outcome = "approved" if verdict.approved else "changes requested"
        return f"{outcome} by {ladder.short_name(model)}"

    def _follow_up_asks(self, model: str, reply: str) -> tuple[str | None, str | None]:
        outcome = self._call(model, self.argv_for(model, _asks_follow_up(self.expected, reply)))
        if outcome.result is None:
            return outcome.status, outcome.limit
        try:
            asks = parse_follow_up_asks(outcome.result.text)
        except VerdictError as error:
            return self._block(f"asks_invalid: {error}"), None
        listed = sorted(number for number, _status in asks)
        missing = tuple(number for number in self.expected if number not in listed)
        if missing:
            return self._block(f"asks_missing: {_ask_labels(missing)}"), None
        if listed != list(self.expected):
            got = _ask_labels(tuple(listed))
            reason = f"asks_invalid: expected {_ask_labels(self.expected)}, got {got}"
            return self._block(reason), None
        try:
            return self._submit(model, _with_asks(reply, asks)), None
        except VerdictError as error:
            return self._block(f"asks_invalid: {error}"), None

    def _attempt(self, model: str) -> tuple[str | None, str | None]:
        """(status, limit reason); both None when the reply can't be read."""
        outcome = self._call(model, self.argv_for(model))
        if outcome.result is None:
            return outcome.status, outcome.limit
        reply = outcome.result.text
        try:
            if self.expected and not parse_verdict(reply).asks:
                return self._follow_up_asks(model, reply)
            return self._submit(model, reply), None
        except VerdictError:
            return None, None

    def run_ladder(self, models) -> str:
        remaining = tuple(models)
        unreadable = False
        limit_reason: str | None = None
        while True:
            at = self.tick()
            model = ladder.next_model(remaining, self.store.resting_models(at), at)
            if model is None:
                break
            remaining = tuple(candidate for candidate in remaining if candidate != model)
            self.notify(f"#{self.number}: reviewing with {ladder.short_name(model)}")
            for _attempt in range(2):
                status, limit = self._attempt(model)
                if limit is not None:
                    limit_reason = limit
                    break
                if status is not None:
                    return status
                unreadable = True
        if unreadable:
            return self._block("review_unreadable")
        reason = "all review models are resting"
        self.report(reason=reason, severity="warning")
        if limit_reason is not None:
            reason += f": {limit_reason}"
        self.actions.review_failed(self.repository, self.number, reason)
        status = ladder.waiting("review", self.store, models, self.tick())
        return status if limit_reason is None else f"{status} ({limit_reason})"
