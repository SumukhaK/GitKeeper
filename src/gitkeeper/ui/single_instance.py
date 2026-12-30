"""Keep one GitKeeper per data folder: a second start shows the window that is open."""

import ctypes
import hashlib
import os
import sys
import time
from collections.abc import Callable
from enum import Enum, auto
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from gitkeeper.ui.icon import window_icon

_ANY_PROCESS = -1  # ASFW_ANY
_STEP_MS = 200


class Start(Enum):
    first = auto()
    shown = auto()
    no_answer = auto()


class SingleInstance:
    """The lock says who is first; the local server only passes on "show yourself"."""

    def __init__(self, folder: Path, wait_ms: int = 10_000) -> None:
        folder = folder.resolve()
        self._path = folder / "gitkeeper.lock"
        self._lock = QLockFile(str(self._path))
        # Qt still takes over the lock of a process that is gone.
        self._lock.setStaleLockTime(0)
        self._wait = wait_ms / 1000
        digest = hashlib.sha256(os.path.normcase(folder).encode()).hexdigest()
        self._name = f"GitKeeper-{digest[:16]}"
        self._server: QLocalServer | None = None
        self.problem = ""

    def claim(self) -> Start:
        """Become the first copy, or get the first copy to show its window."""
        deadline = time.monotonic() + self._wait
        socket = QLocalSocket()
        while True:
            if self._is_first():
                return Start.first
            if socket.state() is QLocalSocket.LocalSocketState.UnconnectedState:
                if sys.platform == "win32":  # Only this copy may hand over the focus.
                    ctypes.windll.user32.AllowSetForegroundWindow(_ANY_PROCESS)
                socket.connectToServer(self._name)
            # The answer comes from the first copy's event loop, so a copy that is still
            # starting, or already closing, accepts the connection but doesn't answer.
            if socket.waitForConnected(_STEP_MS) and socket.waitForReadyRead(_STEP_MS):
                return Start.shown
            if time.monotonic() >= deadline:
                return Start.no_answer

    def _is_first(self) -> bool:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.problem = str(error)
            return True
        # Twice: the lock can disappear between a failed try and the look at the file.
        for _ in range(2):
            if self._lock.tryLock(_STEP_MS):
                return True
            # Windows reports a folder without write permission as a lock that is taken.
            if self._lock.error() is QLockFile.LockError.LockFailedError and self._path.exists():
                return False
        self.problem = f"{self._path} can't be written"
        return True

    def listen(self, show: Callable[[], object]) -> None:
        """Call show() for every later start. Needs the QApplication."""
        if self.problem:
            return
        server = self._server = QLocalServer()

        def answer() -> None:
            while (socket := server.nextPendingConnection()) is not None:
                socket.disconnected.connect(socket.deleteLater)
                show()
                socket.write(b"shown")
                socket.flush()

        server.newConnection.connect(answer)
        QLocalServer.removeServer(self._name)  # A crash can leave one behind.
        server.listen(self._name)

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
        self._lock.unlock()


def tell_no_answer(text: str) -> None:
    application = QApplication.instance() or QApplication([])
    application.setWindowIcon(window_icon())
    QMessageBox.warning(None, "GitKeeper", text)
