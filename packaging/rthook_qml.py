import os
import sys

base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
qml = os.path.join(base, "PySide6", "qml")
plugins = os.path.join(base, "PySide6", "plugins")
if os.path.isdir(qml):
    os.environ.setdefault("QML2_IMPORT_PATH", qml)
if os.path.isdir(plugins):
    os.environ.setdefault("QT_PLUGIN_PATH", plugins)
