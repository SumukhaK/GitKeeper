"""StepStrip.qml on its own: which step a pull request is at."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication

import gitkeeper.ui
from gitkeeper.ui.i18n import Translator
from tests.ui.test_qml_accessibility import find_visual_child

STRIP = Path(gitkeeper.ui.__file__).parent / "qml" / "StepStrip.qml"
REVIEW, FIX = ["Build", "CI", "Review", "Merge"], ["Build", "CI", "Fix", "Merge"]


@pytest.mark.parametrize(
    ("step", "names", "at"),
    [("build", REVIEW, 0), ("ci", REVIEW, 1), ("review", REVIEW, 2), ("fix", FIX, 2)]
    + [("merge", REVIEW, 3)],
)
def test_the_strip_marks_the_current_step(step, names, at):
    QApplication.instance() or QApplication([])
    translator, view = Translator(), QQuickView()
    view.rootContext().setContextProperty("i18n", translator)
    view.setInitialProperties({"name": "pr", "step": step})
    view.setSource(QUrl.fromLocalFile(str(STRIP)))
    try:
        steps = [find_visual_child(view.rootObject(), f"prStep{n}") for n in range(4)]
        assert [label.property("text") for label in steps] == names
        assert [label.property("font").bold() for label in steps] == [n == at for n in range(4)]
    finally:
        view.deleteLater()
