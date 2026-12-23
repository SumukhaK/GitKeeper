from unittest.mock import Mock

import pytest

from gitkeeper.queue.errors import GitHubAuthorizationError, GitHubUnavailable
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.tasks import all_candidates, pick_next

REPO = "SumukhaK/GitKeeper"
OTHER = "SumukhaK/Setu-mobile"
TEMPLATE = (
    "#<ISSUE_NUMBER>: <ISSUE_TITLE> (<BASE_BRANCH>)\n"
    "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>"
)
TEMPLATES = {REPO: {"task": TEMPLATE}, OTHER: {"task": TEMPLATE}}


def candidate(number, title="Task", body="Body", *, repository=REPO, day=1, blockers=0, known=True):
    created = f"2026-12-{day:02d}T09:00:00Z"
    return TaskCandidate(repository, number, title, body, created, blockers, known)


def github(blocked_by=None, tasks=None):
    """A client whose blocked_by maps issue numbers and whose tasks maps repositories."""
    client = Mock()
    client.blocked_by_issue_numbers.side_effect = lambda _, number: (blocked_by or {})[number]
    client.integration_branch.return_value = "develop"

    def candidates(repository):
        found = tasks[repository]
        if isinstance(found, Exception):
            raise found
        return found

    client.task_candidates.side_effect = candidates
    return client


def test_pick_next_returns_the_ready_task_with_the_full_contract():
    client = github()

    task = pick_next(
        [candidate(306, "Home: expose next task state", "Scope\n\n- data")], client, TEMPLATES
    )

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
    assert task.skipped_blocked == ()
    client.blocked_by_issue_numbers.assert_not_called()


def test_pick_next_skips_blocked_tasks_and_names_them():
    client = github({60: (50,), 61: (60,)})
    waiting = [candidate(60, blockers=1), candidate(61, repository=OTHER, blockers=1)]

    task = pick_next([*waiting, candidate(62), candidate(63)], client, TEMPLATES)

    assert (task.number, task.state, task.blocked_by) == (62, "ready", ())
    assert task.skipped_blocked == ((REPO, 60), (OTHER, 61))
    assert (task.following, task.queue_count) == (((REPO, 63),), 4)


def test_pick_next_names_the_two_ready_tasks_that_follow_without_asking_again():
    client = github()
    after = [candidate(2, blockers=1), candidate(3, repository=OTHER), candidate(4, known=False)]

    task = pick_next([candidate(1), *after, candidate(5), candidate(6)], client, TEMPLATES)

    assert (task.following, task.queue_count) == (((OTHER, 3), (REPO, 5)), 6)
    client.blocked_by_issue_numbers.assert_not_called()


def test_pick_next_returns_the_first_task_as_blocked_when_all_are():
    client = github({307: (300, 305), 308: (307,)})

    task = pick_next([candidate(307, blockers=2), candidate(308, blockers=1)], client, TEMPLATES)

    assert (task.number, task.state, task.blocked_by) == (307, "blocked", (300, 305))
    assert (task.skipped_blocked, task.following, task.queue_count) == ((), (), 2)


@pytest.mark.parametrize("blocked_by, state", [((), "ready"), ((300,), "blocked")])
def test_pick_next_asks_github_when_the_blocker_count_is_unknown(blocked_by, state):
    task = pick_next([candidate(306, known=False)], github({306: blocked_by}), TEMPLATES)

    assert (task.state, task.blocked_by) == (state, blocked_by)


def test_pick_next_is_none_without_candidates():
    assert pick_next([], github(), TEMPLATES) is None


def test_all_candidates_puts_the_oldest_first_across_repositories():
    tasks = {
        REPO: [candidate(60, day=5), candidate(61, day=9)],
        OTHER: [candidate(7, repository=OTHER, day=2), candidate(8, repository=OTHER, day=6)],
    }

    found, errors = all_candidates((REPO, OTHER), github(tasks=tasks))

    assert [task.number for task in found] == [7, 60, 8, 61]
    assert errors == {}


def test_a_failing_repository_does_not_hide_the_others():
    tasks = {REPO: GitHubAuthorizationError(), OTHER: [candidate(7, repository=OTHER)]}

    found, errors = all_candidates((REPO, OTHER), github(tasks=tasks))

    assert [task.number for task in found] == [7]
    assert list(errors) == [REPO]
    assert isinstance(errors[REPO], GitHubAuthorizationError)


def test_pick_next_surfaces_github_errors():
    client = github()
    client.blocked_by_issue_numbers.side_effect = GitHubUnavailable()

    with pytest.raises(GitHubUnavailable):
        pick_next([candidate(306, blockers=1)], client, TEMPLATES)


def test_missing_template_and_slug_title_are_handled():
    task = pick_next([candidate(8, "...#!?")], github(), {})

    assert (task.branch, task.prompt, task.prompt_available, task.state) == (
        "feature/8-task",
        "",
        False,
        "ready",
    )


def test_task_prompt_names_the_repository_integration_branch():
    client = github()

    task = pick_next([candidate(27)], client, {REPO: {"task": "Branch from <BASE_BRANCH>."}})

    assert task.prompt == "Branch from develop."
    client.integration_branch.assert_called_once_with(REPO)
