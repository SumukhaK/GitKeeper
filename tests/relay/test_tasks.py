from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.github_reads import IssueDetails
from gitkeeper.relay.tasks import find_next_task

REPO = "SumukhaK/GitKeeper"
TEMPLATE = (
    "#<ISSUE_NUMBER>: <ISSUE_TITLE> (<BASE_BRANCH>)\n"
    "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>"
)


def github(issue, blocked_by=()):
    client = Mock()
    client.next_task_issue.return_value = issue
    client.blocked_by_issue_numbers.return_value = blocked_by
    client.integration_branch.return_value = "develop"
    return client


def test_find_next_task_returns_the_ready_issue_with_the_full_contract():
    client = github(IssueDetails(306, "Home: expose next task state", "Scope\n\n- data", True))

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert (task.repository, task.number, task.title) == (
        REPO,
        306,
        "Home: expose next task state",
    )
    assert (task.body, task.url, task.state) == (
        "Scope\n\n- data",
        f"https://github.com/{REPO}/issues/306",
        "ready",
    )
    assert (task.blocked_by, task.branch) == ((), "feature/306-home-expose-next-task-state")
    assert (task.prompt, task.prompt_available) == (
        "#306: Home: expose next task state (develop)\nScope\n\n- data",
        True,
    )
    client.next_task_issue.assert_called_once_with(REPO)


def test_find_next_task_marks_the_oldest_task_blocked_by_open_issues():
    client = github(
        IssueDetails(307, "Home: Next-task card QML", "Body", True), blocked_by=(300, 305)
    )

    task = find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})

    assert (task.state, task.blocked_by) == ("blocked", (300, 305))


def test_find_next_task_is_none_when_no_ready_issue():
    assert find_next_task(REPO, github(None), {REPO: {"task": TEMPLATE}}) is None


def test_find_next_task_surfaces_github_errors():
    client = github(None)
    client.next_task_issue.side_effect = GitHubUnavailable()

    with pytest.raises(GitHubUnavailable):
        find_next_task(REPO, client, {REPO: {"task": TEMPLATE}})


def test_missing_template_and_slug_title_are_handled():
    client = github(IssueDetails(8, "...#!?", "Body", True))

    task = find_next_task(REPO, client, {})

    assert (task.branch, task.prompt, task.prompt_available, task.state) == (
        "feature/8-task",
        "",
        False,
        "ready",
    )


def test_task_prompt_names_the_repository_integration_branch():
    client = github(IssueDetails(27, "AT-08", "Body", True))

    task = find_next_task(REPO, client, {REPO: {"task": "Branch from <BASE_BRANCH>."}})

    assert task.prompt == "Branch from develop."
    client.integration_branch.assert_called_once_with(REPO)
