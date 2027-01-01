import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gitkeeper.ui import taskbar  # noqa: E402
from gitkeeper.ui.icon import window_icon  # noqa: E402


def application():
    return QApplication.instance() or QApplication([])


def test_the_pngs_carry_the_app_mark():
    application()

    image = QImage.fromData(taskbar.png(window_icon(), 32))

    assert (image.width(), image.height()) == (32, 32)
    flank = image.pixelColor(18, 18)
    assert flank.red() > 200 > flank.green() > flank.blue(), "the fox did not reach the class icon"
    assert image.pixelColor(0, 0).alpha() == 0, "the see-through corners were lost"


def test_the_window_class_gets_the_app_icon(monkeypatch):
    application()
    created = iter([111, 222])
    calls = []

    def create(data, length, _is_icon, version, cx, _cy, _flags):
        calls.append(("create", cx, length > 0))
        return next(created)

    def set_class(hwnd, index, hicon):
        calls.append(("set", hwnd.value, index, hicon.value))

    user32 = SimpleNamespace(CreateIconFromResourceEx=create, SetClassLongPtrW=set_class)
    monkeypatch.setattr(taskbar.ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(taskbar.sys, "platform", "win32")

    taskbar.apply(SimpleNamespace(winId=lambda: 44), window_icon())

    assert calls == [
        ("create", 32, True),
        ("set", 44, taskbar.GCLP_HICON, 111),
        ("create", 16, True),
        ("set", 44, taskbar.GCLP_HICONSM, 222),
    ]


def test_other_platforms_leave_the_class_alone(monkeypatch):
    class Forbidden:
        def __getattr__(self, name):
            raise AssertionError(f"touched ctypes.{name} off Windows")

    monkeypatch.setattr(taskbar.ctypes, "windll", Forbidden(), raising=False)
    monkeypatch.setattr(taskbar.sys, "platform", "linux")

    taskbar.apply(SimpleNamespace(winId=lambda: 1), window_icon())
