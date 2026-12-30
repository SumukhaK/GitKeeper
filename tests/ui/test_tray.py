import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from unittest.mock import ANY, Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QWindow
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from gitkeeper.ui import app as ui_app
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.tray import TrayIcon


def application():
    return QApplication.instance() or QApplication([])


def window():
    application()
    return QWindow()


def labels(tray):
    return [action.text() for action in tray.contextMenu().actions() if action.text()]


def test_the_tray_menu_offers_showing_the_window_and_quitting():
    application()
    tray = TrayIcon(window())
    assert labels(tray) == ["Show GitKeeper", "Quit GitKeeper"]


def test_the_tray_menu_follows_the_chosen_language():
    application()
    translator = Translator()
    tray = TrayIcon(window(), translator)

    translator.select_language(1)

    assert labels(tray) == ["Mostrar GitKeeper", "Salir de GitKeeper"]


def test_clicking_the_icon_toggles_the_window():
    view = window()
    view.setVisible(True)
    tray = TrayIcon(view)

    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert not view.isVisible()

    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert view.isVisible()


@pytest.mark.parametrize("visible", [False, True])
def test_a_double_click_leaves_the_window_visible_and_in_front(visible):
    view = window()
    view.setVisible(visible)
    view.requestActivate = Mock()
    tray = TrayIcon(view)

    for reason in ("Trigger", "DoubleClick"):  # The order in which Windows sends them.
        tray.activated.emit(QSystemTrayIcon.ActivationReason[reason])

    assert view.isVisible()
    view.requestActivate.assert_called_with()


MAXIMIZED = Qt.WindowState.WindowMaximized
MINIMIZED = Qt.WindowState.WindowMinimized
NORMAL = Qt.WindowState.WindowNoState


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize(
    ("before", "after"),
    [
        (NORMAL, NORMAL),
        (MINIMIZED, NORMAL),
        (MAXIMIZED, MAXIMIZED),
        (MAXIMIZED | MINIMIZED, MAXIMIZED),
    ],
)
def test_the_show_action_brings_the_window_back_in_its_size(before, after, visible):
    view = window()
    view.setWindowStates(before)
    view.setVisible(visible)
    view.requestActivate = Mock()
    tray = TrayIcon(view)

    tray.contextMenu().actions()[0].trigger()

    assert view.isVisible()
    assert view.windowStates() == after
    view.requestActivate.assert_called_once_with()


def test_the_window_gets_a_tray_icon(monkeypatch):
    application()
    engine = Mock()
    engine.rootObjects.return_value = [object()]
    running = Mock()
    running.exec.return_value = 0
    monkeypatch.setattr(ui_app, "QApplication", Mock(return_value=running))
    monkeypatch.setattr(ui_app, "QQmlApplicationEngine", Mock(return_value=engine))
    monkeypatch.setattr(ui_app, "window_icon", Mock())
    monkeypatch.setattr(ui_app.QQuickStyle, "setStyle", Mock())
    tray = Mock()
    factory = Mock(return_value=tray)
    monkeypatch.setattr(ui_app, "TrayIcon", factory)
    monkeypatch.setattr(ui_app, "taskbar", Mock())

    instance = Mock()

    assert ui_app.main(argv=[], store=None, instance=instance) == 0

    factory.assert_called_once_with(engine.rootObjects.return_value[0], ANY)
    ui_app.taskbar.apply.assert_called_once_with(engine.rootObjects.return_value[0], ANY)
    # Without it, Windows takes the characters of one Chinese sentence from two fonts.
    for family in ("Segoe UI Variable Text", "Segoe UI", "Cascadia Mono", "Consolas"):
        assert QFont.substitutes(family) == ["microsoft yahei ui"]
    tray.show.assert_called_once_with()
    instance.listen.assert_called_once_with(tray.reveal)


def test_a_notification_shows_under_gitkeepers_name(monkeypatch):
    tray = TrayIcon(window())
    monkeypatch.setattr(tray, "showMessage", Mock())

    tray.notify("#606 is ready to merge", "o/setu", 606)

    tray.showMessage.assert_called_once_with("GitKeeper", "#606 is ready to merge", ANY)


def test_a_click_on_a_notification_shows_the_window_and_says_what_it_was_about(monkeypatch):
    view, opened = window(), Mock()
    tray = TrayIcon(view)
    monkeypatch.setattr(tray, "showMessage", Mock())
    tray.message_opened.connect(opened)
    tray.notify("#606 is ready to merge", "o/setu", 606)

    tray.messageClicked.emit()

    assert view.isVisible()
    opened.assert_called_once_with("o/setu", 606)
