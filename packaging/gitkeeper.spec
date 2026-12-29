import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import PySide6
from PyInstaller.utils.hooks import collect_data_files, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

root = Path(SPECPATH).parent
pyside = Path(PySide6.__file__).parent
datas = [
    (str(root / "src" / "gitkeeper" / "ui" / "qml"), "gitkeeper/ui/qml"),
    (str(root / "src" / "gitkeeper" / "relay" / "default_prompts"), "gitkeeper/relay/default_prompts"),
    (str(pyside / "qml"), "PySide6/qml"),
]
# A pattern, not the folder: PyInstaller refuses a folder that does not exist yet.
assets = root / "src" / "gitkeeper" / "ui" / "assets"
datas += [(str(picture), "gitkeeper/ui/assets") for picture in assets.glob("*.png")]
datas += collect_data_files("PySide6", subdir="plugins")
datas += copy_metadata("gitkeeper")

version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
numbers = tuple(map(int, (version + ".0.0.0").split(".")[:4]))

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
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("FileDescription", "GitKeeper"),
                            StringStruct("FileVersion", version),
                            StringStruct("ProductName", "GitKeeper"),
                            StringStruct("ProductVersion", version),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    ),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="GitKeeper",
)
