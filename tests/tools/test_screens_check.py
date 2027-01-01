"""The Screens check keeps the changed pictures and runs without anything worth stealing."""

import json
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage

from tools.screens import DESIGNS, changed_part, main, pack

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "screens.yml"
ROWS = (
    {"name": "home", "qml": ["HomePage.qml"], "design": "home.png"},
    {"name": "merge", "qml": ["ConfirmDialog.qml"], "design": "ConfirmDialog"},
    {"name": "export", "qml": ["ExportDialog.qml"], "design": "ConfirmDialog"},
)


@pytest.fixture
def drawn(tmp_path):
    """Draws a folder of pictures: the text stands for what is on the screen."""

    def draw(side, rows=ROWS, **pictures):
        folder = tmp_path / side
        folder.mkdir()
        (folder / "screens.json").write_text(json.dumps(rows), encoding="utf-8")
        for name, text in pictures.items():
            (folder / f"{name}.png").write_text(text, encoding="utf-8")
        return folder

    return draw


def kept(out):
    return {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}


def test_only_changed_screens_are_kept_with_before_after_and_design(drawn, tmp_path):
    before = drawn("before", home="old", merge="m", export="e")
    after = drawn("after", home="new", merge="m", export="e")
    out = tmp_path / "out"

    assert pack(before, after, out) == ["home"]
    assert kept(out) == {
        "screens.json",
        "home/before.png",
        "home/after.png",
        "home/design.png",
    }
    assert (out / "home/before.png").read_text() == "old"
    assert (out / "home/after.png").read_text() == "new"
    assert (out / "home/design.png").read_bytes() == (DESIGNS / "home.png").read_bytes()
    assert json.loads((out / "screens.json").read_text()) == [ROWS[0]]


def test_a_popup_is_compared_with_the_merge_popup_as_it_was(drawn, tmp_path):
    before = drawn("before", home="h", merge="approved", export="old")
    after = drawn("after", home="h", merge="moved", export="new")
    out = tmp_path / "out"

    assert pack(before, after, out) == ["merge", "export"]
    assert (out / "export/design.png").read_text() == "approved"
    assert (out / "merge/design.png").read_text() == "approved"


@pytest.mark.parametrize("known", [True, False])
def test_a_new_screen_has_no_before_picture(drawn, tmp_path, known):
    before = drawn("before", home="h", merge="m") if known else tmp_path / "never-drawn"
    after = drawn("after", home="h", merge="m", export="new")
    out = tmp_path / "out"

    assert pack(before, after, out) == (["export"] if known else ["home", "merge", "export"])
    assert kept(out / "export") == {"after.png", "design.png"}
    assert (out / "export/design.png").read_text() == "m"


def test_the_summary_names_the_changed_screens(drawn, tmp_path, capsys):
    before = drawn("before", home="old", merge="m")
    after = drawn("after", home="new", merge="m", export="new")
    assert main([str(before), str(after), str(tmp_path / "out")]) == 0
    assert capsys.readouterr().out.splitlines()[2:] == ["- home", "- export (new)"]


def test_the_same_pictures_leave_nothing_to_upload(drawn, tmp_path, capsys):
    same = {"home": "h", "merge": "m", "export": "e"}
    sides = drawn("before", **same), drawn("after", **same)
    assert main([*map(str, sides), str(tmp_path / "out")]) == 0
    assert capsys.readouterr().out == "No picture changed\n"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("name", ["../home", "a/b", "", "Home", "x\n- y"])
def test_a_name_that_is_not_a_plain_word_is_refused(drawn, tmp_path, name):
    after = drawn("after", rows=({**ROWS[0], "name": name},))
    with pytest.raises(ValueError, match="not a screen name"):
        pack(tmp_path / "before", after, tmp_path / "out")


def test_the_workflow_has_no_secrets_and_keeps_its_name():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"^    name: Screens$", source, re.MULTILINE)
    assert "permissions:\n  contents: read\n\n" in source
    assert "persist-credentials: false" in source
    assert "secrets." not in source and "github.token" not in source
    assert re.search(r"^          name: gitkeeper-screens$", source, re.MULTILINE)


def test_values_from_the_pull_request_never_reach_a_shell_line():
    scripts = re.findall(r"run: (\|\n(?: {10,}.*\n)+|.+\n)", WORKFLOW.read_text(encoding="utf-8"))
    assert len(scripts) == 5
    assert not [script for script in scripts if "${{" in script]


def test_without_a_changed_screen_every_later_step_is_skipped():
    steps = WORKFLOW.read_text(encoding="utf-8").split("\n      - ")[1:]
    look = next(i for i, step in enumerate(steps) if "id: look" in step)
    assert len(steps[look + 1 :]) == 6
    assert all("if: steps.look.outputs.changed\n" in step for step in steps[look + 1 :])


def picture(path, *boxes):
    """A grey 400 x 300 window; each box is (x, y, width, height, colour)."""
    image = QImage(400, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("grey"))
    for x, y, width, height, colour in boxes:
        for column in range(x, x + width):
            for row in range(y, y + height):
                image.setPixelColor(column, row, QColor(colour))
    assert image.save(str(path))


def popup(folder, name, at, margins):
    picture(folder / f"{name}.png", (*at, "white"))
    about = {"at": at, "margins": margins}
    (folder / f"{name}.popup.json").write_text(json.dumps(about), encoding="utf-8")


def colours(image):
    return {
        image.pixelColor(x, y).name()
        for x in range(0, image.width(), 3)
        for y in range(0, image.height(), 3)
    }


def test_a_popup_gets_its_measured_margins_and_a_close_up(drawn, tmp_path):
    before, after, out = drawn("before"), drawn("after"), tmp_path / "out"
    popup(before, "merge", [100, 50, 200, 100], [24, 24, 24, 24])
    popup(after, "merge", [100, 50, 200, 100], [24, 24, 24, 24])
    popup(before, "export", [100, 60, 200, 80], [24, 24, 24, 24])
    popup(after, "export", [100, 72, 200, 56], [24, 24, 0, 0])
    (after / "screens.json").write_text(json.dumps(ROWS[1:]), encoding="utf-8")

    assert pack(before, after, out) == ["export"]
    assert json.loads((out / "screens.json").read_text())[0]["popup"] == {
        "before": [24, 24, 24, 24],
        "after": [24, 24, 0, 0],
        "design": [24, 24, 24, 24],
    }
    close_up = QImage(str(out / "export/closeup.png"))
    assert close_up.width() >= 400, "twice the size"
    assert close_up.height() >= 2 * (80 + 56 + 100), "before, after and design"
    assert max(close_up.width(), close_up.height()) <= 1500, "no model makes it smaller again"


def test_a_page_gets_a_close_up_of_what_changed(drawn, tmp_path):
    before, after, out = drawn("before", ROWS[:1]), drawn("after", ROWS[:1]), tmp_path / "out"
    picture(before / "home.png", (0, 0, 20, 20, "blue"))
    picture(after / "home.png", (0, 0, 20, 20, "blue"), (200, 150, 30, 10, "red"))

    assert pack(before, after, out) == ["home"]
    assert "popup" not in json.loads((out / "screens.json").read_text())[0]
    seen = colours(QImage(str(out / "home/closeup.png")))
    assert "#ff0000" in seen and "#0000ff" not in seen


def test_a_page_that_changed_everywhere_gets_no_close_up(drawn, tmp_path):
    before, after, out = drawn("before", ROWS[:1]), drawn("after", ROWS[:1]), tmp_path / "out"
    picture(before / "home.png")
    picture(after / "home.png", (0, 0, 400, 300, "red"))
    assert pack(before, after, out) == ["home"]
    assert not (out / "home/closeup.png").exists()


@pytest.mark.parametrize("box", [(0, 0, 1, 1), (399, 299, 1, 1), (37, 41, 120, 9)])
def test_the_changed_part_is_found_exactly(tmp_path, box):
    picture(tmp_path / "a.png")
    picture(tmp_path / "b.png", (*box, "red"))
    found = changed_part(QImage(str(tmp_path / "a.png")), QImage(str(tmp_path / "b.png")))
    assert found.getRect() == box
