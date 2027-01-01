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
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtTest import QTest

from tests.ui.screens import CONFIRM_DIALOG, HEIGHT, SCREENS, WIDTH, measured_popup, open_app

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


def draw(screen, folder, measures=None):
    """The picture of one screen of a fresh window; a popup's size goes into ``measures``."""
    window, close = open_app(folder, setup=screen.name == "setup")
    try:
        screen.show(window)
        QTest.qWait(50)  # A list makes its rows when a frame is drawn.
        image = window.grabWindow()
        assert_shown(window, screen)
        if measures is not None:
            measures.update(measured_popup(window) or {})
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
    measures = {}
    image = draw(screen, tmp_path, measures)
    assert (image.width(), image.height()) == (WIDTH, HEIGHT)
    assert not one_colour(image), f"{screen.name} is one single colour"
    if OUTPUT:
        Path(OUTPUT).mkdir(parents=True, exist_ok=True)
        assert image.save(str(Path(OUTPUT, f"{screen.name}.png")))
        if measures:
            Path(OUTPUT, f"{screen.name}.popup.json").write_text(
                json.dumps(measures), encoding="utf-8"
            )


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


def measured(name, folder, change=lambda window: None):
    window, close = open_app(folder)
    try:
        next(screen for screen in SCREENS if screen.name == name).show(window)
        change(window)
        QTest.qWait(50)
        return measured_popup(window)
    finally:
        close()


@pytest.mark.parametrize("name", [s.name for s in SCREENS if s.design == CONFIRM_DIALOG])
def test_every_confirm_popup_keeps_the_same_margins(name, tmp_path):
    """Left, top, right and bottom: from the popup's edge to the nearest text or button."""
    assert measured(name, tmp_path)["margins"] == [24, 24, 24, 24]


def test_buttons_on_the_edge_are_measured(tmp_path):
    """The fault of #1004, which a model overlooked in the pictures."""

    def push_to_the_edge(window):
        for found in window.findChildren(QObject):
            if found.inherits("QQuickDialog") and found.property("opened"):
                found.property("footer").setProperty("padding", 0)

    assert measured("export", tmp_path, push_to_the_edge)["margins"] == [24, 24, 0, 0]


def test_a_page_has_no_popup_to_measure(tmp_path):
    assert measured("home", tmp_path) is None


WINDOW = """import QtQuick
import QtQuick.Controls
ApplicationWindow {
    width: 400; height: 300; visible: true
    Popup {
        x: 50; y: 40; width: 200; height: 100; padding: 0; visible: true
        contentItem: Item { %s }
    }
}"""
LONG = 'text: "words that run on and on and on and on and on, far out of the popup"'


@pytest.mark.parametrize(
    ("content", "margins"),
    [
        ("Text { x: 20; y: 30; width: 160; height: 20; " + LONG + "}", [20, 30, 0, 50]),
        (
            "Text { x: 20; y: 30; width: 160; height: 20; "
            "horizontalAlignment: Text.AlignRight; " + LONG + "}",
            [0, 30, 20, 50],
        ),
        (
            "Text { x: 20; y: 30; width: 160; height: 20; clip: true; " + LONG + "}",
            [20, 30, 20, 50],
        ),
        (
            "Text { x: 20; y: 30; width: 160; height: 20; wrapMode: Text.Wrap; "
            "font.pixelSize: 40; " + LONG + "}",
            [20, 30, 20, 0],
        ),
        (
            "Rectangle { anchors.fill: parent; "
            'Text { x: 20; y: 30; width: 160; height: 20; text: "a" } }',
            [20, 30, 20, 50],
        ),
        (
            "Rectangle { y: 25; width: parent.width; height: 30; "
            'Text { x: 20; y: 5; width: 160; height: 20; text: "a" } }',
            [20, 30, 20, 50],
        ),
        (
            "Rectangle { x: 20; y: 30; width: 30; height: 30; "
            'Text { anchors.centerIn: parent; text: "a" } }',
            [20, 30, 150, 40],
        ),
        ("Rectangle { anchors.fill: parent }", None),
    ],
    ids=["too-long", "right", "clipped", "too-high", "filled", "row", "seal", "no-text"],
)
def test_what_counts_as_the_content_of_a_popup(qapp, content, margins):
    assert measured_content(content) == (margins and {"at": [50, 40, 200, 100], "margins": margins})


def test_a_plain_button_with_too_long_a_text_is_measured(qapp):
    """Qt makes that text itself and shortens it; asking it for its alignment crashed Python."""
    found = measured_content("Button { x: 20; y: 30; width: 60; height: 20; " + LONG + "}")
    assert found["margins"][:3] == [20, 30, 120], "the last one depends on the font"


def measured_content(content):
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData((WINDOW % content).encode(), "")
    window = component.create()
    assert window, component.errorString()
    QTest.qWait(50)
    found = measured_popup(window)
    window.deleteLater()
    return found
