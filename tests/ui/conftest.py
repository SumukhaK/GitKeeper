import threading

import pytest
from PySide6.QtWidgets import QApplication
from worker_tracker import WorkerTracker


class MemoryCredentials:
    """Stands in for Windows Credential Manager, so UI tests never touch the real one."""

    def __init__(self):
        self.entries = {}

    def read(self, target):
        return self.entries.get(target)

    def write(self, target, blob):
        self.entries[target] = blob

    def delete(self, target):
        self.entries.pop(target, None)


@pytest.fixture(autouse=True, scope="session")
def application():
    """Signals from a worker thread arrive only while an application exists."""
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    memory = MemoryCredentials()
    monkeypatch.setattr("gitkeeper.relay.go_key.default_backend", lambda: memory)
    return memory


@pytest.fixture(autouse=True)
def view_models_outlive_their_workers(monkeypatch):
    """The app keeps its view models for its whole run; tests must keep that rule too."""
    tracker = WorkerTracker()
    original_init = threading.Thread.__init__

    def tracked_init(thread, *args, **kwargs):
        original_init(thread, *args, **kwargs)
        tracker.started(thread, kwargs.get("target", args[1] if len(args) > 1 else None))

    monkeypatch.setattr(threading.Thread, "__init__", tracked_init)
    yield
    stuck = tracker.finish(timeout=5)
    application = QApplication.instance()
    if application is not None:
        application.processEvents()
    tracker.release()
    assert not stuck, f"background threads still running when the test ended: {stuck}"
