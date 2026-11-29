import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from gitkeeper.queue.errors import QueueError, StorageUnavailable
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.queue.models import CheckConclusion, CheckState, PullRequestSnapshot
from gitkeeper.relay.github_reads import IssueDetails
from gitkeeper.relay.state import Phase, PrFacts, PrRecord, advance
from gitkeeper.relay.store import RelayStore

_INFRA = {CheckConclusion.cancelled, CheckConclusion.timed_out, CheckConclusion.startup_failure}


class _Config(Protocol):
    owner: str
    repositories: Sequence[str]


class _Clock(Protocol):
    wait: Callable[[threading.Event, int], bool]


@dataclass(frozen=True)
class PollResult:
    changed: tuple[PrRecord, ...]
    next_tasks: dict[str, IssueDetails | None]
    active: bool
    delay: int
    error: QueueError | None = None


def _eligible(pr: PullRequestSnapshot, repository: str, owner: str) -> bool:
    return pr.author == owner and pr.head_repository == repository and not pr.is_draft


def _check_outcome(state: CheckState) -> str:
    results = {item.check_id: item.conclusion for item in state.results}
    if CheckConclusion.failure in results.values():
        return "failed"
    if not results:
        return "pending"
    if set(state.required_check_ids) - results.keys() or _INFRA.intersection(results.values()):
        return "infra"
    if all(results[name] is CheckConclusion.success for name in state.required_check_ids):
        return "passed"
    return "pending"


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
        self._clock = clock
        self._on_change = on_change
        self._failures = 0

    def _open_updates(self, pulls: dict[str, list[PullRequestSnapshot]]) -> list[PrRecord]:
        updates: list[PrRecord] = []
        for repo, items in pulls.items():
            eligible = [pr for pr in items if _eligible(pr, repo, self._config.owner)]
            if not eligible:
                continue
            required = self._github.get_default_branch_config(repo).deterministic_check_ids
            for pr in eligible:
                state = self._github.get_check_state(repo, pr.pr_number, pr.head_sha, required)
                facts = PrFacts(
                    pr.head_sha, True, False, False, _check_outcome(state), repo, pr.pr_number
                )
                updates.append(advance(self._store.get(repo, pr.pr_number), facts))
        return updates

    def poll_once(self) -> PollResult:
        previous = {(item.repository, item.number): item for item in self._store.list_active()}
        try:
            pulls = {
                repo: self._github.list_open_pull_requests(repo)
                for repo in self._config.repositories
            }
            seen = {(repo, pr.pr_number) for repo, items in pulls.items() for pr in items}
            updates = self._open_updates(pulls)
            for (repo, number), old in previous.items():
                if (repo, number) in seen:
                    continue
                details = self._github.get_pr_details(repo, number)
                if details.is_merged or not details.is_open:
                    facts = PrFacts(
                        old.head_sha,
                        details.is_open,
                        details.is_merged,
                        details.is_draft,
                        "pending",
                        repo,
                        number,
                    )
                    updates.append(advance(old, facts))
            completed = {item.repository for item in updates if item.phase is Phase.done}
            next_tasks = {repo: self._github.next_task_issue(repo) for repo in sorted(completed)}
        except QueueError as error:
            if isinstance(error, StorageUnavailable):
                raise
            self._failures = min(self._failures + 1, 5)
            active = any(item.phase is not Phase.done for item in previous.values())
            return PollResult((), {}, active, min(300, 30 * 2 ** (self._failures - 1)), error)

        changed: list[PrRecord] = []
        for item in updates:
            old = self._store.get(item.repository, item.number)
            if old == item:
                continue
            self._store.put(item)
            if old is None or old.phase is not item.phase:
                changed.append(item)
        latest = {**previous, **{(item.repository, item.number): item for item in updates}}
        active = any(item.phase is not Phase.done for item in latest.values())
        result = PollResult(tuple(changed), next_tasks, active, 15 if active else 60)
        self._failures = 0
        if changed and self._on_change is not None:
            self._on_change(result)
        return result

    def run_until(self, stop: threading.Event) -> None:
        wait = self._clock.wait if self._clock else stop.wait
        while not stop.is_set():
            result = self.poll_once()
            if wait(stop, result.delay):
                break
