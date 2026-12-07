import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gitkeeper.ui import app as ui_app  # noqa: E402


def shell(monkeypatch, calls):
    monkeypatch.setattr(
        ui_app,
        "ctypes",
        SimpleNamespace(
            windll=SimpleNamespace(
                shell32=SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=calls.append)
            )
        ),
    )


def test_a_source_run_leaves_the_taskbar_icon_to_the_window(monkeypatch):
    calls = []
    shell(monkeypatch, calls)
    monkeypatch.setattr(ui_app.sys, "platform", "win32")
    monkeypatch.setattr(ui_app.sys, "frozen", False, raising=False)

    ui_app._set_windows_app_id()

    assert calls == [], "an explicit app id makes Windows draw python.exe's icon"


def test_the_packaged_exe_claims_the_gitkeeper_identity(monkeypatch):
    calls = []
    shell(monkeypatch, calls)
    monkeypatch.setattr(ui_app.sys, "platform", "win32")
    monkeypatch.setattr(ui_app.sys, "frozen", True, raising=False)

    ui_app._set_windows_app_id()

    assert calls == [ui_app.APP_USER_MODEL_ID]
