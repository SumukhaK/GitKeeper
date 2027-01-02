"""The drop-down lists in Settings: one look, a highlight in sight, a saved motion choice."""

import sqlite3
from contextlib import closing

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from test_qml_accessibility import find_control, open_settings, show_section
from test_settings_viewmodel import make_config

from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.viewmodels.settings import SettingsViewModel

MODELS = [f"opencode-go/model-{n}" for n in range(40)]


@pytest.fixture
def window(application):
    _, engine, window, settings = open_settings()
    window.settings = settings
    yield window
    engine.deleteLater()


@pytest.fixture
def catalog(window, application):
    """Add model's list of 40 models, open, with the mouse out of its way."""
    combo = window.findChild(QObject, "addModelSheetCatalog")
    window.findChild(QObject, "addModelSheet").open()
    combo.setProperty("model", MODELS)
    combo.setProperty("visible", True)
    combo.forceActiveFocus()
    QTest.mouseMove(window, QPoint(1, 1))
    QTest.keyClick(window, Qt.Key_Space)
    application.processEvents()
    return combo


def rows_of(combo):
    return combo.findChild(QObject, "comboOptions")


def in_sight(combo):
    """Whether the whole highlighted row is inside the visible part of the list."""
    rows = rows_of(combo)
    row = rows.property("currentItem")
    top = row.y() - rows.property("contentY")
    return rows.property("currentIndex") == combo.property("highlightedIndex") and (
        top >= -0.5 and top + row.height() <= rows.height() + 0.5
    )


def test_the_arrow_keys_keep_the_highlighted_row_in_sight(window, catalog):
    for key, last in ((Qt.Key_Down, 39), (Qt.Key_Up, 0)):
        for _ in range(40):
            QTest.keyClick(window, key)
            assert in_sight(catalog), catalog.property("highlightedIndex")
        assert catalog.property("highlightedIndex") == last


def test_end_and_home_show_the_last_and_the_first_row(window, catalog):
    for key, index in ((Qt.Key_End, 39), (Qt.Key_Home, 0)):
        QTest.keyClick(window, key)
        assert catalog.property("highlightedIndex") == index
        assert in_sight(catalog)


def test_an_opened_list_shows_the_choice_made_before(window, catalog, application):
    QTest.keyClick(window, Qt.Key_Escape)
    catalog.setProperty("currentIndex", 30)
    QTest.keyClick(window, Qt.Key_Space)
    application.processEvents()
    assert catalog.property("highlightedIndex") == 30
    assert in_sight(catalog)


def test_hovering_a_row_does_not_move_the_list(window, catalog, qtbot):
    catalog.setProperty("hoverEnabled", True)  # As on Windows.
    rows = rows_of(catalog)
    rows.setProperty("contentY", 14)
    QTest.qWait(30)
    spot = rows.mapToScene(QPointF(40, 60)).toPoint()
    QTest.mouseMove(window, spot)
    QTest.qWait(30)
    QTest.mouseMove(window, spot + QPoint(1, 1))
    qtbot.waitUntil(lambda: catalog.property("highlightedIndex") == 2, timeout=2000)
    assert rows.property("contentY") == 14


def test_every_list_has_the_same_size_text_and_quiet_highlight(window):
    for name in (
        "settingsLanguage",
        "settingsMotionPreference",
        "settingsTitleBar",
        "diagnosticsKeepDays",
        "addModelSheetCatalog",
    ):
        combo = window.findChild(QObject, name)
        assert combo.property("font").pixelSize() == 14, name
        assert combo.property("implicitHeight") == 36, name
        assert QColor(combo.property("optionHighlightFill")) == QColor("#262624"), name


@pytest.mark.parametrize(
    ("choice", "index"), [("system", 0), ("reduced", 1), ("disabled", 2), ("", 0)]
)
def test_the_motion_choice_is_there_after_a_restart(tmp_path, window, application, choice, index):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        SettingsViewModel(store, make_config()).set_motion_preference(choice)
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        assert SettingsViewModel(store, make_config()).motion_preference == choice
    show_section(window, "general")
    window.settings.set_motion_preference(choice)
    application.processEvents()
    assert find_control(window, "settingsMotionPreference").property("currentIndex") == index


def test_the_motion_box_keeps_its_choice_in_another_language(window, application):
    show_section(window, "general")
    combo = find_control(window, "settingsMotionPreference")
    combo.forceActiveFocus()
    QTest.keyClick(window, Qt.Key_Down)
    assert window.settings.motion_preference == "reduced"
    i18n = window.findChild(QObject, "settingsLanguage")
    i18n.forceActiveFocus()
    QTest.keyClick(window, Qt.Key_Down)
    application.processEvents()
    assert combo.property("displayText") == "Reducido"
    assert combo.property("currentIndex") == 1


def test_a_motion_choice_that_cannot_be_saved_goes_back(tmp_path, monkeypatch):
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        settings = SettingsViewModel(store, make_config())

        def refuse(key, value):
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(store, "set_setting", refuse)
        settings.set_motion_preference("reduced")
        assert settings.motion_preference == ""
