"""What does a style cost, and can the strip be dragged? python cost_trial.py Katana.qml out-folder

Opens one GitKeeper-like window with the style in its title bar for about 50 seconds and closes it.
It clicks nothing and moves nothing: it asks Windows what a click at each point would do. It prints
processor and graphics use at several speeds, and saves a picture of its own window.
"""

import ctypes
import ctypes.wintypes
import subprocess
import sys
import time
from pathlib import Path

from PySide6 import __version__
from PySide6.QtCore import QCoreApplication, Qt, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtWidgets import QApplication

QML = """
import QtQuick
import QtQuick.Controls.Basic
ApplicationWindow {
    id: window
    readonly property real strip: SafeArea.margins.top
    property int fps: 0
    property real clock: 6
    property bool shown: true
    width: 900; height: 620 + strip; visible: true; title: "GitKeeper trial"; color: "#0E0E0D"
    flags: Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint | Qt.CustomizeWindowHint
        | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint
        | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
    Timer {
        running: window.fps > 0; repeat: true; interval: 1000 / Math.max(1, window.fps)
        onTriggered: window.clock += interval / 1000
    }
    Loader {
        y: -window.strip; width: parent.width; height: window.strip + 48
        visible: window.shown
        source: "STYLE"
        onLoaded: item.clock = Qt.binding(() => window.clock % item.loopSeconds)
    }
    Text { x: 52; y: 15; text: "GitKeeper        Home        Reviews        Settings"; color: "#ECE7DC"; font.pixelSize: 14 }
}
"""
HITS = {0: "nowhere", 1: "content", 2: "drags the window", 3: "window menu", 8: "minimise", 9: "maximise",
        12: "resizes at the top", 14: "resizes at the corner", 20: "close"}  # fmt: skip

style, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
engine = QQmlApplicationEngine()
engine.loadData(QML.replace("STYLE", style.as_uri()).encode(), QUrl("file:///trial.qml"))
window = engine.rootObjects()[0]


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def graphics(seconds):
    """This process's share of the graphics chip, from Windows' own counter, or None."""
    counter = (
        rf"\GPU Engine(pid_{QCoreApplication.applicationPid()}_*engtype_3D)\Utilization Percentage"
    )
    done = subprocess.Popen(
        ["powershell", "-NoProfile", "-Command",
         f"((Get-Counter '{counter}' -SampleInterval {seconds}).CounterSamples | Measure-Object CookedValue -Sum).Sum"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)  # fmt: skip
    while done.poll() is None:
        wait(0.05)
    return done.stdout.read().strip() or None


wait(2)
scale = window.devicePixelRatio()
api = window.rendererInterface().graphicsApi()
print(
    "PySide6",
    __version__,
    "scale",
    scale,
    "strip",
    window.property("strip"),
    "drawn with",
    QSGRendererInterface.GraphicsApi(api).name,
)
if sys.platform == "win32":
    user32 = ctypes.windll.user32
    user32.SendMessageW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    corner = ctypes.wintypes.POINT(0, 0)
    user32.ClientToScreen(ctypes.c_void_p(int(window.winId())), ctypes.byref(corner))
    strip = window.property("strip")
    for name, x, y in (("strip, left", 60, 12), ("strip, middle", 450, 12), ("top edge", 450, 1), ("minimise", 785, 12),
                       ("maximise", 831, 12), ("close", 877, 12), ("header, tab", 170, strip + 24), ("header, empty", 450, strip + 24)):  # fmt: skip
        px, py = corner.x + round(x * scale), corner.y + round(y * scale)
        where = ((py & 0xFFFF) << 16) | (px & 0xFFFF)
        hit = user32.SendMessageW(int(window.winId()), 0x0084, 0, where)  # WM_NCHITTEST
        print(f"a click on {name}: {HITS.get(hit, hit)}")
window.grabWindow().save(str(out / "cost-trial.png"))
if style.stem == "Story":
    # Each part of the story by itself, at 24 pictures a second, started at the same moment twice.
    window.setProperty("fps", 24)
    for part, start in (("fire", 0), ("forge", 6), ("katana", 18), ("rain", 31), ("water", 42), ("dry", 53)):  # fmt: skip
        window.setProperty("clock", start)
        wait(0.3)
        cpu, wall = time.process_time(), time.monotonic()
        wait(3.5)
        used = 100 * (time.process_time() - cpu) / (time.monotonic() - wall)
        window.setProperty("clock", start)
        chip = graphics(2) if sys.platform == "win32" else None
        print(f"{part}, 24 pictures a second: {used:.1f}% of one core, graphics chip {chip}%")
    window.close()
    sys.exit()
for shown, fps in ((False, 24), (True, 0), (True, 12), (True, 24), (True, 30), (True, 60)):
    window.setProperty("shown", shown)
    window.setProperty("fps", fps)
    wait(1)
    cpu, wall = time.process_time(), time.monotonic()
    wait(5)
    used = 100 * (time.process_time() - cpu) / (time.monotonic() - wall)
    chip = graphics(2) if sys.platform == "win32" else None
    print(
        f"{'style' if shown else 'no style'}, {fps:2} pictures a second: {used:.1f}% of one core, graphics chip {chip}%"
    )
window.close()
