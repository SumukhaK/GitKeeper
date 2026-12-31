"""The GitHub poll loop: read pull requests and checks, advance each record, set the next delay."""

import re
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from gitkeeper.queue.checks import CheckConclusion, CheckState, PullRequestSnapshot
from gitkeeper.queue.errors import QueueError, RepositoryNotFound, StorageUnavailable
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay.cadence import FAST, next_delay
from gitkeeper.relay.check_outcome import check_outcome, missing_checks
from gitkeeper.relay.ci_log import infra_signature
from gitkeeper.relay.diagnostics import ProblemRecorder
from gitkeeper.relay.issue_close import close_issues
from gitkeeper.relay.state import Phase, PrFacts, PrRecord, advance
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.verdict import count_changes_requested

_INFRA_TEXT = re.compile(
    r"429\s+too many requests|too many requests|http\s*429|status(?:\s*code)?\s*429"
    r"|could not (?:resolve|get)\b[^\n]*(?:429|5\d\d|connection|timeout|timed out)"
    r"|connection (?:reset|timed out|refused)"
    r"|unknownhost|name or service not known|temporary failure in name resolution"
    r"|\bdns\b",
    re.IGNORECASE,
)
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHECKOUT_TEXT = re.compile(
    r"couldn't find remote ref|/usr/bin/git' failed with exit code 128", re.IGNORECASE
)
_MISSING_REPOSITORY = "github.repository_missing"
_MISSING_TITLE = "problem.github.repository_missing.title"


class _Config(Protocol):
    owner: str
    repositories: Sequence[str]
    required_checks: Mapping[str, Sequence[str]]


class _Clock(Protocol):
    monotonic: Callable[[], float]
    wait: Callable[[threading.Event, int], bool]


@dataclass(frozen=True)
class PollResult:
    changed: tuple[PrRecord, ...]
    active: bool
    delay: int
    error: QueueError | None = None
    ignored: dict[str, tuple[str, ...]] = field(default_factory=dict)
    merged: tuple[tuple[str, int], ...] = ()
    missing: tuple[str, ...] = ()


def _eligible(pr: PullRequestSnapshot, repository: str, owner: str) -> bool:
    return pr.author == owner and pr.head_repository == repository and not pr.is_draft


def poll_error_line(error: object, previous: str) -> tuple[str, str]:
    """Return (activity line, next previous); a repeated failure produces no line."""
    if error is None:
        return "", ""
    line = f"poll failed: {error}"
    return ("", previous) if line == previous else (line, line)


def ignored_line(
    ignored: Mapping[str, Sequence[str]], owner: str, previous: str
) -> tuple[str, str]:
    """Return (activity line, next previous) naming authors the owner filter drops."""
    line = "\n".join(
        f"{repo}: open PRs by {', '.join('@' + name for name in authors)} are not watched; "
        f"GitKeeper watches PRs by @{owner}."
        for repo, authors in sorted(ignored.items())
    )
    return ("", previous) if line == previous else (line, line)


def merged_line(number: int) -> str:
    """The activity line for a pull request merged on GitHub."""
    return f"#{number} was merged on GitHub"


def _ignored_authors(pulls: Mapping[str, Sequence[PullRequestSnapshot]], owner: str):
    ignored = {}
    for repo, items in pulls.items():
        authors = sorted(
            {pr.author for pr in items if pr.author and pr.author != owner and not pr.is_draft}
        )
        if authors:
            ignored[repo] = tuple(authors)
    return ignored


def _failed_jobs(state: CheckState) -> tuple[int, ...]:
    return tuple(
        int(result.check_run_id)
        for result in state.results
        if result.conclusion is CheckConclusion.failure
    )


def _is_infra(job: tuple[str, str]) -> bool:
    """A job's (annotations, log): network words count in annotations, signatures in the log."""
    annotations, log = job
    return bool(_INFRA_TEXT.search(annotations) or infra_signature(log))


def _check_outcome(
    state: CheckState,
    missing_expired: bool = False,
    failures: Mapping[int, tuple[str, str]] | None = None,
) -> str:
    """failures: each failed job's (annotations, log tail), by job id."""
    outcome = check_outcome(state, missing_expired)
    if outcome != "failed":
        return outcome
    jobs = list((failures or {}).values())
    if _SHA256.fullmatch(state.head_sha) and any(_CHECKOUT_TEXT.search(a) for a, _ in jobs):
        return "sha256"
    # Infrastructure only when every failed job shows it: one real failure is code.
    return "infra" if jobs and all(_is_infra(job) for job in jobs) else "failed"


class RelayPoller:
    def __init__(
        self,
        github: GitHubRestClient,
        store: RelayStore,
        config: _Config,
        clock: _Clock | None = None,
        on_change: Callable[[PollResult], None] | None = None,
    ) -> None:
        self._github = github
        self._store = store
        self._config = config
        self._owner = config.owner
        self._clock = clock
        self._on_change = on_change
        self._failures = 0
        self._delay = FAST
        self._hurried = False
        self._first_seen: dict[tuple[str, int, str], float] = {}
        self._job_logs: dict[tuple[str, int], str] = {}
        self._problems = ProblemRecorder(
            store,
            lambda key: "{repository} can't be found" if key == _MISSING_TITLE else key,
        )

    def set_owner(self, owner: str) -> None:
        """Follow a GitHub account switch without rebuilding the poller."""
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("owner is required")
        self._owner = owner

    def hurry(self) -> None:
        """Poll fast again after the next poll: the owner or a bot just acted."""
        self._hurried = True

    def _failure_texts(self, repository: str, state: CheckState) -> dict[int, tuple[str, str]]:
        """Each failed job's annotations and log; a log is downloaded once per job id."""
        texts = {}
        for job_id in _failed_jobs(state):
            if (repository, job_id) not in self._job_logs:
                self._job_logs[(repository, job_id)] = self._github.get_job_log(repository, job_id)
            notes = self._github.get_check_annotations(repository, job_id)
            texts[job_id] = ("\n".join(notes), self._job_logs[(repository, job_id)])
        return texts

    def _open_updates(
        self, pulls: dict[str, list[PullRequestSnapshot]]
    ) -> tuple[list[PrRecord], dict[tuple[str, int], PrRecord]]:
        updates: list[PrRecord] = []
        baselines: dict[tuple[str, int], PrRecord] = {}
        now = self._clock.monotonic() if self._clock else time.monotonic()
        for repo, items in pulls.items():
            eligible = [pr for pr in items if _eligible(pr, repo, self._owner)]
            if not eligible:
                continue
            required = tuple(self._config.required_checks[repo])
            for pr in eligible:
                key = (repo, pr.pr_number, pr.head_sha)
                first_seen = self._first_seen.setdefault(key, now)
                current = self._store.get(repo, pr.pr_number)
                if current is not None and current.phase is Phase.done:
                    details = self._github.get_pr_details(repo, pr.pr_number)
                    if details.is_merged or not details.is_open:
                        continue
                    baselines[(repo, pr.pr_number)] = current
                outcome, missing = "passed", ()
                if required:
                    state = self._github.get_check_state(repo, pr.pr_number, pr.head_sha, required)
                    outcome = _check_outcome(
                        state, now - first_seen >= 600, self._failure_texts(repo, state)
                    )
                    missing = missing_checks(state) if outcome == "missing" else ()
                rounds = 0
                if current is None or current.phase is Phase.done:
                    comments = self._github.get_pr_comments(repo, pr.pr_number)
                    rounds = count_changes_requested(comments)
                facts = PrFacts(
                    pr.head_sha,
                    True,
                    False,
                    False,
                    outcome,
                    repo,
                    pr.pr_number,
                    pr.title,
                    missing,
                    rounds,
                )
                updates.append(advance(current, facts))
        return updates, baselines

    def _closed_updates(
        self,
        previous: Mapping[tuple[str, int], PrRecord],
        seen: set[tuple[str, int]],
    ) -> tuple[list[PrRecord], list[tuple[str, int]]]:
        updates: list[PrRecord] = []
        merged: list[tuple[str, int]] = []
        for (repo, number), old in previous.items():
            if (repo, number) in seen:
                continue
            details = self._github.get_pr_details(repo, number)
            if details.is_merged or not details.is_open:
                status = details.is_open, details.is_merged, details.is_draft
                facts = PrFacts(old.head_sha, *status, "pending", repo, number)
                updates.append(advance(old, facts))
                if details.is_merged:
                    merged.append((repo, number))
        return updates, merged

    def _sync_missing(self, missing: Sequence[str]) -> None:
        """Record a problem for each missing repository, and close the ones found again."""
        store = self._store
        if not (
            callable(getattr(store, "record_problem", None))
            and callable(getattr(store, "resolve_problems", None))
        ):
            return
        for repository in missing:
            self._problems.record(
                "Watching GitHub",
                reason=str(RepositoryNotFound(repository)),
                severity="warning",
                code=_MISSING_REPOSITORY,
                repository=repository,
            )
        missing_repositories = set(missing)
        for problem in store.problems():
            if (
                problem.code == _MISSING_REPOSITORY
                and problem.repository not in missing_repositories
            ):
                self._problems.resolve(_MISSING_REPOSITORY, repository=problem.repository)

    def _list_pulls(
        self,
    ) -> tuple[dict[str, list[PullRequestSnapshot]], list[str]]:
        pulls: dict[str, list[PullRequestSnapshot]] = {}
        missing: list[str] = []
        for repo in self._config.repositories:
            try:
                pulls[repo] = self._github.list_open_pull_requests(repo)
            except RepositoryNotFound:
                missing.append(repo)
        return pulls, missing

    def poll_once(self) -> PollResult:
        previous = {(item.repository, item.number): item for item in self._store.list_active()}
        try:
            pulls, missing = self._list_pulls()
            seen = {(repo, pr.pr_number) for repo, items in pulls.items() for pr in items}
            updates, baselines = self._open_updates(pulls)
            visible = {key: item for key, item in previous.items() if key[0] not in missing}
            closed, merged = self._closed_updates(visible, seen)
            updates.extend(closed)
        except QueueError as error:
            if isinstance(error, StorageUnavailable):
                raise
            self._failures = min(self._failures + 1, 5)
            active = any(item.phase is not Phase.done for item in previous.values())
            return PollResult((), active, min(300, 30 * 2 ** (self._failures - 1)), error)
        self._sync_missing(missing)

        changed: list[PrRecord] = []
        activity, self._hurried = self._hurried, False
        baseline = previous | baselines
        latest = dict(baseline)
        for item in updates:
            key = (item.repository, item.number)
            old = self._store.get(item.repository, item.number)
            if old == item:
                latest[key] = old
                continue
            if old is not None and old != baseline.get(key):
                latest[key] = old
                continue
            activity = True
            stale_prompt = old is None or old.phase is Phase.done or old.head_sha != item.head_sha
            self._store.put(item, worker_prompt="" if stale_prompt else None)
            latest[key] = item
            if old is None or old.phase is not item.phase:
                changed.append(item)
        active = any(item.phase is not Phase.done for item in latest.values())
        self._delay = next_delay(self._delay, (item.phase for item in latest.values()), activity)
        changed_keys = {(item.repository, item.number) for item in changed}
        result = PollResult(
            tuple(changed),
            active,
            self._delay,
            ignored=_ignored_authors(pulls, self._owner),
            merged=tuple(key for key in merged if key in changed_keys),
            missing=tuple(missing),
        )
        self._failures = 0
        for key in result.merged:
            self._store.record_merge(*key)
        if result.merged:
            close_issues(self._github, result.merged)
        if changed and self._on_change is not None:
            self._on_change(result)
        return result
