"""The Diagnostics section of Settings and the export dialog, in the real window."""

import time
import zipfile

import pytest
from PySide6.QtCore import QObject, QStandardPaths, QUrl
from PySide6.QtGui import QAccessible
from test_diagnostics_page import go
from test_problem_sheet import shown, window  # noqa: F401 - the fixture
from test_qml_accessibility import card_around, card_space, click, find_control, show_section

RUN = "20261223T090000-build-issue5-abcdef"


@pytest.fixture
def section(window, tmp_path):  # noqa: F811
    """The section on the window's own store, with a saved run of a little over 1 MB."""
    logs, run = tmp_path / "logs", tmp_path / "runs" / RUN
    logs.mkdir()
    run.mkdir(parents=True)
    (logs / "gitkeeper.log").write_text("line\n", encoding="utf-8")
    (run / "reply.md").write_text("x" * 1_100_000, encoding="utf-8")
    settings = window.settings
    settings._store, settings._logs = window.problems._store, logs
    window.runs = run.parent
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, "diagnostics")
    finish(window)
    return window


def finish(window):  # noqa: F811
    deadline = time.monotonic() + 5
    while window.settings.diagnosticsBusy:
        assert time.monotonic() < deadline
        window.app.processEvents()
    window.app.processEvents()


def opened(window, dialog):  # noqa: F811
    return window.findChild(QObject, dialog).property("opened")


def test_the_section_stands_on_the_general_card(section):
    general = card_around(section, "settingsLanguage")
    card = card_around(section, "diagnosticsKeep")
    assert card is not None
    assert (card.property("color").name(), card.property("radius")) == (
        general.property("color").name(),
        general.property("radius"),
    )
    assert card_space(card) == card_space(general)
    for name in (
        "diagnosticsKeep",
        "diagnosticsKeepDays",
        "diagnosticsOpenFolder",
        "diagnosticsSettingsExport",
        "diagnosticsClear",
        "diagnosticsNotice",
    ):
        assert card_around(section, name) is card


def test_the_section_shows_the_choices_and_the_size(section):
    assert shown(section, "diagnosticsUsed") == "Using 2 of 200 MB"
    assert find_control(section, "diagnosticsKeep").property("checked") is True
    assert find_control(section, "diagnosticsKeepDays").property("currentText") == "14 days"
    for name, spoken in (
        ("diagnosticsKeep", "Keep model replies and logs"),
        ("diagnosticsKeepDays", "Keep for"),
        ("diagnosticsOpenFolder", "Open folder"),
        ("diagnosticsSettingsExport", "Export"),
        ("diagnosticsClear", "Clear"),
    ):
        control = QAccessible.queryAccessibleInterface(find_control(section, name))
        assert control.text(QAccessible.Text.Name) == spoken


def test_the_switch_and_the_days_are_saved_at_once(section):
    find_control(section, "diagnosticsKeep").toggle()
    find_control(section, "diagnosticsKeep").toggled.emit()
    days = find_control(section, "diagnosticsKeepDays")
    days.setProperty("currentIndex", 0)
    days.activated.emit(0)

    store = section.problems._store
    assert store.get_setting("diagnostics.keep_runs", "") == "false"
    assert store.get_setting("diagnostics.keep_days", "") == "3"


def test_clear_does_nothing_before_the_confirmation(section):
    section.problems.refresh()
    assert section.problems.openCount == 2
    click(section, "diagnosticsClear")
    assert opened(section, "diagnosticsClearDialog")
    click(section, "diagnosticsClearCancel")
    assert not section.settings.diagnosticsBusy
    assert (section.runs / RUN).exists()

    click(section, "diagnosticsClear")
    click(section, "diagnosticsClearConfirm")
    finish(section)
    assert not section.runs.exists()
    assert shown(section, "diagnosticsUsed") == "Using 0 of 200 MB"
    assert shown(section, "diagnosticsNotice") == "Cleared."
    assert section.problems.openCount == 0  # The footer's count follows.


@pytest.mark.parametrize("entry", ["Settings", "Diagnostics page"])
@pytest.mark.parametrize("replies", [False, True])
def test_export_asks_about_the_replies_and_writes_the_chosen_file(
    section, tmp_path, entry, replies
):
    if entry == "Settings":
        click(section, "diagnosticsSettingsExport")
    else:
        go(section)
        click(section, "diagnosticsExport")
    assert opened(section, "exportDialog")
    box = find_control(section, "exportReplies")
    assert (box.property("text"), box.property("checked")) == ("Include model replies", False)
    box.setProperty("checked", replies)

    chosen = tmp_path / "chosen.zip"
    section.findChild(QObject, "exportDialog").save(QUrl.fromLocalFile(str(chosen)))
    finish(section)

    with zipfile.ZipFile(chosen) as bundle:
        assert (f"runs/{RUN}/reply.md" in bundle.namelist()) is replies
    assert shown(section, "exportNotice") == "Exported."


def test_a_failed_export_says_why_and_the_next_dialog_starts_clean(section, tmp_path):
    click(section, "diagnosticsSettingsExport")
    dialog = section.findChild(QObject, "exportDialog")
    dialog.save(QUrl.fromLocalFile(str(tmp_path / "missing" / "a.zip")))
    finish(section)
    assert shown(section, "exportNotice").startswith("That didn't work: ")

    click(section, "exportClose")
    click(section, "diagnosticsSettingsExport")
    assert not find_control(section, "exportNotice").property("visible")


def test_a_problems_model_action_opens_the_models_section(section):
    section.problems.open(1)  # Its next step is to choose other review models.
    section.app.processEvents()
    click(section, "problemAction")
    assert find_control(section, "settingsPage").property("section") == "models"


def test_the_save_dialog_starts_in_downloads_and_not_in_the_apps_folder(section):
    files = section.findChild(QObject, "exportFile")
    downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    assert files.property("currentFolder") == QUrl.fromLocalFile(downloads)
