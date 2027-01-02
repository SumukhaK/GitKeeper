"""The Add model sheet: one engine, one name, one test, one ladder."""

import threading
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest
from test_qml_accessibility import click, open_settings
from test_qml_accessibility import find_control as fc

from gitkeeper.relay import engines
from gitkeeper.relay.engine import EngineStatus

STATUSES = {
    "opencode": EngineStatus(True, "1.0.7", ""),
    "sarvam-code": EngineStatus(True, "2.3.4", ""),
    "gemini": EngineStatus(False, "", ""),
}
LABELS = {"opencode": "OpenCode", "sarvam-code": "Sarvam Code", "gemini": "Gemini CLI"}
ENTRY = "sarvam-code:sarvam-105b"
ROLES = (
    ("review", "Review: Add model", "Add to Review"),
    ("worker", "Build and fix: Add model", "Add to Build and fix"),
)


def fake_engine(name):
    return lambda: SimpleNamespace(
        name=name,
        label=LABELS[name],
        install_url="",
        review_only=name == "gemini",
        login_hint="",
        detect=lambda: STATUSES[name],
    )


@pytest.fixture
def sheet(monkeypatch, qtbot):
    result, calls = {"value": engines.TestResult(True, "none", "")}, []
    monkeypatch.setattr(engines, "REGISTRY", {name: fake_engine(name) for name in STATUSES})
    monkeypatch.setattr(engines, "detect_all", lambda: dict(STATUSES))
    monkeypatch.setattr(
        engines, "test_model", lambda entry, role: calls.append((entry, role)) or result["value"]
    )
    application, engine, window, settings = open_settings()
    qtbot.waitUntil(lambda: len(settings.engines) == 3, timeout=5000)
    application.processEvents()
    yield application, window, settings, result, calls
    engine.deleteLater()


def opener(role):
    return "settings" + role.capitalize() + "Add"


def open_sheet(sheet, role="review"):
    application, window, *_ = sheet
    click(window, opener(role))
    dialog = window.findChild(QObject, "addModelSheet")
    assert dialog.property("opened")
    application.processEvents()
    return dialog


def run_test(sheet, qtbot):
    application, window, settings, *_ = sheet
    click(window, "addModelSheetTest")
    qtbot.waitUntil(lambda: settings.testState["state"] != "testing", timeout=5000)
    application.processEvents()


def refresh(sheet, settings):
    settings.changed.emit()
    sheet[0].processEvents()


@pytest.mark.parametrize(("role", "title", "add"), ROLES)
def test_the_add_button_opens_the_sheet_for_its_ladder(sheet, role, title, add):
    application, window, settings, _, calls = sheet
    button = fc(window, opener(role))
    assert (button.property("text"), button.property("accessibleLabel")) == ("Add model", title)
    dialog = open_sheet(sheet, role)
    assert dialog.property("role") == role
    assert fc(window, "addModelSheetAdd").property("text") == add
    assert fc(window, "addModelSheetAdd").property("enabled") is False
    picker = fc(window, "addModelSheetCatalog")
    target = settings.reviewModels if role == "review" else settings.workerModels
    left = [m for m in settings.catalogModels if m not in {row["id"] for row in target}]
    assert picker.property("visible") is True and picker.property("model") == left
    assert picker.property("displayText") == "Choose a model"
    assert fc(window, "addModelSheetName").property("visible") is False
    assert fc(window, "addModelSheetTest").property("visible") is False
    assert fc(window, "addModelSheetCheck0") is None
    assert fc(window, "addModelSheetError").property("visible") is False
    picker.setProperty("currentIndex", 0)
    picker.activated.emit(0)
    application.processEvents()
    assert picker.property("displayText") == left[0]
    assert fc(window, "addModelSheetAdd").property("enabled") is True
    click(window, "addModelSheetAdd")
    target = settings.reviewModels if role == "review" else settings.workerModels
    assert target[-1]["id"] == left[0] and not dialog.property("opened") and calls == []


def test_the_window_opens_at_the_top_of_the_list_each_time(sheet):
    application, window, settings, *_ = sheet
    dialog = open_sheet(sheet)
    picker = fc(window, "addModelSheetCatalog")
    assert picker.property("currentIndex") == -1
    picker.setProperty("currentIndex", 2)
    picker.activated.emit(2)
    refresh(sheet, settings)
    assert picker.property("currentIndex") == 2  # A refresh behind the window keeps the choice.
    dialog.close()
    open_sheet(sheet, "worker")
    assert picker.property("currentIndex") == -1
    assert picker.property("displayText") == "Choose a model"


def test_opencode_without_models_says_what_to_do(sheet):
    _, window, settings, *_ = sheet
    settings._catalog = []
    refresh(sheet, settings)
    open_sheet(sheet)
    note = fc(window, "addModelSheetNote")
    assert fc(window, "addModelSheetCatalog").property("visible") is False
    assert note.property("visible") is True
    assert note.property("text").startswith("OpenCode has no models yet.")


def test_the_segments_and_the_add_button_follow_the_engines(sheet):
    _, window, settings, *_ = sheet
    dialog = open_sheet(sheet)
    button = fc(window, opener("review"))
    assert dialog.property("engine") == "opencode"
    names = [fc(window, f"addModelSheetEngine{i}") for i in range(3)]
    assert [b.property("text") for b in names] == ["OpenCode", "Sarvam Code", "Gemini CLI"]
    assert [b.property("enabled") for b in names] == [True, True, False]
    settings._catalog = []
    refresh(sheet, settings)
    assert button.property("visible") is True
    settings._engine_statuses = {}
    refresh(sheet, settings)
    assert dialog.property("engine") == "opencode"
    assert names[0].property("enabled") is True
    settings._engine_statuses = {"opencode": STATUSES["opencode"]}
    refresh(sheet, settings)
    assert button.property("visible") is False


def test_typing_a_name_runs_the_test_for_this_role(sheet, qtbot, monkeypatch):
    application, window, settings, holder, calls = sheet
    open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    field, test = fc(window, "addModelSheetName"), fc(window, "addModelSheetTest")
    assert field.property("visible") is True
    assert fc(window, "addModelSheetCatalog").property("visible") is False
    assert (test.property("text"), test.property("enabled")) == ("Test", False)
    field.setProperty("text", "sarvam-105b")
    assert test.property("enabled") is True
    holder["value"] = engines.TestResult(False, "limit", "rate limited")
    started, release = threading.Event(), threading.Event()

    def slow(entry, role):
        calls.append((entry, role))
        started.set()
        assert release.wait(5)
        return holder["value"]

    monkeypatch.setattr(engines, "test_model", slow)
    click(window, "addModelSheetTest")
    assert started.wait(5)
    application.processEvents()
    assert (test.property("text"), test.property("enabled")) == ("Testing…", False)
    release.set()
    qtbot.waitUntil(lambda: settings.testState["state"] == "failed", timeout=5000)
    application.processEvents()
    assert calls == [(ENTRY, "review")] and test.property("enabled") is True


@pytest.mark.parametrize(
    ("result", "expected", "error"),
    [
        (engines.TestResult(True, "none", ""), ["✓", "✓", "✓"], False),
        (engines.TestResult(False, "tampered", "wrote probe.txt"), ["✓", "✗", "–"], True),
        (engines.TestResult(False, "limit", "rate limited"), ["–", "–", "–"], True),
    ],
)
def test_check_rows_show_what_the_test_proved(sheet, qtbot, result, expected, error):
    application, window, _, holder, _ = sheet
    open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    holder["value"] = result
    field = fc(window, "addModelSheetName")
    field.setProperty("text", "sarvam-105b")
    run_test(sheet, qtbot)
    assert [fc(window, f"addModelSheetCheck{i}").property("mark") for i in range(3)] == expected
    assert fc(window, "addModelSheetCheckText2").property("text") == "Tested with Sarvam Code 2.3.4"
    label = fc(window, "addModelSheetError")
    assert label.property("visible") is error
    assert not error or label.property("text") == result.error
    field.setProperty("text", "sarvam-105c")
    application.processEvents()
    assert fc(window, "addModelSheetCheck0") is None and label.property("visible") is False
    field.setProperty("text", "sarvam-105b")
    click(window, "addModelSheetEngine0")
    assert fc(window, "addModelSheetCheck0") is None and label.property("visible") is False


def test_add_is_disabled_before_a_test_after_a_failure_and_after_an_edit(sheet, qtbot):
    application, window, settings, holder, calls = sheet
    dialog = open_sheet(sheet)
    click(window, "addModelSheetEngine1")
    field, add = fc(window, "addModelSheetName"), fc(window, "addModelSheetAdd")
    field.setProperty("text", "  sarvam-105b  ")
    assert add.property("enabled") is False
    holder["value"] = engines.TestResult(False, "limit", "rate limited")
    run_test(sheet, qtbot)
    assert add.property("enabled") is False and calls[-1] == (ENTRY, "review")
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
    assert settings.reviewModels[-1]["id"] == ENTRY and not dialog.property("opened")


def test_a_review_only_engine_takes_no_model_for_build_and_fix(sheet, qtbot, monkeypatch):
    application, window, settings, *_ = sheet
    settings._engine_statuses["gemini"] = EngineStatus(True, "1.2.3", "")
    refresh(sheet, settings)
    note = "Gemini CLI can only review for now, so it can't go into Build and fix."
    parts = ("addModelSheetName", "addModelSheetTest")

    dialog = open_sheet(sheet, "worker")
    reason = fc(window, "addModelSheetNote")
    assert reason.property("visible") is False
    click(window, "addModelSheetEngine2")
    assert reason.property("visible") is True and reason.property("text") == note
    segments = [fc(window, f"addModelSheetEngine{i}").property("text") for i in range(3)]
    assert segments == ["OpenCode", "Sarvam Code", "Gemini CLI · Review only"]
    assert [fc(window, name).property("visible") for name in parts] == [False, False]
    add, instead = fc(window, "addModelSheetAdd"), fc(window, "addModelSheetInstead")
    assert (add.property("visible"), add.property("enabled")) == (False, False)
    assert (instead.property("visible"), instead.property("text")) == (True, "Use it for Review")
    click(window, "addModelSheetInstead")
    assert dialog.property("role") == "review"
    assert reason.property("text").startswith("Type Gemini CLI's name")
    assert (add.property("visible"), add.property("text")) == (True, "Add to Review")
    assert window.activeFocusItem().objectName() == "addModelSheetName"
    dialog.setProperty("role", "worker")
    click(window, "addModelSheetEngine1")
    assert instead.property("visible") is False
    assert reason.property("text").startswith("Type Sarvam Code's name")
    assert [fc(window, name).property("visible") for name in parts] == [True, True]
    dialog.close()

    open_sheet(sheet, "review")
    click(window, "addModelSheetEngine2")
    assert reason.property("text") != note
    fc(window, "addModelSheetName").setProperty("text", "flash")
    run_test(sheet, qtbot)
    click(window, "addModelSheetAdd")
    assert settings.reviewModels[-1]["id"] == "gemini:flash"


def test_escape_closes_the_sheet_and_focus_returns_to_the_opener(sheet):
    application, window, *_ = sheet
    button = fc(window, opener("review"))
    button.forceActiveFocus()
    dialog = open_sheet(sheet)
    assert window.activeFocusItem().objectName() == "addModelSheetEngine0"
    QTest.keyClick(window, Qt.Key.Key_Escape)
    application.processEvents()
    assert not dialog.property("opened")
    assert window.activeFocusItem() == button
