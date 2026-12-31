"""Start Qt, load the QML window and give it the view models."""

import ctypes
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from gitkeeper.ui import taskbar
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.icon import window_icon
from gitkeeper.ui.tray import TrayIcon

APP_USER_MODEL_ID = "SumukhaK.GitKeeper"


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def _use_one_chinese_font() -> None:
    """Our fonts have no Chinese. Left to itself, Windows takes some characters from a
    Japanese font and only the rest from a Chinese one."""
    for family in ("Segoe UI Variable Text", "Segoe UI", "Cascadia Mono", "Consolas"):
        QFont.insertSubstitution(family, "Microsoft YaHei UI")


def main(
    argv: Sequence[str] | None = None,
    reviews_view_model: Any = None,
    settings_view_model: Any = None,
    home_view_model: Any = None,
    setup_view_model: Any = None,
    problems_view_model: Any = None,
    queue_view_model: Any = None,
    store: Any = None,
    translator: Any = None,
    instance: Any = None,
    notifier: Any = None,
) -> int:
    _set_windows_app_id()
    _use_one_chinese_font()
    QQuickStyle.setStyle("Basic")
    application = QApplication(list(argv) if argv is not None else sys.argv)
    # Decided once: an open window can't change its title bar cleanly.
    own_title_bar = store is None or store.get_setting("titleBar.motion", "true") == "true"
    if own_title_bar:
        application.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    icon = window_icon()
    application.setWindowIcon(icon)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appOwnTitleBar", own_title_bar)
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    context.setContextProperty("appReviewsViewModel", reviews_view_model)
    context.setContextProperty("appHomeViewModel", home_view_model)
    context.setContextProperty("appSetupViewModel", setup_view_model)
    context.setContextProperty("appProblemsViewModel", problems_view_model)
    context.setContextProperty("appQueueViewModel", queue_view_model)
    context.setContextProperty("appNotifier", notifier)
    translator = translator or Translator(store=store)
    context.setContextProperty("i18n", translator)

    qml_path = Path(__file__).parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    taskbar.apply(window, icon)
    tray = TrayIcon(window, translator)
    tray.show()
    if notifier is not None:
        notifier.wanted.connect(tray.notify)
        tray.message_opened.connect(notifier.opened)
    if instance is not None:
        instance.listen(tray.reveal)
    return application.exec()
