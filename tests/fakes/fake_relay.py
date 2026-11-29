from functools import partial
from types import SimpleNamespace

from gitkeeper.queue.models import CheckConclusion
from gitkeeper.relay.github_reads import IssueDetails
from gitkeeper.relay.state import Phase, PrRecord

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
NEW_HEAD = "b" * 40
CHECKS = ("unit-tests", "detekt")


class FakeRelay:
    def __init__(self, phase: Phase = Phase.review_needed) -> None:
        reviewed = HEAD if phase is Phase.ready_to_merge else None
        reason = "ci_infrastructure" if phase is Phase.blocked else None
        self.record = PrRecord(REPO, 56, HEAD, phase, 1, 2, reviewed, reason)
        self.records = [self.record]
        self.pr = SimpleNamespace(
            number=56,
            title="Add fox pet",
            body="PR body",
            url="",
            head_sha=HEAD,
            head_ref="feature/fox",
            linked_issue=59,
            is_open=True,
            is_merged=False,
        )
        self.issue = IssueDetails(59, "R14 Reviews QML", "Issue body", True)
        self.task = IssueDetails(60, "R15 Config", "Task body", True)
        self.diff = "+ fox spirit"
        failed = SimpleNamespace(
            check_id="unit-tests",
            check_run_id="1",
            head_sha=HEAD,
            conclusion=CheckConclusion.failure,
        )
        self.checks = SimpleNamespace(head_sha=HEAD, results=(failed,))
        self.annotations = {1: ("AssertionError: expected fox",)}
        self.prompt, self.comments, self.merges, self.errors = None, [], [], {}
        for name, attribute in (
            ("get_pr_details", "pr"),
            ("get_issue", "issue"),
            ("get_pr_diff", "diff"),
            ("get_check_state", "checks"),
            ("next_task_issue", "task"),
        ):
            setattr(self, name, partial(self._read, name, attribute))

    def _call(self, name: str) -> None:
        if name in self.errors:
            raise self.errors[name]

    def _read(self, name: str, attribute: str):
        self._call(name)
        return getattr(self, attribute)

    def list_active(self):
        self._call("list_active")
        return [record for record in self.records if record.phase is not Phase.done]

    def get(self, repo, number):
        self._call("get")
        return next((r for r in self.records if r.repository == repo and r.number == number), None)

    def put(self, record, *, worker_prompt=None):
        self._call("put")
        self.records = [record]
        self.record = record
        if worker_prompt is not None:
            self.prompt = worker_prompt

    def get_check_annotations(self, repository, check_run_id):
        self._call("get_check_annotations")
        return self.annotations.get(check_run_id, ())

    def post_pr_comment(self, repository, pr_number, body):
        self._call("post_pr_comment")
        self.comments.append((repository, pr_number, body))
        return "comment-1"

    def merge_pull_request(self, repository, pr_number, *, expected_head_sha):
        self._call("merge_pull_request")
        self.merges.append((repository, pr_number, expected_head_sha))
        return "merge-1"
