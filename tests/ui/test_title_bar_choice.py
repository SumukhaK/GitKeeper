"""Settings, General, Title bar: which picture lies behind the title bar."""

import sqlite3
from contextlib import closing

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest
from test_qml_accessibility import find_control, load_main_window, show_section
from test_settings_viewmodel import make_config
from test_title_band import band_of
from test_title_strip import set_strip

from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.settings import SettingsViewModel

STYLES = ["Breath", "Katana", "Water", "Kintsugi", "Eclipse"]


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


def choose(window, index):
    """Go to that entry of the list with the arrow keys."""
    row = find_control(window, "settingsTitleBar")
    row.forceActiveFocus()
    steps = index - row.property("currentIndex")
    for _ in range(abs(steps)):
        QTest.keyClick(window, Qt.Key_Down if steps > 0 else Qt.Key_Up)
    return row


def test_the_pictures_take_turns_until_the_owner_chooses(tmp_path):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        assert SettingsViewModel(store, make_config()).titleBar == "turns"


@pytest.mark.parametrize("name", ["turns", *STYLES])
def test_the_choice_is_there_after_a_restart(tmp_path, name):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        settings = SettingsViewModel(store, make_config())
        settings.setTitleBar("Katana")
        settings.setTitleBar(name)
        assert settings.titleBar == name
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        assert store.get_setting("titleBar", "") == name
        assert SettingsViewModel(store, make_config()).titleBar == name


def test_a_style_of_a_newer_version_counts_as_taking_turns(tmp_path):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.set_setting("titleBar", "Aurora")
        settings = SettingsViewModel(store, make_config())
        assert settings.titleBar == "turns"
        settings.setTitleBar("Aurora")
        assert settings.titleBar == "turns"


def test_the_row_lists_taking_turns_and_then_every_style(window):
    row = find_control(window, "settingsTitleBar")
    assert row.property("values").toVariant() == ["turns", *STYLES]
    assert row.property("count") == 1 + len(STYLES)
    assert row.property("displayText") == "take turns"


def test_the_band_follows_the_choice_at_once(window):
    assert band_of(window).property("shown") == STYLES[0]
    for index, name in enumerate(STYLES, start=1):
        choose(window, index)
        assert window.settings.titleBar == name
        assert name in (band_of(window).property("shown"), band_of(window).property("next"))
    choose(window, 0)
    assert window.settings.titleBar == "turns"
    assert band_of(window).property("style") == "turns"


def test_a_choice_that_cannot_be_saved_goes_back(window, monkeypatch):
    def refuse(*_):
        raise sqlite3.OperationalError("read only")

    monkeypatch.setattr(window.settings._store, "set_setting", refuse)
    row = choose(window, 1)
    assert window.settings.titleBar == "turns"
    assert row.property("currentIndex") == 0


@pytest.mark.parametrize("language", ["en", "es", "fr", "de", "zh"])
def test_the_row_fits_and_keeps_its_choice_in_every_language(application, language):
    translator = Translator()
    _, engine, window, settings, _ = load_main_window(translator=translator)
    settings.setTitleBar("Katana")
    window.setProperty("panelVisible", True)
    window.resize(720, 500)
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, "general")
    translator.set_language(language)
    QTest.qWait(20)
    row = find_control(window, "settingsTitleBar")
    text = translator.strings["settings.titleBar"]
    assert row.property("currentIndex") == 1 + STYLES.index("Katana")
    assert row.property("displayText") == translator.strings["settings.titleBarKatana"]
    label = row.parentItem().childItems()[0].childItems()[0]
    assert label.property("text") == text and not label.property("truncated")
    assert row.x() + row.width() <= row.parentItem().width()
    engine.deleteLater()
