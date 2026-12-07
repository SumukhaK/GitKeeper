import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from unittest.mock import ANY, Mock

from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from gitkeeper.ui import app as ui_app
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.tray import TrayIcon


def application():
    return QApplication.instance() or QApplication([])


def window(visible=False):
    view = Mock()
    view.isVisible.return_value = visible
    return view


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
    application()
    view = window()
    view.isVisible.side_effect = [True, False]
    tray = TrayIcon(view)

    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    view.hide.assert_called_once_with()

    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    view.show.assert_called_once_with()


def test_the_show_action_reveals_a_hidden_window():
    application()
    view = window()
    tray = TrayIcon(view)

    tray.contextMenu().actions()[0].trigger()

    view.show.assert_called_once_with()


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

    assert ui_app.main(argv=[], store=None) == 0

    factory.assert_called_once_with(engine.rootObjects.return_value[0], ANY)
    ui_app.taskbar.apply.assert_called_once_with(engine.rootObjects.return_value[0], ANY)
    tray.show.assert_called_once_with()
