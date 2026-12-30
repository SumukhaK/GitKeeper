"""Can one open window go between our title bar and Windows' own? python switch_test.py out-folder

Opens one small window for about 25 seconds and switches it a few times. Clicks nothing and moves
nothing. Prints sizes after every switch and saves pictures of that part of the screen.
"""

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PySide6 import __version__
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

QML = """
import QtQuick
import QtQuick.Controls.Basic
ApplicationWindow {
    id: window
    property bool art: true
    property bool reopen: false
    readonly property real strip: SafeArea.margins.top
    readonly property real pageTop: page.mapToItem(null, 0, 0).y
    readonly property real pageHeight: page.height
    readonly property int ours: Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint
        | Qt.CustomizeWindowHint | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint
        | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
    x: 260; y: 160; width: 900; height: 445; visible: true; title: "GitKeeper trial"; color: "#0E0E0D"
    flags: ours
    function change(on) {
        if (reopen) visible = false
        art = on
        Application.styleHints.colorScheme = on ? Qt.Dark : Qt.Unknown
        flags = on ? ours : Qt.Window
        if (reopen) visible = true
    }
    Component.onCompleted: Application.styleHints.colorScheme = Qt.Dark
    Rectangle { visible: window.art; y: -window.strip; width: parent.width; height: window.strip; color: "#6B2C10" }
    Rectangle {
        id: page
        anchors.fill: parent; color: "#1B1A18"; border.color: "#FF6B2C"; border.width: 2
        Text { x: 20; y: 14; text: "The orange frame is the page"; color: "#ECE7DC"; font.pixelSize: 14 }
    }
}
"""
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
engine = QQmlApplicationEngine()
engine.loadData(QML.encode(), QUrl("file:///trial.qml"))
window = engine.rootObjects()[0]
print("PySide6", __version__, "scale", window.devicePixelRatio())


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def outer():
    if sys.platform != "win32":
        return None
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(window.winId())), ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


number = 0


def report(name):
    global number
    number += 1
    wait(1.2)
    print(
        f"{number}. {name}: window {window.x()},{window.y()} {window.width()}x{window.height()},"
        f" strip {window.property('strip')}, page from {window.property('pageTop')}"
        f" height {window.property('pageHeight')}, whole window on screen {outer()}"
    )
    at = window.frameGeometry()
    picture = window.screen().grabWindow(0, at.x(), at.y(), at.width(), at.height())
    picture.save(str(out / f"switch-test-{number}.png"))


window.raise_()
report("our title bar at the start")
for reopen in (False, True):
    window.setProperty("reopen", reopen)
    how = "closed and opened" if reopen else "while open"
    window.change(False)
    report(f"Windows' title bar, {how}")
    window.change(True)
    report(f"our title bar again, {how}")
    window.showMaximized()
    wait(0.5)
    window.change(False)
    report(f"maximised, Windows' title bar, {how}")
    window.change(True)
    report(f"maximised, our title bar again, {how}")
    window.showNormal()
    report(f"back to normal size, {how}")
window.close()
