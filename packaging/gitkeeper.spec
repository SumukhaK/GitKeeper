from pathlib import Path

import PySide6
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parent
pyside = Path(PySide6.__file__).parent
datas = [
    (str(root / "src" / "gitkeeper" / "ui" / "assets"), "gitkeeper/ui/assets"),
    (str(root / "src" / "gitkeeper" / "ui" / "qml"), "gitkeeper/ui/qml"),
    (str(root / "src" / "gitkeeper" / "relay" / "default_prompts"), "gitkeeper/relay/default_prompts"),
    (str(pyside / "qml"), "PySide6/qml"),
]
datas += collect_data_files("PySide6", subdir="plugins")
datas += copy_metadata("gitkeeper")

a = Analysis(
    [str(root / "packaging" / "entry.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "PySide6.QtNetwork",
        "PySide6.QtOpenGL",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickControls2",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(root / "packaging" / "rthook_qml.py")],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GitKeeper",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "packaging" / "gitkeeper.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="GitKeeper",
)
