"""What OpenCode started ends with GitKeeper, also when GitKeeper is killed (#783)."""

import os
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitkeeper.relay import opencode
from tests.relay.test_opencode import _fake_process

SRC = Path(__file__).parents[2] / "src"
# The child starts a grandchild, and each of them keeps a connection open until it ends.
CONNECT = "import socket,time; s=socket.create_connection(('127.0.0.1',{port})); s.send(b'x'); "
GRANDCHILD = CONNECT + "time.sleep(60)"
CHILD = CONNECT + "import subprocess,sys; subprocess.run([sys.executable,'-c',{grandchild!r}])"
APP = (
    "import sys; from gitkeeper.relay.opencode import run_opencode; "
    "run_opencode([sys.executable,'-c',{child!r}], timeout_s=60)"
)


def _has_ended(connection):
    """False when the process at the other end still runs after ten seconds."""
    connection.settimeout(10)
    try:
        return connection.recv(1) == b""
    except ConnectionResetError:
        return True
    except TimeoutError:
        return False


@pytest.mark.skipif(os.name != "nt", reason="a Windows job object ends the processes")
def test_opencode_and_what_it_started_end_when_gitkeeper_is_killed():
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(30)
        port = server.getsockname()[1]
        child = CHILD.format(port=port, grandchild=GRANDCHILD.format(port=port))
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        app = subprocess.Popen([sys.executable, "-c", APP.format(child=child)], env=env)
        try:
            connections = [server.accept()[0] for _ in range(2)]
            assert [connection.recv(1) for connection in connections] == [b"x", b"x"]
        finally:
            app.kill()  # TerminateProcess, as Task Manager does.
        ended = [_has_ended(connection) for connection in connections]
        for connection in connections:
            connection.close()
    assert ended == [True, True]


@pytest.fixture
def tied(monkeypatch):
    """The processes that were tied to GitKeeper's life."""
    found = []
    monkeypatch.setattr(opencode, "end_with_gitkeeper", found.append)
    process = _fake_process(4242, lambda timeout=None: None)
    monkeypatch.setattr(opencode.subprocess, "Popen", lambda argv, **_: process)
    return SimpleNamespace(found=found, process=process)


def test_a_model_run_of_opencode_is_tied_to_gitkeeper(tied):
    opencode.run_opencode(["opencode", "run"], timeout_s=5)
    assert tied.found[0] is tied.process


def test_another_command_is_not_tied_unless_it_asks(tied):
    opencode.run_process(["wsl.exe", "--exec", "true"], timeout=5)
    assert tied.found == []
