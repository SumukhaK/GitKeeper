"""Sign in opens Windows Terminal, else PowerShell, else shows a clear error."""

import subprocess

import pytest
from PySide6.QtGui import QGuiApplication
from test_qml_accessibility import click, find_control, open_settings

from gitkeeper.ui.viewmodels import home as home_module
from gitkeeper.ui.viewmodels.home import HomeViewModel, default_open_terminal

COMMANDS = "gh auth login\ngh auth setup-git\nwsl -d Ubuntu --exec bash -lc 'sarvam-code login'"
POWERSHELL = ["powershell", "-NoExit", "-Command", COMMANDS]
NOT_OPENED = (
    "Could not open a terminal: the sign-in commands are copied, paste them into one yourself."
)


@pytest.fixture
def pc(monkeypatch):
    """A PC with the programs in `installed`; `started` holds what was opened there."""

    class PC:
        installed = set()
        started = []

    def popen(argv, creationflags=0):
        if argv[0] not in PC.installed:
            raise FileNotFoundError(2, "The system cannot find the file specified")
        PC.started.append((argv, creationflags))

    PC.started = []
    monkeypatch.setattr(home_module, "_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(subprocess, "Popen", popen)
    QGuiApplication.clipboard().setText("mine")
    return PC


def test_windows_terminal_opens_when_it_is_installed(pc):
    pc.installed = {"wt.exe", "powershell"}
    assert default_open_terminal(COMMANDS) == "Opened Windows Terminal with the sign-in commands."
    assert pc.started == [(["wt.exe", *POWERSHELL], 0)]
    assert QGuiApplication.clipboard().text() == "mine"


def test_powershell_opens_in_its_own_window_without_windows_terminal(pc):
    pc.installed = {"powershell"}
    assert default_open_terminal(COMMANDS) == "Opened PowerShell with the sign-in commands."
    assert pc.started == [(POWERSHELL, 16)]
    assert QGuiApplication.clipboard().text() == "mine"


def test_the_commands_are_copied_only_when_no_window_opens(pc):
    with pytest.raises(OSError, match="the sign-in commands are copied"):
        default_open_terminal(COMMANDS)
    assert pc.started == [] and QGuiApplication.clipboard().text() == COMMANDS


def test_home_logs_an_error_when_no_window_opens(pc):
    home = HomeViewModel(auth_check=lambda: "")
    home.openTerminal()
    assert (home.activity[-1]["level"], home.activity[-1]["message"]) == ("ERROR", NOT_OPENED)
    pc.installed = {"powershell"}
    home.openTerminal()
    assert home.activity[-1]["level"] == "INFO"


def test_settings_shows_the_error_in_red_until_a_window_opens(pc):
    application, engine, window, _ = open_settings()
    notice = find_control(window, "settingsSignInNotice")
    for installed, text, color in (
        (set(), NOT_OPENED, "#ec7b70"),
        ({"powershell"}, "Opened PowerShell with the sign-in commands.", "#9dbb86"),
    ):
        pc.installed = installed
        click(window, "settingsSignIn")
        application.processEvents()
        assert notice.property("text") == text and notice.property("visible") is True
        assert notice.property("color").name() == color
    engine.deleteLater()
