"""Settings, General, Title bar animation: off is Windows' own title bar after a restart."""

import sqlite3
from contextlib import closing
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_qml_accessibility import find_control, load_main_window, show_section
from test_settings_viewmodel import make_config
from test_title_band import art_of, band_of, moves
from test_title_strip import set_strip

from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.viewmodels.settings import SettingsViewModel


@pytest.fixture
def window(application):
    _, engine, window, settings, _ = load_main_window()
    window.settings = settings
    window.setProperty("panelVisible", True)
    set_strip(window, 25)
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, "general")
    yield window
    engine.deleteLater()


def press(window):
    """Press the switch with the keyboard."""
    switch = find_control(window, "settingsTitleBarMotion")
    switch.forceActiveFocus()
    QTest.keyClick(window, Qt.Key_Space)
    return switch


def start(monkeypatch, store, check):
    """Start GitKeeper as __main__ does, and look at its window once it is there."""
    running = Mock()
    running.exec.side_effect = lambda: check(QApplication.topLevelWindows()[-1]) or 0
    monkeypatch.setattr(ui_app, "QApplication", Mock(return_value=running))
    for name in ("window_icon", "TrayIcon", "taskbar", "QQuickStyle", "_use_one_chinese_font"):
        monkeypatch.setattr(ui_app, name, Mock())
    settings = SettingsViewModel(store, make_config())
    assert ui_app.main(argv=[], store=store, settings_view_model=settings) == 0
    return running.styleHints().setColorScheme


def test_the_title_bar_moves_until_the_owner_turns_it_off(tmp_path):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        settings = SettingsViewModel(store, make_config())
        assert settings.titleBarMotion
        settings.setTitleBarMotion(False)
        assert store.get_setting("titleBar.motion", "") == "false"
        assert not SettingsViewModel(store, make_config()).titleBarMotion
        settings.setTitleBarMotion(True)
        assert SettingsViewModel(store, make_config()).titleBarMotion


def test_a_start_with_it_off_brings_the_title_bar_of_windows(monkeypatch, tmp_path):
    seen = []

    def check(window):
        window.setProperty("panelVisible", True)
        seen.append((window.flags(), window.height(), window.minimumHeight()))
        seen.append((window.property("strip"), art_of(window)))
        window.settings.setTitleBarMotion(True)  # Nothing changes before the next start.
        seen.append((window.flags(), window.property("strip"), art_of(window)))

    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.set_setting("titleBar.motion", "false")
        settings = SettingsViewModel(store, make_config())
        scheme = start(monkeypatch, store, lambda w: setattr(w, "settings", settings) or check(w))
    assert seen == [(Qt.Window, 620, 500), (0, None), (Qt.Window, 0, None)]
    scheme.assert_not_called()


def test_a_start_with_it_on_brings_our_title_bar(monkeypatch, tmp_path):
    def check(window):
        window.setProperty("panelVisible", True)
        set_strip(window, 25)
        assert window.flags() & Qt.ExpandedClientAreaHint
        assert (window.height(), window.minimumHeight()) == (645, 525)
        assert art_of(window) is not None

    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        scheme = start(monkeypatch, store, check)
    scheme.assert_called_once_with(Qt.ColorScheme.Dark)


def test_turned_off_while_it_runs_the_picture_stands_still_and_the_window_stays(window):
    def of_the_window():
        return window.flags(), window.height(), window.minimumHeight(), window.property("strip")

    before = of_the_window()
    assert moves(window)
    switch = press(window)
    assert not switch.property("checked")
    assert not moves(window)
    assert not band_of(window).findChild(QObject, "titleClock").property("running")
    assert art_of(window).property("clock") == art_of(window).property("stillAt")
    assert of_the_window() == before
    press(window)
    assert moves(window)
    assert of_the_window() == before


def test_the_choice_of_the_picture_is_greyed_out_and_kept_while_it_is_off(window):
    window.settings.setTitleBar("Katana")
    choice = find_control(window, "settingsTitleBar")
    press(window)
    assert not choice.isEnabled() and choice.opacity() < 0.5
    assert choice.property("currentIndex") == 1 and window.settings.titleBar == "Katana"
    press(window)
    assert choice.isEnabled() and choice.opacity() == 1


def test_a_switch_that_cannot_be_saved_goes_back_and_the_title_bar_goes_on(window, monkeypatch):
    def refuse(*_):
        raise sqlite3.OperationalError("read only")

    monkeypatch.setattr(window.settings._store, "set_setting", refuse)
    switch = press(window)
    assert switch.property("checked")
    assert window.settings.titleBarMotion
    assert moves(window)
