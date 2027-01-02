"""Settings says what is true: states in one piece, models offered once, no stale note."""

import threading

import pytest
import shiboken6
from PySide6.QtCore import QObject
from PySide6.QtGui import QFont, QFontMetrics
from test_qml_accessibility import find_control, open_settings, show_section
from test_settings_viewmodel import FakeStore, make_config

from gitkeeper.ui.i18n import LANGUAGES, Translator
from gitkeeper.ui.viewmodels.settings import SettingsViewModel

LONG = "deepseek/deepseek-v4.1-flash-experimental-free-with-a-much-longer-name-than-most"
CODES = [code for code, _ in LANGUAGES]


@pytest.mark.parametrize("width", [720, 900])
@pytest.mark.parametrize("language", CODES)
def test_a_long_model_name_never_breaks_the_state_inside_a_word(application, language, width):
    translator = Translator()
    translator.language = language
    _, engine, window, settings = open_settings(translator=translator)
    window.setWidth(width)
    settings._catalog.append(LONG)
    settings.addModel("review", LONG)
    application.processEvents()
    row = len(settings.reviewModels) - 1

    state = find_control(window, f"settingsReviewState{row}")
    metrics = QFontMetrics(QFont(state.property("font")))
    words = state.property("text").split(" ")
    room = state.width() - state.property("leftPadding") - state.property("rightPadding")
    assert max(metrics.horizontalAdvance(word) for word in words) <= room
    assert state.property("lineCount") <= len(words)
    assert find_control(window, f"settingsReviewName{row}").property("truncated")
    engine.deleteLater()


def test_the_french_hint_says_to_type_the_name_here():
    translator = Translator()
    translator.language = "fr"
    hint = translator.text("settings.addModel.testHint")
    assert hint == "Saisissez le nom utilisé par {label}, puis testez-le une fois."


def test_add_model_offers_only_what_the_list_does_not_hold(application):
    _, engine, window, settings = open_settings()
    sheet = window.findChild(QObject, "addModelSheet")
    for role, rows in (("review", settings.reviewModels), ("worker", settings.workerModels)):
        sheet.setProperty("role", role)
        application.processEvents()
        taken = {row["id"] for row in rows}
        choices = window.findChild(QObject, "addModelSheetCatalog").property("model")
        assert taken and choices
        assert sorted(choices) == sorted(set(settings.catalogModels) - taken)
    engine.deleteLater()


def test_all_are_watched_is_not_said_before_the_restart(application, monkeypatch):
    saved = "gitkeeper.ui.viewmodels.settings.save_repositories"
    monkeypatch.setattr(saved, lambda *_: None)
    _, engine, window, settings = open_settings()
    show_section(window, "repositories")
    note = find_control(window, "settingsRepositoryWatchedNote")
    assert note.isVisible()
    settings.addRepository("someone/new", "build")
    application.processEvents()
    assert "Restart GitKeeper" in settings.repositoryNotice
    assert not note.isVisible()
    settings.addRepository("not a repository", "build")
    application.processEvents()
    assert settings.repositoryError
    assert not note.isVisible()
    engine.deleteLater()


def test_closing_during_the_connection_check_raises_nothing(monkeypatch):
    asked, answer, problems = threading.Event(), threading.Event(), []
    monkeypatch.setattr(threading, "excepthook", lambda args: problems.append(args.exc_value))

    def check():
        asked.set()
        answer.wait(5)
        return {"github": "signed in", "opencode": "signed in"}

    settings = SettingsViewModel(FakeStore(), make_config(), connection_check=check)
    settings.refreshConnections()
    assert asked.wait(5)
    thread = next(t for t in threading.enumerate() if t.name == "gitkeeper-connections")
    shiboken6.delete(settings)
    answer.set()
    thread.join(5)
    assert not thread.is_alive()
    assert problems == []
