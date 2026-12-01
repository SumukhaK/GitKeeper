"""Relay-layer owner actions shared by manual and autopilot callers."""

from __future__ import annotations

from collections.abc import Mapping

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import PullRequestNotFound, StaleHead
from gitkeeper.relay import state
from gitkeeper.relay.packet import PacketIssue, PacketPr, build_review_packet
from gitkeeper.relay.prompts import CiFailure, changes_prompt, ci_fix_prompt, task_prompt
from gitkeeper.relay.verdict import parse_verdict


class RelayActions:
    def __init__(self, github, store, templates, required_checks) -> None:
        self.github = github
        self.store = store
        self.templates = templates
        self.required_checks = required_checks

    def _template(self, repository: str, name: str) -> str:
        repository_templates = self.templates.get(repository, {})
        if not isinstance(repository_templates, Mapping):
            repository_templates = {}
        template = repository_templates.get(name, "")
        if not isinstance(template, str) or not template.strip():
            raise ValueError("template is required")
        return template

    def _record(self, repository: str, number: int, *, remote: bool = False):
        record = self.store.get(repository, number)
        if record is None:
            raise PullRequestNotFound()
        if not remote:
            return record
        pr = self.github.get_pr_details(repository, number)
        if pr.head_sha != record.head_sha or not pr.is_open or pr.is_merged:
            raise StaleHead()
        return record, pr

    def review_packet(self, repository: str, pr_number: int) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        checks = self.github.get_check_state(
            repository, pr_number, record.head_sha, self.required_checks[repository]
        )
        issue = self.github.get_issue(repository, pr.linked_issue) if pr.linked_issue else None
        packet = build_review_packet(
            review_prompt=self._template(repository, "review"),
            repository=repository,
            pr=PacketPr(pr.number, pr.title, pr.body, pr.head_sha, pr.url),
            issue=PacketIssue(issue.number, issue.title, issue.body) if issue else None,
            checks=tuple((result.check_id, result.conclusion.value) for result in checks.results),
            diff=self.github.get_pr_diff(repository, pr_number),
        )
        self.store.put(state.packet_copied(record))
        return packet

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
        self.github.post_pr_comment(repository, pr_number, text)
        self.store.put(updated, worker_prompt=prompt or None)
        return prompt

    def ci_fix_prompt(self, repository: str, pr_number: int) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        if record.phase is not state.Phase.ci_failed:
            raise ValueError("CI fix is not allowed")
        checks = self.github.get_check_state(
            repository, pr_number, record.head_sha, self.required_checks[repository]
        )
        failures = tuple(
            CiFailure(
                result.check_id,
                self.github.get_check_annotations(repository, int(result.check_run_id)),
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

    def changes_prompt(
        self,
        repository: str,
        pr_number: int,
        text: str | None = None,
        *,
        verdict_text: str | None = None,
        worker_prompt: str | None = None,
        branch: str | None = None,
    ) -> str:
        if verdict_text is not None and text is None:
            text = verdict_text
        record, pr = self._record(repository, pr_number, remote=True)
        if worker_prompt is None:
            if text is None:
                worker_prompt = self.store.get_prompt(repository, pr_number)
                if not worker_prompt:
                    raise ValueError("worker prompt is required")
            else:
                verdict = parse_verdict(text)
                if verdict.approved:
                    raise ValueError("changes prompt is not allowed for an approved verdict")
                worker_prompt = verdict.worker_prompt
        if branch is None:
            branch = pr.head_ref
        return changes_prompt(
            self._template(repository, "changes"),
            pr_number=pr_number,
            branch=branch,
            worker_prompt=worker_prompt,
        )

    def merge(self, repository: str, pr_number: int) -> bool:
        record, pr = self._record(repository, pr_number, remote=True)
        if record.phase is not state.Phase.ready_to_merge or not record.reviewed_sha:
            raise ValueError("merge is not allowed")
        if record.head_sha != record.reviewed_sha or pr.head_sha != record.reviewed_sha:
            raise StaleHead()
        self.github.merge_pull_request(repository, pr_number, expected_head_sha=record.reviewed_sha)
        return True

    def reset(self, repository: str, pr_number: int) -> bool:
        self.store.put(state.owner_reset(self._record(repository, pr_number)))
        return True

    def next_task_prompt(self, repository: str, pr_number: int | None = None) -> str:
        issue = self.github.next_task_issue(repository)
        if issue is None:
            raise ValueError("no next task")
        return task_prompt(
            self._template(repository, "task"),
            issue_number=issue.number,
            issue_title=issue.title,
            issue_body=issue.body,
        )

    def block(self, repository: str, number: int, reason: str) -> None:
        record = self._record(repository, number)
        self.store.put(state.block(record, reason))
