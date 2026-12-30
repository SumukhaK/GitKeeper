"""Can GitKeeper draw behind the Windows buttons? python window_trial.py out-folder

Opens a small window of its own for about 40 seconds and closes it. It clicks nothing. It saves a
picture of that window, and prints the size of the title bar and the processor time of an animation.
"""

import platform
import sys
import time
from pathlib import Path

from PySide6 import __version__
from PySide6.QtCore import Qt, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

QML = b"""
import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id: window
    width: 900; height: 620; visible: true; title: "GitKeeper trial"; color: "#0E0E0D"
    flags: Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint | Qt.CustomizeWindowHint
        | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
    topPadding: 0
    property int fps: 0
    property real clock: 0
    readonly property real safeTop: contentItem.SafeArea.margins.top
    readonly property real safeRight: contentItem.SafeArea.margins.right
    Timer {
        running: window.fps > 0; repeat: true; interval: 1000 / Math.max(1, window.fps)
        onTriggered: window.clock += interval / 1000
    }
    Item {
        parent: window.contentItem; width: parent.width; height: 80; clip: true
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: "#7A3A22" }
                GradientStop { position: 1; color: "#0E0E0D" }
            }
        }
        Rectangle {
            width: 160; height: 80; x: (window.clock * 120) % (parent.width + 160) - 160; opacity: 0.4
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 0.5; color: "#ECE7DC" }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        Text { x: 20; y: 46; text: "GitKeeper     Home     Reviews     Settings"; color: "#ECE7DC"; font.pixelSize: 14 }
    }
}
"""

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
print(
    "Windows",
    platform.version(),
    "PySide6",
    __version__,
    "system mode",
    app.styleHints().colorScheme(),
)
app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
engine = QQmlApplicationEngine()
engine.loadData(QML, QUrl("file:///trial.qml"))
window = engine.rootObjects()[0]


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


wait(2)
window.raise_()
wait(1)
print(
    "scale",
    window.devicePixelRatio(),
    "title bar",
    window.property("safeTop"),
    "right",
    window.property("safeRight"),
)
print("window", window.geometry(), "with frame", window.frameGeometry())
g = window.geometry()
window.screen().grabWindow(0, g.x() - 8, g.y() - 40, g.width() + 16, 160).save(
    str(out / "title-bar.png")
)
for fps in (0, 12, 24, 60):
    window.setProperty("fps", fps)
    wait(1)
    cpu, wall = time.process_time(), time.monotonic()
    wait(8)
    print(
        f"{fps:2} frames a second: {100 * (time.process_time() - cpu) / (time.monotonic() - wall):.1f}% of one core"
    )
window.showMaximized()
wait(2)
print("maximised", window.geometry(), "title bar", window.property("safeTop"))
window.close()
