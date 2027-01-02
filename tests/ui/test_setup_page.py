"""The first page a new user sees: the parts of Settings, and a button that says what it does."""

import pytest
from PySide6.QtCore import QObject, QPointF
from PySide6.QtTest import QTest
from test_qml_accessibility import find_control, load_main_window, open_settings, show_section

from gitkeeper.ui.i18n import LANGUAGES, Translator
from gitkeeper.ui.viewmodels.settings import SetupViewModel

CODES = [code for code, _ in LANGUAGES]


@pytest.fixture
def setup_page(tmp_path):
    engines = []

    def show(language="en"):
        translator = Translator()
        translator.language = language
        setup = SetupViewModel(tmp_path / "config.toml", translator=translator)
        _, engine, window, *_ = load_main_window(setup_view_model=setup, translator=translator)
        engines.append(engine)
        return window, setup

    yield show
    for engine in engines:
        engine.deleteLater()


def texts(item):
    found = [item] if item.inherits("QQuickText") or item.inherits("QQuickTextInput") else []
    for child in item.childItems():
        found += texts(child) if child.isVisible() else []
    return found


def fill(setup):
    for name, value in (("owner", "someone"), ("repository", "someone/app"), ("checks", "build")):
        setup.setField(name, value)


def test_after_saving_one_line_takes_the_place_of_the_form(setup_page, application):
    window, setup = setup_page()
    form, saved = find_control(window, "setupForm"), find_control(window, "setupSaved")
    assert find_control(window, "setupSave").property("text") == "Save"
    assert form.isVisible() and not saved.isVisible()

    setup.save()  # Refused: nothing is filled in.
    application.processEvents()
    assert form.isVisible() and find_control(window, "setupError").isVisible()

    fill(setup)
    setup.save()
    application.processEvents()
    assert setup.saved and not form.isVisible() and saved.isVisible()
    assert saved.property("text") == "Saved. Restart GitKeeper to use the new configuration."


def test_the_example_owner_is_nobody(setup_page):
    window, _ = setup_page()
    owner = find_control(window, "setupOwnerInput")
    assert owner.property("placeholderText") == "your-github-name"


@pytest.mark.parametrize("language", CODES)
def test_every_text_is_large_enough_and_the_page_fits(setup_page, language):
    window, setup = setup_page(language)
    window.setWidth(720)
    window.setHeight(500)
    setup.save()  # With an error below the button, the page is at its highest.
    QTest.qWait(30)
    page = find_control(window, "setupPage")
    shown = [item for item in texts(page) if item.property("text")]
    assert len(shown) > 8
    for item in shown:
        top = item.mapToItem(page, QPointF(0, 0)).y()
        assert item.property("font").pixelSize() >= 12, item.property("text")
        assert top >= 0 and top + item.height() <= page.height(), item.property("text")


def test_all_three_check_boxes_are_the_same_and_in_line_with_what_is_above(setup_page, application):
    window, _ = setup_page()
    setup_box, field = (find_control(window, f"setup{n}") for n in ("NoChecks", "ChecksInput"))

    _, engine, settings_window, _ = open_settings()
    show_section(settings_window, "repositories")
    find_control(settings_window, "settingsRepositoryAdd").click()
    application.processEvents()
    add_box = find_control(settings_window, "settingsRepositoryNoChecks")
    add_field = find_control(settings_window, "settingsRepositoryChecksInput")
    for box, above in ((setup_box, field), (add_box, add_field)):
        left = box.property("indicator").mapToScene(QPointF(0, 0)).x()
        assert left == above.mapToScene(QPointF(0, 0)).x()
    export_box = settings_window.findChild(QObject, "exportReplies")
    for box in (setup_box, add_box, export_box):
        mark = box.property("indicator")
        assert (mark.width(), mark.height()) == (18, 18)
    engine.deleteLater()
