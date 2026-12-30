import gc
import os
import sys
import threading

if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["WINDIR"], "Fonts"))

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.worker_tracker import WorkerTracker  # noqa: E402


@pytest.fixture(autouse=True)
def localappdata_is_temporary(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


@pytest.fixture(autouse=True)
def view_models_die_on_the_main_thread(monkeypatch):
    """The app keeps its view models for its whole run; tests must keep that rule too.

    A dropped view model may only be destroyed on the main thread, after its workers
    ended. Python collects garbage on whichever thread allocates next, so collection
    waits until the test is over.
    """
    tracker = WorkerTracker()
    original_init = threading.Thread.__init__

    def tracked_init(thread, *args, **kwargs):
        original_init(thread, *args, **kwargs)
        tracker.started(thread, kwargs.get("target", args[1] if len(args) > 1 else None))

    monkeypatch.setattr(threading.Thread, "__init__", tracked_init)
    gc.disable()
    yield
    application = QApplication.instance()
    if application is None:
        stuck = tracker.finish(timeout=5)
    else:
        stuck = tracker.finish(timeout=5, deliver=application.processEvents)
    tracker.release()
    gc.enable()
    assert not stuck, f"background threads still running when the test ended: {stuck}"
