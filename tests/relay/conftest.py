import threading
from types import SimpleNamespace

import pytest

from gitkeeper.relay import opencode


@pytest.fixture(autouse=True)
def _no_real_credential_store(monkeypatch):
    """Tests never read the developer's real Windows Credential Manager."""
    from gitkeeper.relay import worker_token

    monkeypatch.setattr(worker_token, "default_backend", lambda: _EmptyBackend())


class _EmptyBackend:
    def read(self, target):
        return None


@pytest.fixture(autouse=True)
def _no_real_cgrep(monkeypatch):
    """Tests never index a folder with the developer's own cgrep."""
    monkeypatch.setattr("gitkeeper.relay.worker.which", lambda name: None)


@pytest.fixture(autouse=True)
def _runs_allowed():
    """A test that presses Stop doesn't stop the model runs of the next one."""
    yield
    opencode.allow_runs()


@pytest.fixture
def held_model(monkeypatch):
    """A model process that runs until taskkill; clear `exits` to hold it back even then."""
    from tests.relay.test_opencode import _fake_process, completed, event_lines

    started, killed, exits = (threading.Event() for _ in range(3))
    kills = []
    exits.set()

    def runs_until_killed(timeout=None):
        started.set()
        assert killed.wait(5) and exits.wait(5)

    def fake_kill(argv, **kwargs):
        kills.append((argv[-1], threading.current_thread()))
        killed.set()
        return completed()

    reply = event_lines("success.jsonl")
    processes = [_fake_process(4242, runs_until_killed, reply) for _ in range(2)]
    monkeypatch.setattr(opencode.subprocess, "Popen", lambda argv, **_: processes.pop())
    monkeypatch.setattr(opencode.subprocess, "run", fake_kill)
    return SimpleNamespace(started=started, killed=killed, exits=exits, kills=kills)
