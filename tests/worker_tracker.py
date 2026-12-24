"""Keep a view model alive until the background threads it started have finished."""

import threading
from collections.abc import Callable

PREFIX = "gitkeeper-"


class WorkerTracker:
    """Hold each GitKeeper worker's target until the worker has been joined.

    A worker's target closes over the view model that started it. If a test drops
    its own reference first, the worker becomes the last owner, and the QObject is
    destroyed on the worker thread while the main thread delivers the worker's
    queued result to it. Holding the target here keeps that last release on the
    main thread, after the worker has finished.
    """

    def __init__(self, prefix: str = PREFIX) -> None:
        self._prefix = prefix
        self._workers: list[tuple[threading.Thread, object]] = []

    def started(self, thread: threading.Thread, target: object) -> None:
        if thread.name.startswith(self._prefix):
            self._workers.append((thread, target))

    def finish(self, timeout: float, deliver: Callable[[], None] = lambda: None) -> list[str]:
        """Join every tracked worker; return the names of those still running.

        `deliver` hands a worker's queued results to the view model. A result can
        start the next worker, which the loop then reaches too.
        """
        stuck = []
        for thread, _ in self._workers:
            if thread.ident is not None:
                thread.join(timeout)
            if thread.is_alive():
                stuck.append(thread.name)
            deliver()
        return stuck

    def release(self) -> None:
        self._workers.clear()
