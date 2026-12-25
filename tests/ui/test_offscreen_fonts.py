"""The offscreen platform on Windows needs a font folder before Qt starts."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.mark.skipif(
    sys.platform != "win32", reason="only the Windows offscreen platform lacks fonts"
)
def test_offscreen_qt_can_measure_text():
    QApplication.instance() or QApplication([])
    assert QFontDatabase.families()
