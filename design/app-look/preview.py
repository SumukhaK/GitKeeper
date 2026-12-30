"""Draw design pages: python preview.py out-folder [Page.qml:situation[:WIDTHxHEIGHT] ...]

Opens no window: it uses Qt's "offscreen" platform, where shaders and MultiEffect stay invisible.
With --screen it draws on a real screen. On Linux without one, put this in front:
xvfb-run -a -s "-screen 0 3400x2200x24"
Without pages, it draws Home in every situation, and in three sizes. Prints every QML
warning; there should be none.
"""

import os
import sys
from pathlib import Path

args = sys.argv[1:]
if "--screen" in args:
    args.remove("--screen")
else:
    os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
os.environ.setdefault("QT_SCALE_FACTOR", "2")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
os.environ.setdefault("QML_XHR_ALLOW_FILE_READ", "1")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

here, out = Path(__file__).resolve().parent, Path(args[0])
out.mkdir(parents=True, exist_ok=True)
app = QGuiApplication([])
QFont.insertSubstitutions("Segoe UI", ["Selawik"])
QFont.insertSubstitutions("Cascadia Mono", ["Consolas"])
everything = [f"Home.qml:{name}" for name in ("working", "yourTurn", "stuck", "idle", "german")]
everything += ["Home.qml:working:1280x800", "Home.qml:working:720x680", "Home.qml:german:720x680"]
bad = False
for job in args[1:] or everything:
    page, situation, size = (job.split(":") + ["", ""])[:3]
    width, height = (int(n) for n in (size or "900x680").split("x"))
    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.setColor("#0E0E0D")
    view.engine().warnings.connect(lambda found: print(*(w.toString() for w in found), sep="\n"))
    view.setInitialProperties({"situation": situation} if situation else {})
    view.setSource(QUrl.fromLocalFile(str(here / page)))
    if view.rootObject() is None:
        print(f"{page} doesn't load:", *(e.toString() for e in view.errors()), sep="\n")
        bad = True
        continue
    view.resize(width, height)
    view.show()
    for _ in range(8):
        app.processEvents()
    name = f"{Path(page).stem}-{situation or 'page'}-{width}x{height}.png"
    view.grabWindow().save(str(out / name))
    print("drew", name)
    view.close()
sys.exit(bad)
