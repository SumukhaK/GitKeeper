"""The Screens check keeps the changed pictures and runs without anything worth stealing."""

import json
import re
from pathlib import Path

import pytest

from tools.screens import DESIGNS, main, pack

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
