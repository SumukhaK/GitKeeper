"""Draws every page and popup, to GITKEEPER_SCREENS_DIR when it is set."""

import json
import os
import re
from dataclasses import replace
from pathlib import Path

import pytest
import shiboken6
from PySide6.QtCore import QObject
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from tests.ui.screens import CONFIRM_DIALOG, HEIGHT, SCREENS, WIDTH, open_app

ROOT = Path(__file__).parents[2]
QML = ROOT / "src/gitkeeper/ui/qml"
OUTPUT = os.environ.get("GITKEEPER_SCREENS_DIR")
POPUPS = {"Dialog", "Popup", "GkDialog", "ConfirmDialog"}
BASES = {"GkDialog.qml", "ConfirmDialog.qml"}


def root_type(path):
    """The type of the file's root: the first line that opens an object."""
    return re.search(r"^(?:\w+\.)?(\w+)\s*\{", path.read_text(encoding="utf-8"), re.MULTILINE)[1]


def forgotten(folder, screens):
    """The QML files that are a popup, a page or a section, and that no screen draws."""
    drawn = {name for screen in screens for name in screen.qml} | BASES
    return [
        name
        for path in sorted(folder.rglob("*.qml"))
        if (name := path.relative_to(folder).as_posix()) not in drawn
        and (root_type(path) in POPUPS or path.stem.endswith(("Page", "Section")))
    ]


def assert_shown(window, screen):
    """What the screen names is on the window, and open if it is a popup."""
    path = QML / screen.qml[-1]
    made = [
        found
        for found in (*window.findChildren(QObject), *items(window.contentItem()))
        if found.metaObject().className().startswith(path.stem + "_")
    ]
    flag = "opened" if root_type(path) in POPUPS else "visible"
    assert any(found.property(flag) for found in made), f"{screen.name} is not {flag}"


def items(item):
    for child in item.childItems():
        yield child
        yield from items(child)


def draw(screen, folder):
    """The picture of one screen of a fresh window."""
    window, close = open_app(folder, setup=screen.name == "setup")
    try:
        screen.show(window)
        QTest.qWait(50)  # A list makes its rows when a frame is drawn.
        image = window.grabWindow()
        assert_shown(window, screen)
        return image
    finally:
        close()


def pixels(image):
    return bytes(image.constBits())


def one_colour(image):
    data = pixels(image)
    return data == data[:4] * (len(data) // 4)


@pytest.mark.parametrize("screen", SCREENS, ids=lambda screen: screen.name)
def test_the_screen_is_drawn(screen, tmp_path):
    image = draw(screen, tmp_path)
    assert (image.width(), image.height()) == (WIDTH, HEIGHT)
    assert not one_colour(image), f"{screen.name} is one single colour"
    if OUTPUT:
        Path(OUTPUT).mkdir(parents=True, exist_ok=True)
        assert image.save(str(Path(OUTPUT, f"{screen.name}.png")))


def test_the_list_of_screens_is_written_beside_the_pictures():
    rows = [{key: getattr(screen, key) for key in ("name", "qml", "design")} for screen in SCREENS]
    assert len({row["name"] for row in rows}) == len(rows)
    if OUTPUT:
        Path(OUTPUT).mkdir(parents=True, exist_ok=True)
        Path(OUTPUT, "screens.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


@pytest.mark.parametrize("name", ["home", "diagnostics", "details"])
def test_a_second_run_gives_the_same_picture(name, tmp_path):
    """These three show times."""
    screen = next(screen for screen in SCREENS if screen.name == name)
    first, second = tmp_path / "1", tmp_path / "2"
    first.mkdir()
    second.mkdir()
    before = pixels(draw(screen, first))
    QTest.qWait(1100)  # The clock shows seconds.
    assert pixels(draw(screen, second)) == before


def test_a_closed_window_is_gone(tmp_path):
    """A thread may still answer after the store is closed; nothing may read it then."""
    window, close = open_app(tmp_path)
    close()
    assert not shiboken6.isValid(window)


def test_no_page_section_or_popup_is_forgotten():
    assert not (missing := forgotten(QML, SCREENS)), f"no Screen in tests/ui/screens.py: {missing}"


@pytest.mark.parametrize(
    ("name", "root", "expected"),
    [
        ("NewSheet.qml", "GkDialog", ["NewSheet.qml"]),
        ("NewSheet.qml", "Controls.Popup", ["NewSheet.qml"]),
        ("NewPage.qml", "Item", ["NewPage.qml"]),
        ("settings/NewSection.qml", "Item", ["settings/NewSection.qml"]),
        ("NewRow.qml", "Item", []),
        ("GkDialog.qml", "Dialog", []),
        ("HomePage.qml", "Item", []),
    ],
)
def test_a_new_page_section_or_popup_needs_a_screen(tmp_path, name, root, expected):
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(f"import QtQuick\n\n// A {{ comment.\n{root} {{\n}}\n", encoding="utf-8")
    assert forgotten(tmp_path, SCREENS) == expected


def test_every_design_exists():
    folder = ROOT / "docs/design/final"
    designs = {screen.design for screen in SCREENS} - {CONFIRM_DIALOG}
    assert [name for name in designs if not (folder / name).is_file()] == []


def test_a_picture_of_one_colour_is_noticed():
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(0xFF101010)
    assert one_colour(image)
    image.setPixel(3, 3, 0xFFFFFFFF)
    assert not one_colour(image)


def test_a_closed_popup_is_noticed(tmp_path):
    export = next(screen for screen in SCREENS if screen.name == "export")
    with pytest.raises(AssertionError, match="export is not opened"):
        draw(replace(export, show=lambda window: None), tmp_path)
