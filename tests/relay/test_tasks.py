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


def github(issue):
    client = Mock()
    client.next_task_issue.return_value = issue
    return client


def test_find_next_task_returns_the_ready_issue_with_branch_and_prompt():
    client = github(IssueDetails(306, "Home: expose next task state", "Scope\n\n- data", True))

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert task == NextTask(
        REPO,
        306,
        "Home: expose next task state",
        "feature/home-expose-next-task-state",
        "#306: Home: expose next task state\nScope\n\n- data",
    )
    client.next_task_issue.assert_called_once_with(REPO)


def test_find_next_task_is_none_when_no_ready_issue():
    assert find_next_task(REPO, github(None), {REPO: {"task": TEMPLATE}}) is None


def test_find_next_task_surfaces_github_errors():
    client = github(None)
    client.next_task_issue.side_effect = GitHubUnavailable()

    with pytest.raises(GitHubUnavailable):
        find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})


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
