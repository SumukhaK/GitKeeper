from gitkeeper.queue.models import CheckConclusion, CheckResult, CheckState
from gitkeeper.relay.github_reads import IssueDetails, PrDetails
from gitkeeper.relay.state import Phase, PrRecord

REPO = "SumukhaK/Setu-mobile"
HEAD = "a" * 40
NEW_HEAD = "b" * 40
CHECKS = ("unit-tests", "detekt")


class FakeRelay:
    def __init__(self, phase: Phase = Phase.review_needed) -> None:
        self.record = PrRecord(
            REPO,
            56,
            HEAD,
            phase,
            1,
            2,
            HEAD if phase is Phase.ready_to_merge else None,
            "ci_infrastructure" if phase is Phase.blocked else None,
        )
        self.records = [self.record]
        self.pr = PrDetails(
            56,
            "Add fox pet",
            "PR body",
            f"https://github.com/{REPO}/pull/56",
            HEAD,
            "feature/fox",
            REPO,
            "SumukhaK",
            False,
            True,
            False,
            59,
        )
        self.issue = IssueDetails(59, "R14 Reviews QML", "Issue body", True)
        self.task = IssueDetails(60, "R15 Config", "Task body", True)
        self.diff = "+ fox spirit"
        self.checks = CheckState(
            HEAD,
            CHECKS,
            (
                CheckResult("unit-tests", "1", HEAD, CheckConclusion.failure),
                CheckResult("detekt", "2", HEAD, CheckConclusion.success),
            ),
        )
        self.annotations = {1: ("AssertionError: expected fox",)}
        self.prompt = None
        self.comments = []
        self.merges = []
        self.errors = {}

    def _call(self, name: str) -> None:
        if name in self.errors:
            raise self.errors[name]

    def list_active(self):
        self._call("list_active")
        return [record for record in self.records if record.phase is not Phase.done]

    def get(self, repo, number):
        self._call("get")
        return next(
            (
                record
                for record in self.records
                if (record.repository, record.number) == (repo, number)
            ),
            None,
        )

    def get_prompt(self, repo, number):
        return self.prompt

    def put(self, record, *, worker_prompt=None):
        self._call("put")
        self.records = [record]
        self.record = record
        if worker_prompt is not None:
            self.prompt = worker_prompt

    def get_pr_details(self, repository, number):
        self._call("get_pr_details")
        return self.pr

    def get_issue(self, repository, number):
        self._call("get_issue")
        return self.issue

    def get_pr_diff(self, repository, number):
        self._call("get_pr_diff")
        return self.diff

    def get_check_state(self, repository, pr_number, head_sha, required_check_ids):
        self._call("get_check_state")
        return self.checks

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

    def next_task_issue(self, repository):
        self._call("next_task_issue")
        return self.task
