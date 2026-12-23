import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.errors import GitHubUnavailable
from gitkeeper.relay.github_reads import TaskCandidate
from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.viewmodels.queue import QueueViewModel

A, B = "o/alpha-app", "o/beta"


def task(repository, number, day, blocked=0):
    title = f"Task {number}"
    return TaskCandidate(repository, number, title, "body", f"2026-12-{day:02}T08:00:00Z", blocked)


class GitHub:
    def __init__(self):
        self.tasks = {A: [task(A, 1, 1), task(A, 3, 22)], B: [task(B, 2, 14, 1), task(B, 4, 23)]}
        self.down = set()

    def task_candidates(self, repository):
        if repository in self.down:
            raise GitHubUnavailable()
        return self.tasks[repository]

    def blocked_by_issue_numbers(self, repository, number):
        return (61,)


@pytest.fixture
def queue(tmp_path):
    QApplication.instance() or QApplication([])
    path = tmp_path / "relay.sqlite3"
    github = GitHub()

    def make(run_async=False):
        return QueueViewModel((A, B), github, lambda: RelayStore(path), run_async=run_async)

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
    first, blocked, third, fourth = loaded(queue).rows
    assert first == {
        "key": f"{A}#1",
        "repository": A,
        "number": 1,
        "title": "Task 1",
        "meta": "alpha-app · #1",
        "name": "alpha-app",
        "seal": "AA",
        "hue": 0,
        "position": 1,
        "state": "next",
        "blockedBy": [],
    }
    assert (blocked["state"], blocked["blockedBy"], blocked["hue"]) == ("blocked", [61], 1)
    assert (third["state"], fourth["state"]) == ("ready", "ready")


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


def test_an_unknown_blocker_is_an_error_and_the_task_still_counts_as_blocked(queue):
    def fail(repository, number):
        raise GitHubUnavailable()

    queue.github.blocked_by_issue_numbers = fail
    queue.github.tasks[A][1] = replace(queue.github.tasks[A][1], blockers_known=False)
    model = loaded(queue)
    assert [
        (row["number"], row["blockedBy"]) for row in model.rows if row["state"] == "blocked"
    ] == [(2, []), (3, [])]
    assert [error["repository"] for error in model.errors] == [B, A]


def test_the_layout_is_saved(queue):
    loaded(queue).setMode(GROUPED)
    assert saved(queue).mode == GROUPED
    assert loaded(queue).mode == GROUPED


def test_a_layout_chosen_while_loading_wins_over_the_loaded_one(queue):
    model = loaded(queue)
    fetch = queue.github.blocked_by_issue_numbers

    def choose_meanwhile(repository, number):  # asked after the saved order was read
        model.setMode(GROUPED)
        return fetch(repository, number)

    queue.github.blocked_by_issue_numbers = choose_meanwhile
    model.refresh()
    assert (model.mode, saved(queue).mode) == (GROUPED, GROUPED)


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
