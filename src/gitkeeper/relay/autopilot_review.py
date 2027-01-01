"""One autopilot review: run the review ladder on a packet and record the verdict."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from gitkeeper.relay import ladder, live_steps, screens
from gitkeeper.relay.config import AutopilotConfig, Config
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.engine import Engine, Run, RunResult
from gitkeeper.relay.engines import engine_for
from gitkeeper.relay.model_catalog import seeing_models
from gitkeeper.relay.opencode import INTERRUPTED, OpenCodeEngine
from gitkeeper.relay.prompts import autopilot_review_addendum
from gitkeeper.relay.run_archive import record_run
from gitkeeper.relay.verdict import (
    Proof,
    VerdictError,
    parse_follow_up_asks,
    parse_follow_up_proof,
    parse_verdict,
    read_reply,
)
from gitkeeper.relay.worker import error_line

MAX_FAILURES = 3
# The models that may review a commit with pictures, so that waiting for one costs nothing.
_seeing: dict[tuple, tuple[str, ...]] = {}


def _fingerprint(folder: Path) -> dict[str, tuple[int, str]]:
    """Relative path, size and SHA-256 of every file in the packet folder."""
    files = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            files[path.relative_to(folder).as_posix()] = (
                len(data),
                hashlib.sha256(data).hexdigest(),
            )
    return files


def _changed_paths(
    before: dict[str, tuple[int, str]], after: dict[str, tuple[int, str]]
) -> tuple[str, ...]:
    return tuple(
        sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    )


def review_once(
    actions,
    store,
    repository: str,
    number: int,
    *,
    config: Config,
    engine: Engine | None = None,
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
    record = store.get(repository, number)
    seen = (repository, number, record.head_sha if record else "", models)
    models = _seeing.get(seen, models)
    if ladder.next_model(models, store.resting_models(now), now) is None:
        return ladder.waiting("review", store, models, now)

    packet, head_sha = actions.pinned_review_packet(repository, number)
    store.record_event(repository, number, "review_start", head_sha, at=now)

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
        try:
            pictures = screens.fetch(actions.github, repository, head_sha, Path(folder))
            if pictures and pictures.paths:
                packet += f"\n\n{screens.section(pictures)}\n"
                can_see = seeing_models()  # An entry of another engine is never in it.
                models = tuple(model for model in models if model in can_see)
                if models:
                    _seeing[seen] = models
            (Path(folder) / "packet.md").write_text(packet, encoding="utf-8")
            review = _Review(
                actions=actions,
                store=store,
                repository=repository,
                number=number,
                head_sha=head_sha,
                expected=actions.expected_asks(repository, number),
                folder=Path(folder),
                pictures=pictures.paths if pictures else (),
                engine=engine or OpenCodeEngine(),
                autopilot=config.autopilot,
                notify=progress or (lambda _: None),
                give_back=give_back,
                tick=tick,
                report=report,
                settle=partial(problems.settle, repository, number),
            )
            if pictures is None:
                return review._block("screens_missing")
            return review.run_ladder(models) if models else review._block("screens_unseen")
        except Exception:
            give_back("review failed")
            raise
        finally:
            live_steps.end("reviewer")


@dataclass(frozen=True)
class _CallOutcome:
    result: RunResult | None = None
    status: str | None = None
    limit: str | None = None


def _ask_labels(numbers: tuple[int, ...]) -> str:
    return ", ".join(f"Ask {number}" for number in numbers)


def _lists_follow_up(expected: tuple[int, ...], proof: bool, reply: str) -> str:
    """Asks for only the lists that the reply left out."""
    names, blocks, rules = [], [], []
    if proof:
        names.append("PROOF list")
        blocks.append(
            "PROOF:\n- <criterion> | shown | <the command, output or picture in the packet>\n"
            "- <criterion> | missing | <what is needed>"
        )
        rules.append(
            "Give PROOF one line for each acceptance criterion your review covers, and write "
            "shown only for what the packet shows."
        )
    if expected:
        names.append("ASKS list")
        blocks.append(
            "\n".join(["ASKS:", *(f"{number}. <done, open or waived>" for number in expected)])
        )
        rules.append(
            f"Give ASKS exactly one line for {_ask_labels(expected)}. "
            "Use one of the three words for each ask, and done only if it is fixed. "
            "The numbers are the earlier reviews' Ask labels in the packet, not the "
            "findings in your new review."
        )
    return (
        f"You left out the {' and the '.join(names)}. Reply with only this, filled in, and "
        "nothing else:\n\n" + "\n\n".join(blocks) + f"\n\n{' '.join(rules)} "
        f"Answer for the review you wrote:\n\n{reply}"
    )


def _with_lists(reply: str, proof: tuple[Proof, ...], asks: tuple[tuple[int, str], ...]) -> str:
    """The reply with the follow-up's lists, all proof shown, put just before its VERDICT line."""
    lines = reply.splitlines()
    verdict = max(i for i, line in enumerate(lines) if line.strip().startswith("VERDICT:"))
    block = []
    if proof:
        block += ["PROOF:", *(f"- {p.criterion} | shown | {p.evidence}" for p in proof), ""]
    if asks:
        block += ["ASKS:", *(f"{number}. {status}" for number, status in asks), ""]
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
    folder: Path
    pictures: tuple[str, ...]
    engine: Engine
    autopilot: AutopilotConfig
    notify: Callable[[str], None]
    give_back: Callable[..., bool]
    tick: Callable[[], datetime]
    report: Callable[..., int]
    settle: Callable[[], None]

    def _call(self, model: str, message: str) -> _CallOutcome:
        record = self.store.get(self.repository, self.number)
        repo, num = self.repository, self.number
        live_steps.begin_run("reviewer", "review", model, repo, num, record.title)
        started = self.tick()
        engine, engine_model = engine_for(model, self.engine)
        request = Run(
            model=engine_model,
            message=message,
            directory=self.folder,
            files=tuple(str(self.folder / name) for name in ("packet.md", *self.pictures)),
            read_only=True,
            timeout_s=self.autopilot.review_timeout_s,
            limit_patterns=(*self.autopilot.limit_patterns, *engine.extra_limit_patterns),
        )
        engine.prepare(request)
        before = _fingerprint(self.folder)
        try:
            result = engine.run(request, partial(live_steps.step, "reviewer"))
        finally:
            at = self.tick()
            changed = _changed_paths(before, _fingerprint(self.folder))
            paths = ", ".join(changed)
            if changed:
                self.store.record_event(repo, num, "review_tampered", paths, at=at)
        record_run(self.store, "review", repo, num, model, result.argv, result, started, at)
        if changed:
            if self.give_back(f"{ladder.short_name(model)} tampered", paths):
                return _CallOutcome(status=f"blocked: review_failing ({paths})")
            return _CallOutcome(status=f"review tampered: {paths}")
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

    def _follow_up(
        self, model: str, reply: str, expected: tuple[int, ...], needs_proof: bool
    ) -> tuple[str | None, str | None]:
        """Ask the same model once for the lists it left out, then record its review."""
        outcome = self._call(model, _lists_follow_up(expected, needs_proof, reply))
        if outcome.result is None:
            return outcome.status, outcome.limit
        answer = outcome.result.text
        try:
            asks = parse_follow_up_asks(answer) if expected else ()
        except VerdictError as error:
            return self._block(f"asks_invalid: {error}"), None
        listed = sorted(number for number, _status in asks)
        missing = tuple(number for number in expected if number not in listed)
        if missing:
            return self._block(f"asks_missing: {_ask_labels(missing)}"), None
        if listed != list(expected):
            got = _ask_labels(tuple(listed))
            reason = f"asks_invalid: expected {_ask_labels(expected)}, got {got}"
            return self._block(reason), None
        proof = parse_follow_up_proof(answer) if needs_proof else ()
        if needs_proof and not (proof and all(line.shown for line in proof)):
            return self._block("proof_missing"), None
        try:
            return self._submit(model, _with_lists(reply, proof, asks)), None
        except VerdictError as error:
            return self._block(f"asks_invalid: {error}"), None

    def _attempt(self, model: str) -> tuple[str | None, str | None]:
        """(status, limit reason); both None when the reply can't be read."""
        outcome = self._call(model, autopilot_review_addendum())
        if outcome.result is None:
            return outcome.status, outcome.limit
        reply = outcome.result.text
        try:
            verdict = read_reply(reply)
            if verdict.approved and not all(line.shown for line in verdict.proof):
                return None, None  # It contradicts itself.
            expected = () if verdict.asks else self.expected
            needs_proof = verdict.approved and not verdict.proof and not verdict.open_asks
            if expected or needs_proof:
                return self._follow_up(model, reply, expected, needs_proof)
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
