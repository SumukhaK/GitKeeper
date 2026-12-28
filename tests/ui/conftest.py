import pytest
from PySide6.QtWidgets import QApplication

from gitkeeper.relay.engine import EngineStatus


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
def fake_detection(monkeypatch):
    """No UI test starts a real coding tool; a test can override this with its own engines."""
    status = EngineStatus(True, "1.0.7", "")
    monkeypatch.setattr("gitkeeper.relay.engines.detect_all", lambda: {"opencode": status})
