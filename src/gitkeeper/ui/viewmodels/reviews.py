import sqlite3
from collections.abc import Mapping
from functools import wraps

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.queue.errors import PullRequestNotFound, QueueError, StaleHead
from gitkeeper.queue.models import CheckConclusion
from gitkeeper.relay import state
from gitkeeper.relay.packet import PacketIssue, PacketPr, build_review_packet
from gitkeeper.relay.prompts import CiFailure, changes_prompt, ci_fix_prompt, task_prompt
from gitkeeper.relay.verdict import VerdictError, parse_verdict

_ACTIONS = {
    state.Phase.ci_failed: ["ci_fix_prompt"],
    state.Phase.review_needed: ["review_packet"],
    state.Phase.awaiting_verdict: ["review_packet", "submit_verdict"],
    state.Phase.ready_to_merge: ["merge"],
    state.Phase.blocked: ["reset"],
}


def _safe(method):
    @wraps(method)
    def call(self, *args):
        self._error = ""
        result = None
        try:
            result = method(self, *args)
        except QueueError as error:
            self._error = str(error)
        except (VerdictError, ValueError, KeyError, sqlite3.Error):
            self._error = "The request could not be completed."
        self.changed.emit()
        return result if result is not None else method.__annotations__["return"]()

    return call


class ReviewsViewModel(QObject):
    changed = Signal()

    def __init__(self, github, store, templates, required_checks) -> None:
        super().__init__()
        self._github, self._store = github, store
        self._templates, self._required_checks = templates, required_checks
        self._items = []
        self._error = ""

    items = Property("QVariantList", lambda self: self._items, notify=changed)
    review_waiting = Property(
        bool,
        lambda self: any("review_packet" in i["allowed_actions"] for i in self._items),
        notify=changed,
    )
    error_message = Property(str, lambda self: self._error, notify=changed)

    def _template(self, repository: str, name: str) -> str:
        repository_templates = self._templates.get(repository, {})
        if not isinstance(repository_templates, Mapping):
            repository_templates = {}
        template = repository_templates.get(name, "")
        if not isinstance(template, str) or not template.strip():
            raise ValueError("template is required")
        return template

    def _record(self, repository: str, number: int, *, remote: bool = False):
        record = self._store.get(repository, number)
        if record is None:
            raise PullRequestNotFound()
        if not remote:
            return record
        pr = self._github.get_pr_details(repository, number)
        if pr.head_sha != record.head_sha or not pr.is_open or pr.is_merged:
            raise StaleHead()
        return record, pr

    @_safe
    @Slot(result=bool)
    def refresh(self) -> bool:
        self._items = [
            {
                "repository": record.repository,
                "pr_number": record.number,
                "title": self._github.get_pr_details(record.repository, record.number).title,
                "phase": record.phase.value,
                "review_rounds": record.review_rounds,
                "ci_attempts": record.ci_attempts,
                "allowed_actions": list(_ACTIONS.get(record.phase, ())),
                "head_sha": record.head_sha,
                "reviewed_sha": record.reviewed_sha,
                "worker_prompt": self._store.get_prompt(record.repository, record.number) or "",
            }
            for record in self._store.list_active()
        ]
        return True

    @_safe
    @Slot(str, int, result=str)
    def review_packet(self, repository: str, pr_number: int) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        checks = self._github.get_check_state(
            repository, pr_number, record.head_sha, self._required_checks[repository]
        )
        issue = self._github.get_issue(repository, pr.linked_issue) if pr.linked_issue else None
        packet = build_review_packet(
            review_prompt=self._template(repository, "review"),
            repository=repository,
            pr=PacketPr(pr.number, pr.title, pr.body, pr.head_sha, pr.url),
            issue=PacketIssue(issue.number, issue.title, issue.body) if issue else None,
            checks=tuple((result.check_id, result.conclusion.value) for result in checks.results),
            diff=self._github.get_pr_diff(repository, pr_number),
        )
        self._store.put(state.packet_copied(record))
        return packet

    @_safe
    @Slot(str, int, str, result=str)
    def submit_verdict(self, repository: str, pr_number: int, text: str) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        verdict = parse_verdict(text)
        updated = state.verdict_recorded(record, verdict.approved)
        prompt = ""
        if not verdict.approved:
            prompt = changes_prompt(
                self._template(repository, "changes"),
                pr_number=pr_number,
                branch=pr.head_ref,
                worker_prompt=verdict.worker_prompt,
            )
        self._github.post_pr_comment(repository, pr_number, text)
        self._store.put(updated, worker_prompt=prompt or None)
        return prompt

    @_safe
    @Slot(str, int, result=str)
    def ci_fix_prompt(self, repository: str, pr_number: int) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        if record.phase is not state.Phase.ci_failed:
            raise ValueError("CI fix is not allowed")
        checks = self._github.get_check_state(
            repository, pr_number, record.head_sha, self._required_checks[repository]
        )
        failures = tuple(
            CiFailure(
                result.check_id,
                self._github.get_check_annotations(repository, int(result.check_run_id)),
                f"Check {result.check_id} failed.",
            )
            for result in checks.results
            if result.conclusion is CheckConclusion.failure
        )
        return ci_fix_prompt(
            pr_number=pr_number,
            branch=pr.head_ref,
            failures=failures,
            attempt=record.ci_attempts,
            max_attempts=state.MAX_CI_ATTEMPTS,
        )

    @_safe
    @Slot(str, int, result=bool)
    def merge(self, repository: str, pr_number: int) -> bool:
        record, pr = self._record(repository, pr_number, remote=True)
        if record.phase is not state.Phase.ready_to_merge or not record.reviewed_sha:
            raise ValueError("merge is not allowed")
        if record.head_sha != record.reviewed_sha or pr.head_sha != record.reviewed_sha:
            raise StaleHead()
        merge = self._github.merge_pull_request
        merge(repository, pr_number, expected_head_sha=record.reviewed_sha)
        return True

    @_safe
    @Slot(str, int, result=bool)
    def reset(self, repository: str, pr_number: int) -> bool:
        self._store.put(state.owner_reset(self._record(repository, pr_number)))
        return True

    @_safe
    @Slot(str, result=str)
    def next_task_prompt(self, repository: str) -> str:
        issue = self._github.next_task_issue(repository)
        if issue is None:
            raise ValueError("no next task")
        return task_prompt(
            self._template(repository, "task"),
            issue_number=issue.number,
            issue_title=issue.title,
            issue_body=issue.body,
        )
