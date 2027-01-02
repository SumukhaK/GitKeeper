"""The Queue page and the run list in the smallest window, 720 by 500."""

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtQml import QQmlEngine
from PySide6.QtTest import QTest

from tests.ui.test_diagnostics_page import runs, window  # noqa: F401 - the fixtures
from tests.ui.test_qml_accessibility import find_control, find_visual_child
from tests.ui.test_queue_page import open_window  # noqa: F401 - the fixture
from tests.ui.test_queue_viewmodel import A, B, queue, task  # noqa: F401 - the fixture

C = "SumukhaK/another-repository"
COLUMNS = ("time", "kind", "task", "model", "result", "tokens", "cost")


def resize(shown, width, height=500):
    shown.resize(width, height)
    QTest.qWait(50)


def places(shown, *names):
    """Where each control is in the window."""
    items = [find_control(shown, name) for name in names]
    return [item.mapRectToScene(QRectF(0, 0, item.width(), item.height())) for item in items]


def test_the_repositories_are_beside_each_other_under_the_rest_of_the_bar(
    queue,  # noqa: F811
    open_window,  # noqa: F811
):
    queue.github.tasks[C] = [task(C, 5, 20)]
    shown = open_window(queue.make(repositories=(A, B, C)))
    chips = [f"queueChip{repository}" for repository in (A, B, C)]
    top = ("queueMode_mixed", "queueFilter", "queueArrange")

    resize(shown, 720)
    mode, filter_, arrange, *row = places(shown, *top, *chips)
    assert len({round(chip.y()) for chip in row}) == 1 and row[0].y() >= mode.bottom()
    assert arrange.right() == pytest.approx(700) and filter_.width() >= 150
    assert find_control(shown, "queueBar").height() <= 2 * 32 + 4

    resize(shown, 1280)
    assert {round(place.center().y()) for place in places(shown, *top, *chips)} == {
        round(places(shown, "queueArrange")[0].center().y())
    }


@pytest.mark.parametrize("language", ["en", "es", "fr", "de", "zh"])
def test_every_column_of_the_run_list_can_be_read(runs, language):  # noqa: F811
    page_texts = QQmlEngine.contextForObject(runs).contextProperty("i18n")
    for texts in (page_texts, runs.problems._translator):
        texts.set_language(language)
    resize(runs, 720)
    headings = [find_control(runs, f"runHeading_{name}") for name in COLUMNS]
    row = find_control(runs, "runRow0")
    cells = [find_visual_child(row, f"runCell_{name}") for name in COLUMNS]
    assert [text.property("text") for text in headings + cells if text.property("truncated")] == []
    assert headings[0].property("text") == page_texts.strings["runs.time"]
    assert headings[3].width() >= 110
    assert [h.x() for h in headings] == [c.x() for c in cells]


def test_a_wide_run_list_keeps_its_columns(runs):  # noqa: F811
    resize(runs, 900, 620)
    widths = [find_control(runs, f"runHeading_{name}").width() for name in COLUMNS]
    assert widths[:3] + widths[4:] == [150, 70, 60, 150, 70, 70]
