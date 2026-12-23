import glob
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "gitkeeper" / "ui"


def _not_shipped(folder: Path) -> list[str]:
    """The window's files under `folder` that no package-data pattern matches."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = pyproject["tool"]["setuptools"]["package-data"]["gitkeeper.ui"]
    shipped = {
        folder / match
        for pattern in patterns
        for match in glob.glob(pattern, root_dir=folder, recursive=True)
    }
    files = (path for path in folder.rglob("*") if path.suffix in {".qml", ".js", ".png"})
    return sorted(path.relative_to(folder).as_posix() for path in files if path not in shipped)


def test_every_file_the_window_needs_is_in_the_package():
    assert _not_shipped(UI) == []


def test_subfolders_scripts_and_pictures_are_shipped_but_not_from_anywhere(tmp_path):
    for name in ("qml/Main.qml", "qml/settings/Models.qml", "qml/walk.js", "qml/fox/walk.js"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "kitsune.png").touch()
    (tmp_path / "stray.png").touch()
    assert _not_shipped(tmp_path) == ["stray.png"]
