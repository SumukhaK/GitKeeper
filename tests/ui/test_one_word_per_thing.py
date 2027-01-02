"""One thing has one name in each language, on every screen."""

import re

import pytest

from gitkeeper.ui.i18n import LANGUAGES, Translator
from tests.ui.test_home_viewmodel import RESTING, R, headline_home, record

# The name to use is list; Réglages, ronde, constructeur and une PR; Repositories, Fix and Build.
OTHER_NAMES = {
    "en": r"(?i)ladder",
    "fr": r"Paramètres|\btours\b|\b[Bb]uilder\b|\b[Uu]n PR\b",
    "de": r"Repositorys\b(?<!des Repositorys)|Korrektur|\bBau\b",
}
LISTS_AND_NOTES = ("queue.empty", "reviews.none", "settings.motion", "settings.titleBar")


def texts_in(language):
    translator = Translator()
    translator.set_language(language)
    return translator.strings


@pytest.mark.parametrize(("language", "other"), OTHER_NAMES.items())
def test_no_text_uses_another_name(language, other):
    assert {k: text for k, text in texts_in(language).items() if re.search(other, text)} == {}


@pytest.mark.parametrize("language", [code for code, _ in LANGUAGES])
def test_choices_and_notes_start_with_a_capital(language):
    texts = {k: text for k, text in texts_in(language).items() if k.startswith(LISTS_AND_NOTES)}
    assert len(texts) > 10
    assert [text for text in texts.values() if text[0].islower()] == []


def test_a_german_noun_keeps_its_capital_in_the_headline():
    home = headline_home([record(604, R)], resting=RESTING)
    home._translator.set_language("de")
    home.tick()
    assert home.headline == "Wartet · Modelle zurück um 22:40"
