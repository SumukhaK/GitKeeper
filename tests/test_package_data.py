import ast
import glob
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "gitkeeper" / "ui"
SPEC = ROOT / "packaging" / "gitkeeper.spec"


def _needed(path: Path, folder: Path) -> bool:
    """Every file under qml, whatever its ending, except the source of a compiled shader."""
    if (folder / "qml") not in path.parents:
        return path.suffix in {".qml", ".js", ".png"}
    return path.is_file() and not (
        path.suffix == ".frag" and path.with_name(path.name + ".qsb").exists()
    )


def _not_shipped(folder: Path) -> list[str]:
    """The window's files under `folder` that no package-data pattern matches."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = pyproject["tool"]["setuptools"]["package-data"]["gitkeeper.ui"]
    shipped = {
        folder / match
        for pattern in patterns
        for match in glob.glob(pattern, root_dir=folder, recursive=True)
    }
    files = (path for path in folder.rglob("*") if _needed(path, folder))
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


def test_compiled_shaders_are_shipped_and_a_new_file_type_is_noticed(tmp_path):
    (tmp_path / "qml" / "titlebar").mkdir(parents=True)
    for name in ("Any.frag", "Any.frag.qsb", "Uncompiled.frag", "Any.ttf"):
        (tmp_path / "qml" / "titlebar" / name).touch()
    assert _not_shipped(tmp_path) == ["qml/titlebar/Any.ttf", "qml/titlebar/Uncompiled.frag"]


def test_the_window_asks_for_a_qt_that_can_draw_behind_the_windows_buttons():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "PySide6>=6.9" in pyproject["project"]["optional-dependencies"]["ui"]


def _calls(tree: ast.AST, name: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
    ]


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _spec_tree() -> ast.Module:
    return ast.parse(SPEC.read_text(encoding="utf-8"))


def _project_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]


def _version_info(tree: ast.Module) -> ast.Call:
    version = _keyword(_calls(tree, "EXE")[0], "version")
    assert isinstance(version, ast.Call) and isinstance(version.func, ast.Name)
    assert version.func.id == "VSVersionInfo"
    return version


def _string_structs(version: ast.Call) -> dict[str, ast.expr]:
    return {call.args[0].value: call.args[1] for call in _calls(version, "StringStruct")}


def test_exe_version_info_names_the_app():
    version = _version_info(_spec_tree())
    structs = _string_structs(version)
    assert getattr(structs["FileDescription"], "value", None) == "GitKeeper"
    assert getattr(structs["ProductName"], "value", None) == "GitKeeper"
    assert _calls(version, "StringFileInfo")
    assert _calls(version, "VarFileInfo")


def test_version_info_reads_the_version_instead_of_copying_it():
    text = SPEC.read_text(encoding="utf-8")
    tree = _spec_tree()
    assert _project_version() not in text
    version = _version_info(tree)
    structs = _string_structs(version)
    assert isinstance(structs["FileVersion"], ast.Name)
    assert isinstance(structs["ProductVersion"], ast.Name)
    assert structs["FileVersion"].id == structs["ProductVersion"].id
    name = structs["FileVersion"].id
    statement = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    )
    expression = ast.fix_missing_locations(ast.Expression(statement.value))
    assert eval(compile(expression, str(SPEC), "eval"), {"root": ROOT, "tomllib": tomllib}) == (
        _project_version()
    )
    fixed = _calls(version, "FixedFileInfo")[0]
    assert isinstance(_keyword(fixed, "filevers"), ast.Name)
    assert isinstance(_keyword(fixed, "prodvers"), ast.Name)
