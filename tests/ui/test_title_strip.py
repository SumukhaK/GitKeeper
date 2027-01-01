"""The strip at the top of the window, where Windows leaves only its three buttons."""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQml import QQmlExpression, qmlContext
from test_qml_accessibility import find_control, load_main_window

from gitkeeper.ui import app as ui_app


@pytest.fixture
def window(application):
    _, engine, window, *_ = load_main_window()
    yield window
    engine.deleteLater()


def set_strip(window, height):
    """Stands for the title bar that Windows leaves to GitKeeper."""
    text = f"SafeArea.additionalMargins.top = {height}"
    QQmlExpression(qmlContext(window), window, text).evaluate()
    assert window.property("strip") == height


def top_of(item):
    return item.mapToScene(QPointF(0, 0)).y()


@pytest.mark.parametrize("strip", [0, 25, 31])
def test_the_window_grows_by_the_strip_and_the_page_starts_below_it(window, strip):
    window.findChild(QObject, "foxPetButton").click()
    set_strip(window, strip)
    panel = find_control(window, "handscrollPanel")
    assert (window.height(), window.minimumHeight()) == (680 + strip, 500 + strip)
    assert (top_of(panel), panel.height()) == (strip, 680)


def test_a_strip_that_changes_on_another_screen_keeps_the_height_the_owner_chose(window):
    set_strip(window, 25)
    window.resize(1000, 800)
    set_strip(window, 31)
    assert (window.width(), window.height()) == (1000, 806)


@pytest.mark.parametrize(
    ("away", "strip"), [("showMaximized", 31), ("showFullScreen", 0), ("showMinimized", 0)]
)
def test_a_window_comes_back_as_high_as_it_was(window, application, away, strip):
    """Windows can leave another strip while the window is maximised or minimised."""
    set_strip(window, 25)
    for _ in range(2):
        getattr(window, away)()
        application.processEvents()
        height = window.height()
        set_strip(window, strip)
        assert window.height() == height
        window.showNormal()
        application.processEvents()
        set_strip(window, 25)
        assert window.height() == 705


@pytest.mark.parametrize("strip", [0, 25])
def test_popups_stay_below_the_strip(window, strip, application):
    window.findChild(QObject, "foxPetButton").click()
    set_strip(window, strip)
    sheet = window.findChild(QObject, "problemSheet")
    dialog = window.findChild(QObject, "exportDialog")
    for popup in (sheet, dialog):
        popup.open()
        application.processEvents()
    background = sheet.property("background")
    assert (top_of(background), background.height()) == (strip, 680)
    background = dialog.property("background")
    middle = top_of(background) + background.height() / 2
    assert middle == pytest.approx(strip + 340, abs=1)


def test_windows_draws_only_the_buttons(window):
    flags = window.flags()
    for wanted in (
        Qt.WindowType.ExpandedClientAreaHint,
        Qt.WindowType.NoTitleBarBackgroundHint,
        Qt.WindowType.CustomizeWindowHint,
        Qt.WindowType.WindowSystemMenuHint,
        Qt.WindowType.WindowMinimizeButtonHint,
        Qt.WindowType.WindowMaximizeButtonHint,
        Qt.WindowType.WindowCloseButtonHint,
    ):
        assert flags & wanted
    # With it, Qt writes the app's icon and name over the strip.
    assert not flags & Qt.WindowType.WindowTitleHint
    assert window.title() == "GitKeeper"


def test_the_buttons_are_light_on_black_on_a_pc_in_light_mode_too(monkeypatch):
    running = Mock()
    running.exec.return_value = 0
    engine = Mock()
    engine.rootObjects.return_value = [object()]
    monkeypatch.setattr(ui_app, "QApplication", Mock(return_value=running))
    monkeypatch.setattr(ui_app, "QQmlApplicationEngine", Mock(return_value=engine))
    for name in ("window_icon", "TrayIcon", "taskbar", "QQuickStyle", "_use_one_chinese_font"):
        monkeypatch.setattr(ui_app, name, Mock())
    assert ui_app.main(argv=[]) == 0
    running.styleHints().setColorScheme.assert_called_once_with(Qt.ColorScheme.Dark)
