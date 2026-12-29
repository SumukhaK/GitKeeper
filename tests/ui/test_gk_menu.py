"""GkMenu.qml: the look every menu shares, seen in the two menus of the Queue page."""

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtQml import QQmlProperty
from PySide6.QtTest import QTest

from gitkeeper.ui.i18n import LANGUAGES, Translator
from tests.ui.test_qml_accessibility import find_control
from tests.ui.test_queue_page import open_window  # noqa: F401 - the fixture
from tests.ui.test_queue_viewmodel import A, queue, task  # noqa: F401 - the fixtures

ARRANGE = [
    f"queueArrange_{how}" for how in ("oldest", "take_turns", "by_repository", "ready_first")
]
MORE = ["queueMenuOpen", "queueMenuCopy"] + [
    f"queueMenu_{move}" for move in ("moveToTop", "moveUp", "moveDown", "moveToBottom")
]
MENUS = [("queueArrange", "queueArrangeMenu", ARRANGE), (f"queueMore{A}#3", "queueMenu", MORE)]


def read(item, name):
    value = QQmlProperty(item, name).read()
    return value.name() if hasattr(value, "name") else value


@pytest.fixture
def open_menu(queue, open_window):  # noqa: F811
    def load(button, name, language="en"):
        translator = Translator()
        translator.set_language(language)
        window = open_window(queue.make(), translator=translator)
        find_control(window, button).click()
        QTest.qWait(20)
        return window, window.findChild(QObject, name)

    return load


@pytest.mark.parametrize("button, name, entries", MENUS)
def test_a_menu_is_a_rounded_sheet_with_roomy_rows(open_menu, button, name, entries):
    window, menu = open_menu(button, name)
    sheet = menu.property("background")
    look = [read(sheet, part) for part in ("radius", "color", "border.width", "border.color")]
    assert look == [8, "#1e1e1c", 1, "#6a665e"]
    for entry in (find_control(window, entry) for entry in entries):
        assert [read(entry, part) for part in ("leftPadding", "rightPadding")] == [12, 12]
        assert read(entry, "font.pixelSize") == 14
        assert read(entry, "background.radius") == 6
        assert entry.property("opacity") == 1


def test_the_chosen_row_is_highlighted_and_a_row_that_cannot_be_used_is_dimmed(open_menu):
    window, _ = open_menu("queueArrange", "queueArrangeMenu")
    first, second = (find_control(window, name) for name in ARRANGE[:2])
    QTest.keyClick(window, Qt.Key.Key_Down)
    assert (read(first, "background.color"), read(first, "contentItem.color")) == (
        "#ff6b2c",
        "#100a07",
    )
    assert read(second, "contentItem.color") == "#ece7dc"
    second.setProperty("enabled", False)
    assert second.property("opacity") < 0.5


@pytest.mark.parametrize("language", [code for code, _ in LANGUAGES])
@pytest.mark.parametrize("button, name, entries", MENUS)
def test_every_text_fits_its_menu_and_the_window(open_menu, button, name, entries, language):
    window, menu = open_menu(button, name, language)
    assert menu.property("x") >= 0
    for entry in (find_control(window, entry) for entry in entries):
        words = entry.property("contentItem")
        assert not words.property("truncated"), entry.property("text")
        assert words.property("implicitWidth") <= words.property("width"), entry.property("text")
        right = entry.mapToScene(entry.boundingRect().topRight()).x()
        assert right <= window.width()
