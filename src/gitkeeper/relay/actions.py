"""Relay-layer owner actions shared by manual and autopilot callers."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import datetime, timezone

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubResponseError, PullRequestNotFound, StaleHead
from gitkeeper.relay import state
from gitkeeper.relay.ci_log import failure_excerpt, is_runner_notice
from gitkeeper.relay.explain import classify
from gitkeeper.relay.issue_close import close_issues
from gitkeeper.relay.packet import (
    GIT_QUOTED,
    EarlierReview,
    FixChanges,
    PacketIssue,
    PacketPr,
    build_review_packet,
    changed_file_paths,
    earlier_asks,
)
from gitkeeper.relay.prompts import CiFailure, changes_prompt, ci_fix_prompt
from gitkeeper.relay.review_status import (
    CONTEXT,
    ReviewStatus,
    error_status,
    files_url,
    pending_status,
    verdict_status,
)
from gitkeeper.relay.verdict import (
    VerdictError,
    parse_earlier_review,
    parse_verdict,
    reviewer_name,
)

_RERUNNABLE = frozenset(
    {
        CheckConclusion.failure,
        CheckConclusion.cancelled,
        CheckConclusion.timed_out,
        CheckConclusion.startup_failure,
    }
)


def _asks_error(expected: list[int], listed: list[int]) -> str:
    expected_text = ", ".join(f"Ask {number}" for number in expected) or "no asks"
    given_text = ", ".join(str(number) for number in sorted(listed)) or "none"
    return f"ASKS list does not match the earlier asks: expected {expected_text}, got {given_text}"


class RelayActions:
    def __init__(
        self, github, store, templates, required_checks, *, review_status: Collection[str] = ()
    ) -> None:
        self.github = github
        self.store = store
        self.templates = templates
        self.required_checks = required_checks
        self.review_status = frozenset(review_status)

    def _post_status(self, record: state.PrRecord, status: ReviewStatus) -> None:
        if record.repository not in self.review_status:
            return
        self.github.post_commit_status(
            record.repository,
            record.head_sha,
            state=status.state,
            description=status.description,
            target_url=status.target_url,
            context=CONTEXT,
        )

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

    def _earlier_reviews(self, repository: str, pr_number: int) -> tuple[EarlierReview, ...]:
        comments = self.github.get_pr_comments(repository, pr_number)
        reviews = (parse_earlier_review(comment) for comment in comments)
        return tuple(review for review in reviews if review is not None)

    def _fix_changes(self, record: state.PrRecord) -> FixChanges | None:
        """What was added since this PR's last verdict; None means it needs a full review.

        Only the local store says a review happened: anyone can write a PR comment.
        """
        repository, head_sha = record.repository, record.head_sha
        reviewed = self.store.last_reviewed(repository, record.number)
        if not reviewed or reviewed == head_sha:
            return None
        try:
            if not self.github.adds_to(repository, reviewed, head_sha):
                return None
            diff = self.github.get_commit_diff(repository, reviewed, head_sha)
        except GitHubResponseError:
            return None
        return FixChanges(reviewed, diff)

    @staticmethod
    def _open_asks(
        asks: Mapping[int, EarlierReview], open_ask_ids: tuple[int, ...]
    ) -> tuple[str, ...]:
        texts: list[str] = []
        for ask_id in open_ask_ids:
            review = asks.get(ask_id)
            if review is None:
                raise VerdictError("ASKS list names an earlier ask that does not exist")
            head = review.head_sha or "unknown"
            texts.append(f"Ask {ask_id} (reviewed head {head}):\n{review.worker_prompt}")
        return tuple(texts)

    def review_packet(self, repository: str, pr_number: int) -> str:
        return self.pinned_review_packet(repository, pr_number)[0]

    def pinned_review_packet(self, repository: str, pr_number: int) -> tuple[str, str]:
        """Return the packet and the head SHA its diff, checks and status are pinned to."""
        record, pr = self._record(repository, pr_number, remote=True)
        head_sha = record.head_sha
        required = self.required_checks[repository]
        results = ()
        if required:
            checks = self.github.get_check_state(repository, pr_number, head_sha, required)
            results = checks.results
        issue = self.github.get_issue(repository, pr.linked_issue) if pr.linked_issue else None
        earlier_reviews = self._earlier_reviews(repository, pr_number)
        diff = self.github.get_commit_diff(repository, pr.base_sha, head_sha)
        changed_files = tuple(
            (
                path,
                None
                if path.startswith(GIT_QUOTED)
                else self.github.read_file_at(repository, path, head_sha),
            )
            for path in changed_file_paths(diff)
        )
        packet = build_review_packet(
            review_prompt=self._template(repository, "review"),
            pr=PacketPr(pr.number, pr.title, pr.body, head_sha, pr.url),
            issue=PacketIssue(issue.number, issue.title, issue.body) if issue else None,
            checks=tuple((result.check_id, result.conclusion.value) for result in results),
            diff=diff,
            earlier_reviews=earlier_reviews,
            fix_changes=self._fix_changes(record),
            changed_files=changed_files,
        )
        self._post_status(record, pending_status(files_url(repository, pr_number)))
        self.store.put(state.packet_copied(record))
        return packet, head_sha

    def expected_asks(self, repository: str, pr_number: int) -> tuple[int, ...]:
        """The Ask labels the packet gives the earlier reviews that need an ASKS line."""
        return tuple(earlier_asks(self._earlier_reviews(repository, pr_number)))

    def submit_verdict(
        self,
        repository: str,
        pr_number: int,
        text: str,
        reviewed_sha: str | None = None,
        *,
        byline: str = "",
    ) -> str:
        """Record a verdict; reviewed_sha, when given, must still be the PR's head."""
        record, pr = self._record(repository, pr_number, remote=True)
        if reviewed_sha is not None and reviewed_sha != record.head_sha:
            raise StaleHead()
        verdict = parse_verdict(text)
        asked = earlier_asks(self._earlier_reviews(repository, pr_number))
        expected = list(range(1, len(asked) + 1))
        listed = [number for number, _status in verdict.asks]
        if sorted(listed) != expected:
            raise VerdictError(_asks_error(expected, listed))
        updated = state.verdict_recorded(record, verdict.approved)
        prompt = ""
        if not verdict.approved:
            prompt = changes_prompt(
                self._template(repository, "changes"),
                pr_number=pr_number,
                branch=pr.head_ref,
                worker_prompt=verdict.worker_prompt,
                open_asks=self._open_asks(asked, verdict.open_asks),
            )
        byline = byline or f"GitKeeper review · recorded by the owner · {record.head_sha}"
        comment = f"{byline}\n\n{text}"
        comment_url = self.github.post_pr_comment(repository, pr_number, comment)
        status = verdict_status(
            verdict.approved,
            text,
            verdict.worker_prompt,
            comment_url,
            follow_ups=len(verdict.follow_ups),
        )
        self._post_status(record, status)
        asked_by = "" if verdict.approved else reviewer_name(byline)
        self.store.set_asked_by(repository, pr_number, asked_by)
        self.store.put(updated, worker_prompt=prompt)
        self.store.set_last_reviewed(repository, pr_number, record.head_sha)
        self.store.finish_step(repository)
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
                tuple(
                    note
                    for note in self.github.get_check_annotations(
                        repository, int(result.check_run_id)
                    )
                    if not is_runner_notice(note)
                ),
                f"Check {result.check_id} failed.",
                failure_excerpt(self.github.get_job_log(repository, int(result.check_run_id))),
            )
            for result in checks.results
            if result.conclusion in _RERUNNABLE
        )
        return ci_fix_prompt(
            pr_number=pr_number,
            branch=pr.head_ref,
            failures=failures,
            attempt=record.ci_attempts,
            max_attempts=state.MAX_CI_ATTEMPTS,
        )

    def changes_prompt(self, repository: str, pr_number: int) -> str:
        self._record(repository, pr_number)
        prompt = self.store.get_prompt(repository, pr_number)
        if not prompt:
            raise ValueError("worker prompt is required")
        return prompt

    def merge(self, repository: str, pr_number: int) -> str:
        record, pr = self._record(repository, pr_number, remote=True)
        if record.phase is not state.Phase.ready_to_merge or not record.reviewed_sha:
            raise ValueError("merge is not allowed")
        if record.head_sha != record.reviewed_sha or pr.head_sha != record.reviewed_sha:
            raise StaleHead()
        required = self.required_checks.get(repository, ())
        if required:
            checks = self.github.get_check_state(repository, pr_number, record.head_sha, required)
            results = {result.check_id: result.conclusion for result in checks.results}
            if any(results.get(name) is not CheckConclusion.success for name in required):
                raise ValueError("merge is not allowed: required checks have not passed")
        sha = self.github.merge_pull_request(
            repository, pr_number, expected_head_sha=record.reviewed_sha
        )
        self.store.put(state.merged(record))
        self.store.record_merge(repository, pr_number)
        close_issues(self.github, ((repository, pr_number),))
        return f"Merged #{pr_number} into {pr.base_ref} ({sha[:7]})"

    def reset(self, repository: str, pr_number: int) -> bool:
        record = self._record(repository, pr_number)
        changes_open = bool(self.store.get_prompt(repository, pr_number))
        restarted = state.owner_reset(record, changes_open=changes_open)
        self.store.record_event(repository, pr_number, "owner_reset", record.head_sha)
        self.store.put(restarted)
        # The block's own problem goes with it; the next look at GitHub is too late for the screen.
        code = classify(reason=record.blocked_reason or "")
        self.store.resolve_problems(code, repository, pr_number, datetime.now(timezone.utc))
        return True

    def re_review(self, repository: str, pr_number: int) -> bool:
        self.store.put(state.unreviewed(self._record(repository, pr_number)))
        return True

    def infra_rerun_runs(self, repository: str, pr_number: int) -> tuple[int, ...] | None:
        """The Actions runs whose failed jobs to re-run on the stored head, each once.

        None while a required check has not reported or a run is still going: GitHub
        refuses to re-run jobs of an unfinished run, and that must not use up the one try.
        """
        record = self._record(repository, pr_number)
        required = self.required_checks[repository]
        checks = self.github.get_check_state(repository, pr_number, record.head_sha, required)
        if set(required) - {result.check_id for result in checks.results}:
            return None
        runs: dict[int, None] = {}
        for result in checks.results:
            if result.conclusion not in _RERUNNABLE:
                continue
            run_id, finished = self.github.workflow_run_of_job(repository, int(result.check_run_id))
            if not finished:
                return None
            runs[run_id] = None
        return tuple(runs)

    def rerun_runs(self, repository: str, runs: Collection[int]) -> None:
        for run_id in runs:
            self.github.rerun_failed_jobs(repository, run_id)

    def review_failed(self, repository: str, pr_number: int, reason: str) -> None:
        """Return an autopilot review that produced no verdict to the queue."""
        record = self.store.get(repository, pr_number)
        if record is not None and record.phase is state.Phase.awaiting_verdict:
            self.store.put(state.unreviewed(record))
            self._post_status(record, error_status(reason, files_url(repository, pr_number)))

    def block(self, repository: str, number: int, reason: str) -> None:
        record = self._record(repository, number)
        self.store.put(state.block(record, reason))
        if record.phase is state.Phase.awaiting_verdict:
            self._post_status(record, error_status(reason, files_url(repository, number)))
