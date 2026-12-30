"""Do dragging, double click, snapping and the window buttons work? python click_test.py out-folder

MOVES THE REAL MOUSE for about 45 seconds. Opens three small windows, one after the other, and
clicks only inside them. It stops at once when somebody moves the mouse, or when anything else
lies over its window. Windows only.
"""

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PySide6 import __version__
from PySide6.QtCore import Qt, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

QML = """
import QtQuick
import QtQuick.Controls.Basic
ApplicationWindow {
    id: window
    readonly property real strip: SafeArea.margins.top
    property int presses: 0
    property int doubles: 0
    x: 260; y: 200; width: 900; height: 420; visible: true; title: "GitKeeper trial"; color: "#0E0E0D"
    flags: Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint | Qt.CustomizeWindowHint
        | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint
        | Qt.WindowCloseButtonHint TITLE
    Item {
        y: -window.strip; width: parent.width; height: window.strip; visible: OWN
        DragHandler { target: null; onActiveChanged: if (active) window.startSystemMove() }
        TapHandler {
            onDoubleTapped: window.visibility === Window.Maximized ? window.showNormal() : window.showMaximized()
        }
    }
    Rectangle {
        y: 0; width: parent.width; height: 48; color: "#1B1A18"
        MouseArea { anchors.fill: parent; onPressed: window.presses++; onDoubleClicked: window.doubles++ }
    }
}
"""
WAYS = (("Qt alone, with title flag", "| Qt.WindowTitleHint", "false"),
        ("Qt alone, without title flag", "", "false"),
        ("own handlers, without title flag", "", "true"))  # fmt: skip

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
if sys.platform != "win32":
    sys.exit("Windows only")
user = ctypes.WinDLL("user32")
user.WindowFromPoint.argtypes, user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user.GetAncestor.argtypes, user.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
for name in ("IsZoomed", "IsIconic", "IsWindow", "IsWindowVisible", "GetDpiForWindow"):
    getattr(user, name).argtypes = [wintypes.HWND]
user.GetWindowRect.argtypes = user.GetClientRect.argtypes = [
    wintypes.HWND,
    ctypes.POINTER(wintypes.RECT),
]
user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
DOWN, UP = (8, 16) if user.GetSystemMetrics(23) else (2, 4)  # swapped mouse buttons


class Stopped(Exception):
    pass


class Mouse:
    def __init__(self, hwnd):
        self.hwnd, self.at, self.held = hwnd, None, False

    def where(self):
        point = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(point))
        return point

    def move(self, x, y):
        now = self.where()
        if self.at and max(abs(now.x - self.at[0]), abs(now.y - self.at[1])) > 4:
            raise Stopped("somebody moved the mouse")
        wide, high = user.GetSystemMetrics(0) - 1, user.GetSystemMetrics(1) - 1
        user.mouse_event(0x8001, round(x * 65535 / wide), round(y * 65535 / high), 0, 0)
        time.sleep(0.03)
        now = self.where()
        self.at = (now.x, now.y)

    def down(self):
        if user.GetAncestor(user.WindowFromPoint(self.where()), 2) != self.hwnd:
            raise Stopped("something else lies over the window")
        user.mouse_event(DOWN, 0, 0, 0, 0)
        self.held = True

    def up(self):
        if self.held:
            user.mouse_event(UP, 0, 0, 0, 0)
        self.held = False

    def click(self, x, y, times=1):
        self.move(x, y)
        time.sleep(0.25)
        for _ in range(times):
            self.down()
            time.sleep(0.05)
            self.up()
            time.sleep(0.07)
        time.sleep(0.9)

    def drag(self, x, y, to_x, to_y):
        self.move(x, y)
        time.sleep(0.2)
        self.down()
        for step in range(1, 21):
            self.move(x + (to_x - x) * step / 20, y + (to_y - y) * step / 20)
        time.sleep(0.4)
        self.up()
        time.sleep(0.9)


def play(hwnd, say):
    mouse = Mouse(hwnd)
    dpi = user.GetDpiForWindow(hwnd)
    high = sum(user.GetSystemMetricsForDpi(which, dpi) for which in (4, 32, 92))
    wide = high * 1.5

    def corner():
        point, rect = wintypes.POINT(0, 0), wintypes.RECT()
        user.ClientToScreen(hwnd, ctypes.byref(point))
        user.GetClientRect(hwnd, ctypes.byref(rect))
        return point.x, point.y, rect.right

    def button(number):
        x, y, width = corner()
        return x + width - wide * (number - 0.5), y + high * 0.7

    def grip():
        x, y, width = corner()
        return x + width * 0.45, y + high * 0.7

    try:
        x, y, _ = corner()
        mouse.click(x + 300, y + high * 2, times=2)
        old = corner()
        gx, gy = grip()
        mouse.drag(gx, gy, gx + 120, gy + 90)
        new = corner()
        say(f"drag by 120, 90: moved by {new[0] - old[0]}, {new[1] - old[1]}")
        mouse.click(*grip(), times=2)
        say(f"double click: maximised {bool(user.IsZoomed(hwnd))}")
        if user.IsZoomed(hwnd):
            mouse.click(*grip(), times=2)
            say(f"double click again: back to normal {not user.IsZoomed(hwnd)}")
        user.ShowWindow(hwnd, 9)
        time.sleep(0.5)
        gx, gy = grip()
        mouse.drag(gx, gy, gx, 0)
        say(f"drag to the top edge: snapped to maximised {bool(user.IsZoomed(hwnd))}")
        user.ShowWindow(hwnd, 9)
        time.sleep(0.5)
        mouse.click(*button(2))
        say(f"maximise button: {bool(user.IsZoomed(hwnd))}")
        if user.IsZoomed(hwnd):
            mouse.click(*button(2))
            say(f"restore button: {not user.IsZoomed(hwnd)}")
        user.ShowWindow(hwnd, 9)
        time.sleep(0.5)
        mouse.click(*button(3))
        say(f"minimise button: {bool(user.IsIconic(hwnd))}")
        user.ShowWindow(hwnd, 9)
        time.sleep(0.7)
        mouse.click(*button(1))
        gone = not user.IsWindow(hwnd) or not user.IsWindowVisible(hwnd)
        say(f"close button: {gone}")
    except Stopped as why:
        say(f"STOPPED: {why}")
        return False
    finally:
        mouse.up()
    return True


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


print("PySide6", __version__)
for number, (name, title, own) in enumerate(WAYS, 1):
    print(f"\n{name}")
    engine = QQmlApplicationEngine()
    text = QML.replace("TITLE", title).replace("OWN", own)
    engine.loadData(text.encode(), QUrl("file:///trial.qml"))
    window = engine.rootObjects()[0]
    window.raise_()
    window.requestActivate()
    wait(1.5)
    # From the screen, because Windows' buttons and title aren't in the window's own picture.
    shot = window.screen().grabWindow(0, window.x(), window.y(), window.width(), window.height())
    shot.save(str(out / f"click-test-{number}.png"))
    done = []
    worker = threading.Thread(
        target=lambda hwnd=int(window.winId()): done.append(play(hwnd, print)), daemon=True
    )
    worker.start()
    while worker.is_alive():
        wait(0.05)
    print(
        f"one double click in the header arrived as {window.property('presses')} presses"
        f" and {window.property('doubles')} double clicks (right: 2 presses, 1 double click)"
    )
    window.close()
    wait(0.3)
    engine.deleteLater()
    if not done or not done[0]:
        break
app.quit()
