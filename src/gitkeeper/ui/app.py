import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from gitkeeper.ui.viewmodels.settings import SettingsViewModel


def main(
    argv: Sequence[str] | None = None,
    reviews_view_model: Any = None,
) -> int:
    QQuickStyle.setStyle("Basic")
    application = QGuiApplication(list(argv) if argv is not None else sys.argv)
    settings_view_model = SettingsViewModel()
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    context.setContextProperty("appReviewsViewModel", reviews_view_model)

    qml_path = Path(__file__).parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    return application.exec()
