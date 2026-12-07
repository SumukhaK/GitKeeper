import ctypes
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.icon import window_icon
from gitkeeper.ui.tray import TrayIcon

APP_USER_MODEL_ID = "SumukhaK.GitKeeper"


def _set_windows_app_id() -> None:
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def main(
    argv: Sequence[str] | None = None,
    reviews_view_model: Any = None,
    settings_view_model: Any = None,
    home_view_model: Any = None,
    setup_view_model: Any = None,
    store: Any = None,
) -> int:
    _set_windows_app_id()
    QQuickStyle.setStyle("Basic")
    application = QApplication(list(argv) if argv is not None else sys.argv)
    application.setWindowIcon(window_icon())
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    context.setContextProperty("appReviewsViewModel", reviews_view_model)
    context.setContextProperty("appHomeViewModel", home_view_model)
    context.setContextProperty("appSetupViewModel", setup_view_model)
    translator = Translator(store=store)
    context.setContextProperty("i18n", translator)

    qml_path = Path(__file__).parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    tray = TrayIcon(engine.rootObjects()[0], translator)
    tray.show()
    return application.exec()
