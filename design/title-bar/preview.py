"""Draw a title bar style at chosen moments: python preview.py Style.qml out-folder [seconds ...]

Needs PySide6 and a real drawing backend: shaders stay invisible with the "offscreen" platform.
On Linux without a screen: xvfb-run -a -s "-screen 0 3400x800x24" python preview.py ...
Without seconds, it draws the still picture and eight moments of one loop.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_SCALE_FACTOR", "2")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

style, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
app = QGuiApplication([])
for width in (900, 720, 1600):
    view = QQuickView()
    view.setInitialProperties({"style": QUrl.fromLocalFile(str(style)), "width": width})
    view.setSource(QUrl.fromLocalFile(str(Path(__file__).parent / "Header.qml")))
    view.show()
    root = view.rootObject()
    band = root.property("band") if root else None
    if band is None:
        sys.exit(f"{style.name} doesn't load: {[e.toString() for e in view.errors()]}")
    loop, still = band.property("loopSeconds"), band.property("stillAt")
    times = [float(t) for t in sys.argv[3:]] or [still] + [loop * i / 8 for i in range(8)]
    for second in times if width == 900 else [still]:
        root.setProperty("clock", second)
        for _ in range(5):
            app.processEvents()
        view.grabWindow().save(str(out / f"{style.stem}-{width}-{second:06.2f}.png"))
    print(width, "loop", loop, "still at", still)
    view.close()
