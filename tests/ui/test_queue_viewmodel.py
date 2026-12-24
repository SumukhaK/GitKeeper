import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.viewmodels.queue import QueueViewModel

A, B = "o/alpha-app", "o/beta"
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def task(repository, number, day, blocked=0):
    title = f"Task {number}"
    return TaskCandidate(repository, number, title, "body", f"2026-12-{day:02}T08:00:00Z", blocked)


class GitHub:
    def __init__(self):
        self.tasks = {A: [task(A, 1, 1), task(A, 3, 22)], B: [task(B, 2, 14, 1), task(B, 4, 23)]}
        self.down, self.failure = set(), GitHubUnavailable

    def task_candidates(self, repository):
        if repository in self.down:
            raise self.failure()
        return self.tasks[repository]

    def parked_issues(self, repository):
        if repository in self.down:
            raise self.failure()
        return [SimpleNamespace(number=9, title="Later")] if repository == B else []

    def blocked_by_issue_numbers(self, repository, number):
        return (61,)


@pytest.fixture
def queue(tmp_path):
    QApplication.instance() or QApplication([])
    path = tmp_path / "relay.sqlite3"
    github = GitHub()

    def make(run_async=False, repositories=(A, B), **kwargs):
        return QueueViewModel(
            repositories,
            github,
            lambda: RelayStore(path),
            now=lambda: NOW,
            run_async=run_async,
            **kwargs,
        )

    return SimpleNamespace(make=make, github=github, path=path)


def loaded(queue):
    model = queue.make()
    model.refresh()
    return model


def saved(queue) -> QueueState:
    with closing(RelayStore(queue.path)) as store:
        return store.load_queue()


def numbers(model):
    return [row["number"] for row in model.rows]


def test_rows_follow_the_effective_order_in_both_layouts(queue):
    model = loaded(queue)
    assert (model.mode, numbers(model)) == (MIXED, [1, 2, 3, 4])

    model.setMode(GROUPED)

    assert (model.mode, numbers(model)) == (GROUPED, [1, 3, 2, 4])
    assert [row["position"] for row in model.rows] == [1, 2, 3, 4]
    assert [(group["name"], group["count"]) for group in model.groups] == [
        ("alpha-app", 2),
        ("beta", 2),
    ]


def test_a_row_holds_what_the_page_draws(queue):
    first, blocked, yesterday, today = loaded(queue).rows
    assert first == {
        "key": f"{A}#1",
        "repository": A,
        "number": 1,
        "title": "Task 1",
        "meta": "alpha-app · #1 · opened 22 days ago",
        "name": "alpha-app",
        "seal": "AA",
        "hue": 0,
        "position": 1,
        "state": "next",
        "blockedBy": [],
    }
    assert (blocked["state"], blocked["blockedBy"], blocked["hue"]) == ("blocked", [61], 1)
    assert yesterday["meta"].endswith("opened yesterday")
    assert today["meta"].endswith("opened today")
    assert yesterday["state"] == "ready"


def test_a_filter_or_a_hidden_repository_keeps_the_positions(queue):
    model = loaded(queue)
    model.setFilter("task 3")
    assert [(row["number"], row["position"]) for row in model.rows] == [(3, 3)]
    model.setFilter("BETA")
    assert numbers(model) == [2, 4]
    model.setFilter("")
    model.toggleRepository(A)
    assert [(row["number"], row["position"]) for row in model.rows] == [(2, 2), (4, 4)]
    assert [group["shown"] for group in model.groups] == [False, True]
    assert model.count == 4
    model.toggleRepository(A)
    assert numbers(model) == [1, 2, 3, 4]


def test_parked_lists_the_queued_issues(queue):
    assert loaded(queue).parked == [
        {
            "repository": B,
            "name": "beta",
            "seal": "BE",
            "hue": 1,
            "number": 9,
            "title": "Later",
        }
    ]


def test_one_failing_repository_gives_an_error_and_the_others_still_show(queue):
    queue.github.down = {B}
    model = loaded(queue)
    assert numbers(model) == [1, 3]
    assert [error["repository"] for error in model.errors] == [B]
    assert model.errors[0]["message"]


def test_a_repository_that_stops_answering_keeps_its_last_rows(queue):
    model = loaded(queue)
    queue.github.down = {A}
    model.refresh()
    assert [(row["number"], row["state"]) for row in model.rows] == [
        (1, "stale"),
        (2, "blocked"),
        (3, "stale"),
        (4, "next"),
    ]
    assert [row["name"] for row in model.parked] == ["beta"]


def test_an_unknown_blocker_is_an_error_and_the_task_still_counts_as_blocked(queue):
    def fail(repository, number):
        raise GitHubUnavailable()

    queue.github.blocked_by_issue_numbers = fail
    queue.github.tasks[A][1] = replace(queue.github.tasks[A][1], blockers_known=False)
    model = loaded(queue)
    assert [
        (row["number"], row["blockedBy"]) for row in model.rows if row["state"] == "blocked"
    ] == [(2, []), (3, [])]
    assert [error["repository"] for error in model.errors] == [A, B]


def test_a_task_is_new_until_the_queue_has_been_seen(queue):
    model = loaded(queue)
    assert "new" not in [row["state"] for row in model.rows]  # nothing to compare with yet
    model.markSeen()
    queue.github.tasks[A].append(task(A, 5, 23))

    model.refresh()
    assert [row["number"] for row in model.rows if row["state"] == "new"] == [5]
    again = loaded(queue)
    assert again.rows[-1]["state"] == "new"

    again.markSeen()
    assert loaded(queue).rows[-1]["state"] == "ready"


def test_the_layout_is_saved(queue):
    loaded(queue).setMode(GROUPED)
    assert saved(queue).mode == GROUPED
    assert loaded(queue).mode == GROUPED


@pytest.fixture
def after_reading(monkeypatch):
    """Do something once the saved queue was read, before it is on screen."""
    read = RelayStore.unseen_tasks

    def hook(act):
        def unseen_tasks(self):
            unseen = read(self)
            act()
            return unseen

        monkeypatch.setattr(RelayStore, "unseen_tasks", unseen_tasks)

    return hook


def test_a_layout_chosen_while_loading_wins_over_the_loaded_one(queue, after_reading):
    model = loaded(queue)
    after_reading(lambda: model.setMode(GROUPED))
    model.refresh()
    assert (model.mode, saved(queue).mode) == (GROUPED, GROUPED)


def test_tasks_seen_while_loading_do_not_become_new_again(queue, after_reading):
    loaded(queue).markSeen()
    queue.github.tasks[A].append(task(A, 5, 23))
    model = loaded(queue)
    after_reading(model.markSeen)
    model.refresh()
    assert "new" not in [row["state"] for row in model.rows]


def test_a_failed_save_is_shown(queue, monkeypatch):
    model = loaded(queue)
    monkeypatch.setattr(RelayStore, "update_queue", Mock(side_effect=sqlite3.OperationalError()))
    model.setMode(GROUPED)
    assert [error["repository"] for error in model.errors] == [""]


def test_a_storage_failure_is_an_error_that_names_no_repository(queue, monkeypatch):
    def fail(self, change):
        raise sqlite3.OperationalError()

    monkeypatch.setattr(RelayStore, "update_queue", fail)
    model = loaded(queue)
    assert model.loading is False
    assert [error["repository"] for error in model.errors] == [""]


def wait_for(ready):
    deadline = time.monotonic() + 5
    while not ready():
        assert time.monotonic() < deadline, "the worker never finished"
        QApplication.processEvents()


def test_loading_and_saving_run_off_the_ui_thread(queue):
    model = queue.make(run_async=True)
    model.refresh()
    assert (model.loading, model.rows) == (True, [])
    wait_for(lambda: not model.loading)
    assert numbers(model) == [1, 2, 3, 4]
    model.setMode(GROUPED)
    wait_for(lambda: saved(queue).mode == GROUPED)


@pytest.fixture
def held_back(queue, monkeypatch):
    """GitHub answers with the tasks, and with the details only once the test lets them go."""
    go = threading.Event()
    for name in ("parked_issues", "blocked_by_issue_numbers"):
        answer = getattr(queue.github, name)

        def wait(*args, answer=answer):
            assert go.wait(5)
            return answer(*args)

        monkeypatch.setattr(queue.github, name, wait)
    yield go
    go.set()


def states(model):
    return [(row["number"], row["state"], row["blockedBy"]) for row in model.rows]


def test_the_rows_show_before_the_parked_issues_and_the_blockers(queue, held_back):
    queue.github.tasks[A][0] = replace(queue.github.tasks[A][0], blockers_known=False)
    model = queue.make(run_async=True)
    model.refresh()
    wait_for(lambda: model.rows)
    assert states(model) == [
        (1, "blocked", []), (2, "blocked", []), (3, "next", []), (4, "ready", []),
    ]  # fmt: skip
    assert (model.loading, model.parked) == (True, [])

    model.moveToTop(f"{B}#4")
    held_back.set()
    wait_for(lambda: not model.loading)

    assert states(model) == [
        (4, "next", []), (1, "blocked", [61]), (2, "blocked", [61]), (3, "ready", []),
    ]  # fmt: skip
    assert [row["number"] for row in model.parked] == [9]
    wait_for(lambda: numbers(loaded(queue)) == [4, 1, 2, 3])


def test_a_refresh_never_calls_a_task_ready_from_what_it_knew_before(queue, held_back):
    held_back.set()
    model = queue.make(run_async=True)
    model.refresh()
    wait_for(lambda: not model.loading)
    held_back.clear()
    queue.github.tasks = {A: [task(A, 1, 1, 1), task(A, 3, 22)], B: [task(B, 2, 14)]}

    model.refresh()
    wait_for(lambda: len(model.rows) == 3)

    assert states(model) == [(1, "blocked", []), (2, "next", []), (3, "ready", [])]
    held_back.set()
    wait_for(lambda: not model.loading)
    assert states(model)[0] == (1, "blocked", [61])


def test_a_repository_whose_details_fail_keeps_its_tasks(queue):
    def fail(repository):
        raise GitHubUnavailable()

    queue.github.parked_issues = fail
    model = loaded(queue)
    assert numbers(model) == [1, 2, 3, 4]
    assert [error["repository"] for error in model.errors] == [A, B]
    assert (model.loading, model.offline) == (False, False)


def test_a_build_that_ends_while_the_details_load_is_looked_up_again(queue, held_back):
    model = queue.make(run_async=True)
    model.setBuilding(f"{A}#1")
    model.refresh()
    wait_for(lambda: model.rows)
    model.setBuilding("")
    assert numbers(model) == [2, 3, 4]
    queue.github.tasks[A].pop(0)  # its pull request is open now

    held_back.set()
    wait_for(lambda: not model.loading)
    assert numbers(model) == [2, 3, 4]


def test_saved_follows_the_language_at_once(queue):
    model = queue.make()
    model._show_saved()
    assert model.notice == "Saved"
    changes = []
    model.changed.connect(lambda: changes.append(model.notice))

    model._translator.set_language("de")

    assert changes == ["Gespeichert"]


def test_copying_a_prompt_says_what_happened(queue):
    def unavailable(found):
        raise GitHubUnavailable()

    for prompt, notice in (
        (lambda found: "Do it", "Worker prompt copied"),
        (lambda found: "", "This repository has no task prompt"),
        (unavailable, str(GitHubUnavailable())),
    ):
        model = queue.make(prompt=prompt)
        model.refresh()
        model.copyPrompt(A, 1)
        assert model.notice == notice
