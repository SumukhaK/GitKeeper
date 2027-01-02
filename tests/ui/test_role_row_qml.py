"""RoleRow.qml on its own: one job, drawn from a sample map."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui

ROW = Path(gitkeeper.ui.__file__).parent / "qml" / "RoleRow.qml"
JOB = dict(
    model="hy4",
    seal="SD",
    repository="setu-desktop",
    number=58,
    headline="Building #58 · Show a pairing QR code",
    line="Editing DevicesPage.tsx · 8 s ago",
    timer="6:12",
    edge="working",
    state="building",
)
PARTS = ("Dot", "Ring", "Seal", "Chip", "Headline", "Line", "Timer", "Secondary", "Primary")


@pytest.fixture
def show():
    application = QApplication.instance() or QApplication([])
    views = []

    def load(job, width=423):
        view = QQuickView()
        views.append(view)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setInitialProperties({"job": job, "repositories": ["setu-desktop"]})
        view.setSource(QUrl.fromLocalFile(str(ROW)))
        assert not view.errors()
        view.resize(width, 48)
        view.show()
        application.processEvents()
        return view.rootObject()

    yield load
    for view in views:
        view.close()
        view.deleteLater()


def part(root, name):
    return root.findChild(QObject, f"roleCard{name}")


def rgba(color):
    return QColor(color).getRgb()


@pytest.mark.parametrize(
    ("edge", "state", "marked"),
    [
        ("problem", "stopped", True),
        ("working", "building", False),
        ("ready", "ready", False),
        ("none", "waiting", False),
    ],
)
def test_only_a_problem_has_the_bar_and_the_mark(show, edge, state, marked):
    root = show(JOB | {"edge": edge, "state": state})
    bar = root.findChild(QObject, "roleRowBar")
    assert bar.property("visible") is marked
    assert part(root, "Alert").property("visible") is marked
    assert (bar.property("width"), rgba(bar.property("color"))) == (3, rgba("#EC7B70"))


def test_a_quiet_row_is_grey_and_not_bold(show):
    for quiet, color, weight in ((False, "#ECE7DC", 600), (True, "#A9A398", 400)):
        headline = part(show(JOB | {"quiet": quiet}), "Headline")
        assert rgba(headline.property("color")) == rgba(color)
        assert headline.property("font").weight() == weight


def test_an_empty_map_draws_nothing_and_keeps_its_height(show):
    root = show({})
    assert [name for name in PARTS if part(root, name).property("visible")] == []
    assert root.property("implicitHeight") == 48
    assert root.property("accessibleLabel") == ""


@pytest.mark.parametrize("width", [423, 340])
def test_a_long_job_keeps_its_model_and_gives_way_to_its_button(show, width):
    long = {"headline": "long title " * 20, "line": "long line " * 20}
    root = show(JOB | long | {"secondary": "Details"}, width)
    assert part(root, "Headline").property("truncated") is True
    assert part(root, "Line").property("truncated") is True
    assert part(root, "Model").property("truncated") is False
    for name in ("Timer", "Secondary"):
        item = part(root, name)
        assert item.property("width") >= item.property("implicitWidth")
        right = item.mapToItem(root, QPoint(0, 0)).x() + item.property("width")
        assert right <= width - 16 + 1
    assert right == pytest.approx(width - 16, abs=1)


def test_two_wide_letters_fit_in_the_seal(show):
    seal = part(show(JOB | {"seal": "WM"}), "Seal")
    letters = seal.childItems()[-1]
    assert letters.property("text") == "WM" and letters.property("font").pixelSize() == 12
    assert letters.property("implicitWidth") <= seal.width() - 2


SARVAM = {"state": "ready", "headline": "#606 is ready to merge", "line": "Clearer headline"}


def tip(chip):
    """The text of the tooltip under the pointer; empty without one."""
    found = QQmlExpression(qmlContext(chip), chip, "ToolTip.visible ? ToolTip.text : ''")
    return found.evaluate()[0]


def point_at(chip):
    """It comes after 700 ms; here at once."""
    QQmlExpression(qmlContext(chip), chip, "ToolTip.delay = 0").evaluate()
    window = chip.window()
    QTest.mouseMove(window, QPoint(1, 1))
    QTest.mouseMove(window, chip.mapToScene(QPointF(20, 8)).toPoint())
    QTest.qWait(20)


@pytest.mark.parametrize("button", ["", "Review and merge"])
def test_a_model_of_another_engine_fits_at_the_default_window_size(show, button):
    root = show(SARVAM | {"model": "glm-5.3 (Sarvam Code)", "primary": button})
    chip = part(root, "Chip")
    assert part(root, "Model").property("truncated") is False
    point_at(chip)
    assert tip(chip) == ""


def test_a_model_name_that_is_still_too_long_has_it_in_full_in_its_tooltip(show):
    name = "claude-haiku-5-5-experimental (Sarvam Code)"
    root = show(SARVAM | {"model": name, "primary": "Review and merge"})
    chip = part(root, "Chip")
    assert part(root, "Model").property("truncated") is True
    assert tip(chip) == ""
    point_at(chip)
    assert tip(chip) == name
