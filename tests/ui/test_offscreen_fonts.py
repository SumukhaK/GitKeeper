"""The offscreen platform on Windows needs a font folder before Qt starts."""

import os
import subprocess
import sys

import pytest

CHILD = """
import tests.conftest
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

application = QApplication([])
assert QFontDatabase.families()
"""


@pytest.mark.skipif(
    sys.platform != "win32", reason="only the Windows offscreen platform lacks fonts"
)
def test_offscreen_qt_can_measure_text():
    environment = os.environ.copy()
    environment["QT_QPA_PLATFORM"] = "offscreen"
    environment.pop("QT_QPA_FONTDIR", None)

    completed = subprocess.run(
        [sys.executable, "-c", CHILD], env=environment, capture_output=True, text=True
    )

    assert completed.returncode == 0, completed.stderr
