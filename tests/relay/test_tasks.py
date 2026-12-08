from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.github_reads import IssueDetails
from gitkeeper.relay.tasks import NextTask, find_next_task

REPO = "SumukhaK/GitKeeper"
TEMPLATE = (
    "#<ISSUE_NUMBER>: <ISSUE_TITLE>\n"
    "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>"
)


def github(issue, blocked_by=()):
    client = Mock()
    client.next_task_issue.return_value = issue
    client.blocked_by_issue_numbers.return_value = blocked_by
    return client


def test_find_next_task_returns_the_ready_issue_with_the_full_contract():
    client = github(IssueDetails(306, "Home: expose next task state", "Scope\n\n- data", True))

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert task == NextTask(
        repository=REPO,
        number=306,
        title="Home: expose next task state",
        body="Scope\n\n- data",
        url=f"https://github.com/{REPO}/issues/306",
        state="ready",
        blocked_by=(),
        branch="feature/home-expose-next-task-state",
        prompt="#306: Home: expose next task state\nScope\n\n- data",
        prompt_available=True,
    )
    client.next_task_issue.assert_called_once_with(REPO)
    client.blocked_by_issue_numbers.assert_called_once_with(REPO, 306)


def test_find_next_task_marks_the_oldest_task_blocked_by_open_issues():
    client = github(
        IssueDetails(307, "Home: Next-task card QML", "Body", True), blocked_by=(300, 305)
    )

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert (task.state, task.blocked_by) == ("blocked", (300, 305))
    assert task.prompt_available is True


def test_find_next_task_is_none_when_no_ready_issue():
    assert find_next_task(REPO, github(None), {REPO: {"task": TEMPLATE}}) is None


def test_find_next_task_surfaces_github_errors():
    client = github(None)
    client.next_task_issue.side_effect = GitHubUnavailable()

    with pytest.raises(GitHubUnavailable):
        find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})


def test_missing_template_leaves_prompt_unavailable():
    client = github(IssueDetails(306, "Home: expose next task state", "Body", True))

    task = find_next_task(REPO, client, {})

    assert (task.prompt, task.prompt_available, task.state) == ("", False, "ready")


@pytest.mark.parametrize(
    ("title", "branch"),
    [
        ("Home: expose next task state", "feature/home-expose-next-task-state"),
        (
            "AT-07 · Connected desktops and End session",
            "feature/at-07-connected-desktops-and-end-session",
        ),
        ("...#!?", "feature/task-8"),
        ("x" * 80, "feature/" + "x" * 50),
    ],
)
def test_branch_is_deterministic_and_safe(title, branch):
    client = github(IssueDetails(8, title, "Body", True))

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert task.branch == branch
