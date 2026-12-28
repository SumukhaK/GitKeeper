"""The Add model sheet: one engine, one name, one test, one ladder."""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest
from test_qml_accessibility import click, find_control, open_settings
from test_settings_viewmodel import GO_DEEP

from gitkeeper.relay import engines
from gitkeeper.relay.engine import EngineStatus

STATUSES = {
    "opencode": EngineStatus(True, "1.0.7", ""),
    "sarvam-code": EngineStatus(True, "2.3.4", ""),
    "gemini": EngineStatus(False, "", ""),
}
LABELS = {"opencode": "OpenCode", "sarvam-code": "Sarvam Code", "gemini": "Gemini CLI"}
ENTRY = "sarvam-code:sarvam-105b"


def fake_engine(name):
    return lambda: SimpleNamespace(
        name=name, label=LABELS[name], install_url="", detect=lambda: STATUSES[name]
    )


@pytest.fixture
def sheet(monkeypatch, qtbot):
    result = {"value": engines.TestResult(True, "none", "")}
    calls = []
    monkeypatch.setattr(engines, "REGISTRY", {name: fake_engine(name) for name in STATUSES})
    monkeypatch.setattr(engines, "detect_all", lambda: dict(STATUSES))
    monkeypatch.setattr(
        engines, "test_model", lambda entry, role: calls.append((entry, role)) or result["value"]
    )
    application, engine, window, settings = open_settings()
    qtbot.waitUntil(lambda: len(settings.engines) == 3, timeout=5000)
    application.processEvents()
    yield application, engine, window, settings, result, calls
    engine.deleteLater()


def opener(role):
    return "settings" + role.capitalize() + "Add"


def open_sheet(sheet, role="review"):
    application, _, window, *_ = sheet
    click(window, opener(role))
    dialog = window.findChild(QObject, "addModelSheet")
    assert dialog.property("opened")
    application.processEvents()
    return dialog


def run_test(sheet, qtbot):
    application, _, window, settings, *_ = sheet
    click(window, "addModelSheetTest")
    qtbot.waitUntil(lambda: settings.testState["state"] != "testing", timeout=5000)
    application.processEvents()


def marks(window, count):
    return [find_control(window, f"addModelSheetCheck{i}").property("mark") for i in range(count)]


@pytest.mark.parametrize(
    ("role", "title", "add"),
    [("review", "Review: Add model", "Add to review ladder"),
     ("worker", "Build and fix: Add model", "Add to worker ladder")],
)
def test_the_add_button_opens_the_sheet_for_its_ladder(sheet, role, title, add):
    application, _, window, *_ = sheet
    button = find_control(window, opener(role))
    assert button.property("text") == "Add model"
    assert button.property("accessibleLabel") == title
    dialog = open_sheet(sheet, role)
    assert dialog.property("role") == role
    assert find_control(window, "addModelSheetAdd").property("text") == add
    assert find_control(window, "addModelSheetAdd").property("enabled") is False


def test_the_add_button_needs_models_or_another_engine(sheet):
    application, _, window, settings, *_ = sheet
    button = find_control(window, opener("review"))
    assert button.property("visible") is True
    settings._catalog = []
    settings.changed.emit()
    application.processEvents()
    assert button.property("visible") is True
    settings._engine_statuses = {"opencode": STATUSES["opencode"]}
    settings.changed.emit()
    application.processEvents()
    assert button.property("visible") is False


def test_the_segments_follow_the_engines_and_open_on_opencode(sheet):
    application, _, window, settings, *_ = sheet
    dialog = open_sheet(sheet)
    assert dialog.property("engine") == "opencode"
    assert [
        find_control(window, f"addModelSheetEngine{i}").property("text") for i in range(3)
    ] == ["OpenCode", "Sarvam Code", "Gemini CLI"]
    assert [
        find_control(window, f"addModelSheetEngine{i}").property("enabled") for i in range(3)
    ] == [True, True, False]
    settings._engine_statuses = {}
    settings.changed.emit()
    application.processEvents()
    assert dialog.property("engine") == "opencode"
    assert find_control(window, "addModelSheetEngine0").property("enabled") is True


@pytest.mark.parametrize("role", ["review", "worker"])
def test_opencode_needs_no_test_and_adds_the_chosen_model(sheet, role):
    application, _, window, settings, _, calls = sheet
    dialog = open_sheet(sheet, role)
    picker = find_control(window, "addModelSheetCatalog")
    assert picker.property("visible") is True
    assert picker.property("model") == settings.catalogModels
    assert find_control(window, "addModelSheetName").property("visible") is False
    assert find_control(window, "addModelSheetTest").property("visible") is False
    assert find_control(window, "addModelSheetAdd").property("enabled") is False
    picker.setProperty("currentIndex", 2)
    picker.activated.emit(2)
    application.processEvents()
    assert find_control(window, "addModelSheetAdd").property("enabled") is True
    click(window, "addModelSheetAdd")
    target = settings.reviewModels if role == "review" else settings.workerModels
    assert target[-1]["id"] == GO_DEEP
    assert not dialog.property("opened")
    assert calls == []


def test_typing_a_name_runs_the_test_for_this_role(sheet, qtbot):
    application, _, window, settings, holder, calls = sheet
    open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    field = find_control(window, "addModelSheetName")
    test = find_control(window, "addModelSheetTest")
    assert field.property("visible") is True
    assert find_control(window, "addModelSheetCatalog").property("visible") is False
    assert test.property("text") == "Test"
    assert test.property("enabled") is False
    field.setProperty("text", "sarvam-105b")
    assert test.property("enabled") is True
    holder["value"] = engines.TestResult(False, "limit", "rate limited")
    click(window, "addModelSheetTest")
    assert test.property("enabled") is False
    qtbot.waitUntil(lambda: settings.testState["state"] == "failed", timeout=5000)
    application.processEvents()
    assert calls == [(ENTRY, "review")]
    assert test.property("enabled") is True


@pytest.mark.parametrize(
    ("result", "expected", "error"),
    [
        (engines.TestResult(True, "none", ""), ["✓", "✓", "✓"], False),
        (engines.TestResult(False, "tampered", "Sarvam Code wrote probe.txt"), ["✓", "✗", ""], True),
        (engines.TestResult(False, "limit", "rate limited"), ["", "", ""], True),
    ],
)
def test_check_rows_show_what_the_test_proved(sheet, qtbot, result, expected, error):
    application, _, window, _, holder, _ = sheet
    open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    holder["value"] = result
    find_control(window, "addModelSheetName").setProperty("text", "sarvam-105b")
    run_test(sheet, qtbot)
    assert marks(window, 3) == expected
    assert find_control(window, "addModelSheetCheckText2").property("text") == (
        "Tested with Sarvam Code 2.3.4"
    )
    label = find_control(window, "addModelSheetError")
    assert label.property("visible") is error
    if error:
        assert label.property("text") == result.error


def test_the_review_write_check_is_only_on_the_review_list(sheet):
    _, _, window, *_ = sheet
    open_sheet(sheet, "worker")
    assert find_control(window, "addModelSheetCheckText1").property("text") == (
        "Tested with OpenCode 1.0.7"
    )


def test_add_is_disabled_before_a_test_after_a_failure_and_after_an_edit(sheet, qtbot):
    application, _, window, settings, holder, _ = sheet
    dialog = open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    field = find_control(window, "addModelSheetName")
    field.setProperty("text", "sarvam-105b")
    add = find_control(window, "addModelSheetAdd")
    assert add.property("enabled") is False
    holder["value"] = engines.TestResult(False, "limit", "rate limited")
    run_test(sheet, qtbot)
    assert add.property("enabled") is False
    holder["value"] = engines.TestResult(True, "none", "")
    run_test(sheet, qtbot)
    assert add.property("enabled") is True
    field.setProperty("text", "sarvam-105c")
    application.processEvents()
    assert add.property("enabled") is False
    click(window, "addModelSheetEngine0")
    assert add.property("enabled") is False
    field.setProperty("text", "sarvam-105b")
    click(window, "addModelSheetEngine1")
    assert add.property("enabled") is True
    click(window, "addModelSheetAdd")
    assert settings.reviewModels[-1]["id"] == ENTRY
    assert not dialog.property("opened")


def test_escape_closes_the_sheet_and_focus_returns_to_the_opener(sheet):
    application, _, window, *_ = sheet
    button = find_control(window, opener("review"))
    button.forceActiveFocus()
    dialog = open_sheet(sheet)
    assert window.activeFocusItem().objectName() == "addModelSheetEngine0"
    QTest.keyClick(window, Qt.Key.Key_Escape)
    application.processEvents()
    assert not dialog.property("opened")
    assert window.activeFocusItem() == button
