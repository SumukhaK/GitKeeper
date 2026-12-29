"""The Engines card in Settings: one state, one line and at most one button per engine."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QPointF, QUrl, Slot
from PySide6.QtGui import QDesktopServices
from test_qml_accessibility import click, find_control, open_settings, visual_children

from gitkeeper.relay import engines, ladder
from gitkeeper.relay.engine import EngineStatus

HINT = (
    "The coding tools on this PC. Each uses its own sign-in, and GitKeeper never stores their keys."
)
ERROR = (
    "The installed CLI cannot be read: its configuration is damaged, its version command "
    "times out after a long wait, and its sign-in file is missing. Install it again to "
    "repair the problem before GitKeeper can run a model on it."
)
INSTALL = "https://example.test/"
DOTS = {"ready": "#9dbb86", "missing": "#8a857b", "update": "#d2ae5b", "repair": "#d2ae5b"}

ENGINES = (
    ("opencode", "OpenCode", EngineStatus(True, "1.0.7", ""), INSTALL + "opencode"),
    ("sarvam-code", "Sarvam Code", EngineStatus(True, "2.3.4", ""), ""),
    ("other", "Other CLI", EngineStatus(True, "2.3.4", ""), ""),
    ("codex", "Codex CLI", EngineStatus(False, "", ""), INSTALL + "codex"),
    ("claude-code", "Claude Code", EngineStatus(True, "1.0.0", ERROR, True), INSTALL + "claude"),
    ("gemini", "Gemini CLI", EngineStatus(True, "1.0.0", ERROR), INSTALL + "gemini"),
    ("unlisted", "Unlisted CLI", EngineStatus(True, "1.0.0", ERROR), ""),
)


LOGIN = {"opencode": "opencode auth login", "sarvam-code": "sarvam login", "codex": "codex login"}


def fake_engine(name, label, url):
    return lambda: SimpleNamespace(
        label=label, install_url=url, review_only=False, login_hint=LOGIN.get(name, "")
    )


class UrlCatcher(QObject):
    def __init__(self):
        super().__init__()
        self.urls = []

    @Slot(QUrl)
    def open(self, url):
        self.urls.append(url.toString())


@pytest.fixture
def card(monkeypatch, qtbot):
    statuses = {name: status for name, _, status, _ in ENGINES}
    monkeypatch.setattr(
        engines,
        "REGISTRY",
        {name: fake_engine(name, label, url) for name, label, _, url in ENGINES},
    )
    monkeypatch.setattr(engines, "detect_all", lambda: dict(statuses))
    application, engine, window, settings = open_settings()
    settings._catalog = [f"OpenCode Go/model{n}" for n in range(41)]
    for entry in ("sarvam-code:a", "other:a", "other:b"):
        ladder.save_tested_model(settings._store, entry, "review", "2.3.4", True)
    settings.changed.emit()
    qtbot.waitUntil(lambda: find_control(window, "settingsEngine6") is not None, timeout=5000)
    qtbot.wait(20)
    yield application, engine, window, settings
    engine.deleteLater()


@pytest.mark.parametrize(
    ("index", "line", "button"),
    [
        (0, "Signed in to OpenCode Go · 41 models", "Refresh models"),
        (1, "Installed · 1 tested model", None),
        (2, "Installed · 2 tested models", None),
        (3, "Not installed", "How to install"),
        (4, "Needs update · " + ERROR, "How to update"),
        (5, "Requires repair · " + ERROR, "How to repair"),
        (0, "Installed · 0 models", "Refresh models"),
    ],
)
def test_each_engine_shows_its_dot_line_and_at_most_one_button(card, index, line, button):
    _, _, window, _ = card
    if line == "Installed · 0 models":
        card[3]._catalog = []
        card[3].changed.emit()
        card[0].processEvents()
    label, status = ENGINES[index][1], ENGINES[index][2]
    row = find_control(window, f"settingsEngine{index}")
    assert row.property("accessibleLabel") == f"{label}, {line}"
    assert find_control(window, f"settingsEngineLine{index}").property("text") == line
    assert (
        find_control(window, f"settingsEngineDot{index}").property("color").name()
        == DOTS[status.state]
    )
    how = find_control(window, f"settingsEngineHowTo{index}")
    refresh = [
        i
        for i in visual_children(window.contentItem())
        if i.objectName() == "settingsRefreshCatalog"
    ]
    assert len(refresh) == 1
    assert refresh[0].property("visible") is True
    assert refresh[0].property("text") == "Refresh models"
    assert refresh[0].property("accessibleLabel") == "Refresh models, OpenCode"
    if button is None or button == "Refresh models":
        assert not how.property("visible")
    else:
        assert how.property("visible") is True
        assert how.property("text") == button
        assert how.property("accessibleLabel") == f"{button}, {label}"


def test_the_how_to_buttons_open_the_install_urls(card):
    _, _, window, _ = card
    catcher = UrlCatcher()
    QDesktopServices.setUrlHandler("https", catcher, "open")
    try:
        for index in (3, 4, 5):
            click(window, f"settingsEngineHowTo{index}")
    finally:
        QDesktopServices.unsetUrlHandler("https")
    assert catcher.urls == [ENGINES[index][3] for index in (3, 4, 5)]
    assert not find_control(window, "settingsEngineHowTo1").property("visible")
    assert not find_control(window, "settingsEngineHowTo6").property("visible")


def test_sign_in_runs_only_that_engine_s_command_and_says_so_in_its_card(card):
    application, _, window, settings = card
    shown = [
        i.objectName()
        for i in visual_children(window.contentItem())
        if i.objectName().startswith("settingsEngineSignIn") and i.isVisible()
    ]
    assert shown == ["settingsEngineSignIn1"]  # Not OpenCode, and not one that isn't installed.
    button = find_control(window, "settingsEngineSignIn1")
    assert button.property("text") == "Sign in"
    assert button.property("accessibleLabel") == "Sign in, Sarvam Code"

    opened = []
    settings._open_terminal = lambda command: opened.append(command) or "Opened."
    here, github = (
        find_control(window, name) for name in ("settingsEnginesNotice", "settingsSignInNotice")
    )
    click(window, "settingsEngineSignIn1")
    assert opened == ["sarvam login"]
    assert (here.property("text"), here.isVisible(), github.isVisible()) == ("Opened.", True, False)

    settings.signIn()
    application.processEvents()
    assert opened[1] == "cmd /c opencode auth login"  # GitHub is signed in here.
    assert (here.isVisible(), github.isVisible()) == (False, True)


def test_a_long_error_wraps_and_stays_inside_the_card(card):
    _, _, window, _ = card
    card_item = find_control(window, "settingsEnginesCard")
    line = find_control(window, "settingsEngineLine4")
    right = line.mapToScene(QPointF(line.width(), 0)).x()
    card_right = card_item.mapToScene(QPointF(card_item.width(), 0)).x()
    bottom = line.mapToScene(QPointF(0, line.height())).y()
    card_bottom = card_item.mapToScene(QPointF(0, card_item.height())).y()
    assert line.height() > 30 and right <= card_right and bottom <= card_bottom
    row = find_control(window, "settingsEngine4")
    assert row.width() == pytest.approx(card_item.width() - 40, abs=1)
    assert right <= row.mapToScene(QPointF(row.width(), 0)).x()


def test_check_again_rechecks_the_engines(card, monkeypatch, qtbot):
    _, _, window, settings = card
    heading = find_control(window, "settingsEnginesHeading")
    assert heading.property("text") == "Engines"
    assert find_control(window, "settingsEnginesHint").property("text") == HINT
    check = find_control(window, "settingsCheckEngines")
    assert check.property("text") == "Check again"
    assert check.mapToScene(QPointF(0, 0)).x() > heading.mapToScene(QPointF(0, 0)).x()
    card_item = find_control(window, "settingsEnginesCard")
    card_inner_right = card_item.mapToScene(QPointF(card_item.width() - 20, 0)).x()
    for name in ("settingsCheckEngines", "settingsRefreshCatalog", "settingsEngineHowTo3"):
        button = next(i for i in visual_children(window.contentItem()) if i.objectName() == name)
        right = button.mapToScene(QPointF(button.width(), 0)).x()
        assert right == pytest.approx(card_inner_right, abs=1), name
    row_widths = [find_control(window, f"settingsEngine{i}").width() for i in range(7)]
    assert row_widths == pytest.approx([card_item.width() - 40] * 7, abs=1)
    calls = []
    monkeypatch.setattr(engines, "detect_all", lambda: calls.append(1) or {})
    click(window, "settingsCheckEngines")
    qtbot.waitUntil(lambda: bool(calls), timeout=5000)


BACK = datetime.now(timezone.utc) + timedelta(hours=3)


@pytest.mark.parametrize("detected", [True, False])
@pytest.mark.parametrize(
    ("entry", "model", "engine", "state", "before"),
    [
        ("OpenCode Go/model1", "model1", "OpenCode", "Ready", "Ready"),
        ("OpenCode Go/model2", "model2", "OpenCode", f"Back {BACK.astimezone():%H:%M}", None),
        ("OpenCode Go/gone", "gone", "OpenCode", "not in your model list", None),
        ("sarvam-code:sarvam-105b", "sarvam-105b", "Sarvam Code", "Ready", "Ready"),
        ("codex:some/model", "some/model", "Codex CLI", "Not installed", "Ready"),
        ("claude-code:one", "one", "Claude Code", "Needs update", "Ready"),
        ("gemini:one", "one", "Gemini CLI", "Requires repair", "Ready"),
    ],
)
def test_a_list_row_shows_model_engine_and_state(
    card, entry, model, engine, state, before, detected
):
    application, _, window, settings = card
    settings._review = [entry]
    settings._resting = {"OpenCode Go/model2": BACK, "codex:some/model": BACK} if detected else {}
    if model == "model2":
        settings._resting = {entry: BACK}
    if not detected:
        settings._engine_statuses = {}
        state = before or state
    settings.changed.emit()
    application.processEvents()
    name = find_control(window, "settingsReviewName0")
    assert name.property("text") == model
    assert name.property("accessibleLabel") == f"1. {model}, {engine}, {state}"
    assert find_control(window, "settingsReviewEngine0").property("text") == engine
    assert find_control(window, "settingsReviewState0").property("text") == state
    remove = find_control(window, "settingsReviewRemove0").property("accessibleLabel")
    assert entry in remove
