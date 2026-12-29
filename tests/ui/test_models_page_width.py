"""Settings, Models: a long error never makes the page wider than the window."""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF
from test_qml_accessibility import find_control, open_settings

from gitkeeper.relay import engines
from gitkeeper.relay.engine import EngineStatus
from gitkeeper.ui.i18n import LANGUAGES, Translator

TOO_NEW = "GitKeeper needs OpenCode 1.x; found 2.0.4."
CARDS = ("settingsEnginesCard", "settingsWorkerList", "settingsReviewList", "settingsGoSection")


def left_and_right(item):
    return [item.mapToScene(QPointF(x, 0)).x() for x in (0, item.width())]


@pytest.mark.parametrize("language", [code for code, _ in LANGUAGES])
@pytest.mark.parametrize("width", [720, 900])
def test_a_catalogue_error_keeps_every_card_and_button_in_the_window(
    monkeypatch, qtbot, width, language
):
    opencode = SimpleNamespace(
        label="OpenCode", install_url="https://example.test", review_only=False
    )
    status = EngineStatus(True, "2.0.4", TOO_NEW)
    monkeypatch.setattr(engines, "REGISTRY", {"opencode": lambda: opencode})
    monkeypatch.setattr(engines, "detect_all", lambda: {"opencode": status})
    translator = Translator()
    translator.language = language
    _, engine, window, _ = open_settings(catalog_error=TOO_NEW, translator=translator)
    window.setWidth(width)
    qtbot.wait(50)

    assert TOO_NEW in find_control(window, "settingsCatalogError").property("text")
    for name in (*CARDS, "settingsCheckEngines", "settingsEngineHowTo0", "settingsCatalogError"):
        item = find_control(window, name)
        assert item.isVisible(), name
        left, right = left_and_right(item)
        assert 0 <= left < right <= width, name
    engine.deleteLater()
