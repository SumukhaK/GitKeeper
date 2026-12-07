import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QObject

from gitkeeper.ui.i18n import LANGUAGES, Translator
from tests.ui.test_qml_accessibility import load_main_window
from tests.ui.test_settings_viewmodel import FakeStore

ENGLISH_TAGLINE = "Your local PR companion"


def test_english_is_the_default_catalogue():
    translator = Translator()
    assert translator.language == "en"
    assert translator.strings["app.tagline"] == ENGLISH_TAGLINE
    assert translator.strings["queue.many"].format(n=2) == "2 reviews"


@pytest.mark.parametrize("code", [code for code, _ in LANGUAGES])
def test_every_language_defines_every_english_string(code):
    translator = Translator()
    translator.set_language(code)
    english = Translator().strings
    assert set(translator.strings) == set(english)
    assert all(value.strip() for value in translator.strings.values())


@pytest.mark.parametrize("code", [code for code, _ in LANGUAGES if code != "en"])
def test_each_language_translates_the_tagline(code):
    translator = Translator()
    translator.set_language(code)
    assert translator.strings["app.tagline"] != ENGLISH_TAGLINE


def test_unknown_language_falls_back_to_english():
    translator = Translator()
    translator.set_language("xx")
    assert translator.language == "en"


@pytest.mark.parametrize(("saved", "expected"), [("fr", "fr"), ("xx", "en")])
def test_the_saved_language_is_restored_at_startup(saved, expected):
    store = FakeStore()
    store.set_setting("language", saved)
    assert Translator(store=store).language == expected


def test_choosing_a_language_saves_it_for_the_next_start():
    store = FakeStore()
    translator = Translator(store=store)
    translator.select_language(3)
    assert store.get_setting("language", "") == "de"
    assert Translator(store=store).language == "de"


def test_the_picker_lists_each_language_in_its_own_words():
    translator = Translator()
    assert translator.languageLabels == ["English", "Español", "Français", "Deutsch", "简体中文"]
    translator.select_language(2)
    assert (translator.language, translator.languageIndex) == ("fr", 2)


def test_switching_language_retranslates_the_open_window():
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    reviews_tab = window.findChild(QObject, "reviewsTabButton")
    assert reviews_tab.property("text") == "Reviews"

    translator.select_language(1)
    application.processEvents()

    assert reviews_tab.property("text") == "Revisiones"
    idle = window.findChild(QObject, "idleStatusText")
    assert idle.property("text") == "no hay revisiones pendientes"
    assert window.findChild(QObject, "settingsLanguage").property("currentIndex") == 1
    engine.deleteLater()


def test_activating_the_picker_switches_the_language():
    translator = Translator()
    application, engine, window, *_ = load_main_window(translator=translator)
    picker = window.findChild(QObject, "settingsLanguage")
    picker.setProperty("currentIndex", 3)
    picker.activated.emit(3)
    application.processEvents()

    assert translator.language == "de"
    assert window.findChild(QObject, "settingsTabButton").property("text") == "Einstellungen"
    engine.deleteLater()
