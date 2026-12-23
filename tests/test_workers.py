"""Unit tests for WorkerTracker.

They use their own thread prefix, so the autouse fixture in conftest.py (which
tracks "gitkeeper-" workers) does not also hold their targets.
"""

import gc
import threading
import weakref

from tests.worker_tracker import WorkerTracker


class Owner:
    pass


def start(tracker, name, target):
    thread = threading.Thread(target=target, name=name, daemon=True)
    tracker.started(thread, target)
    thread.start()
    return thread


def test_the_owner_outlives_a_worker_the_test_stopped_referencing():
    tracker, release = WorkerTracker(prefix="unit-"), threading.Event()
    owner = Owner()
    alive = weakref.ref(owner)
    start(tracker, "unit-test", lambda owner=owner: release.wait(2))

    del owner
    gc.collect()
    assert alive() is not None

    release.set()
    assert tracker.finish(timeout=2) == []
    tracker.release()
    gc.collect()
    assert alive() is None


def test_a_worker_started_by_the_result_of_another_is_waited_for_too():
    tracker, release = WorkerTracker(prefix="unit-"), threading.Event()
    started = []

    def deliver():
        if not started:
            started.append(start(tracker, "unit-second", lambda: release.wait(0.2)))

    start(tracker, "unit-first", lambda: None)

    assert tracker.finish(timeout=2, deliver=deliver) == []
    assert not started[0].is_alive()


def test_a_worker_still_running_is_reported_by_name():
    tracker, release = WorkerTracker(prefix="unit-"), threading.Event()
    start(tracker, "unit-stuck", release.wait)

    assert tracker.finish(timeout=0.05) == ["unit-stuck"]
    release.set()
    assert tracker.finish(timeout=2) == []


def test_other_threads_are_not_tracked():
    tracker, release = WorkerTracker(prefix="unit-"), threading.Event()
    start(tracker, "pytest-helper", release.wait)

    assert tracker.finish(timeout=0.05) == []
    release.set()


def test_a_worker_never_collects_the_garbage_of_a_test():
    owner, collected_on = Owner(), []
    owner.itself = owner  # Composed view models refer to each other in a cycle like this.
    weakref.finalize(owner, lambda: collected_on.append(threading.current_thread().name))
    del owner

    worker = threading.Thread(target=lambda: [[] for _ in range(100_000)], name="unit-allocates")
    worker.start()
    worker.join()

    assert collected_on == []
