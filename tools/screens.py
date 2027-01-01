"""Keep the pictures of the screens that a pull request changed.

Runs in CI after ``tests/ui/test_screens.py`` drew the app twice: at the merge base and at
the PR's commit. A screen whose picture differs gets a folder with ``before.png``,
``after.png`` and ``design.png``, the picture it must look like. Judging the difference is
the reviewer's work, so a difference is never an error. Standard library only.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

DESIGNS = Path(__file__).resolve().parents[1] / "docs" / "design" / "final"
# A popup without a design of its own must look like this one, so its picture is the design.
CONFIRM_DIALOG = "ConfirmDialog"
_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def _picture(folder: Path, name: str) -> Path:
    return folder / f"{name}.png"


def _design(screen: dict, screens: list[dict], before: Path, after: Path) -> Path:
    if screen["design"] != CONFIRM_DIALOG:
        return DESIGNS / screen["design"]
    dialog = next(s["name"] for s in screens if f"{CONFIRM_DIALOG}.qml" in s["qml"])
    approved = _picture(before, dialog)
    return approved if approved.exists() else _picture(after, dialog)


def pack(before: Path, after: Path, out: Path) -> list[str]:
    """Copy each changed screen to ``out`` and return their names. No change, no folder."""
    screens = json.loads((after / "screens.json").read_text(encoding="utf-8"))
    changed = []
    for screen in screens:
        name = screen["name"]
        if not _NAME.fullmatch(name):
            raise ValueError(f"not a screen name: {name!r}")
        old, new = _picture(before, name), _picture(after, name)
        if old.exists() and old.read_bytes() == new.read_bytes():
            continue
        changed.append(screen)
        folder = out / name
        folder.mkdir(parents=True)
        if old.exists():
            shutil.copyfile(old, folder / "before.png")
        shutil.copyfile(new, folder / "after.png")
        shutil.copyfile(_design(screen, screens, before, after), folder / "design.png")
    if changed:
        (out / "screens.json").write_text(json.dumps(changed, indent=2), encoding="utf-8")
    return [screen["name"] for screen in changed]


def main(argv: list[str]) -> int:
    before, after, out = map(Path, argv)
    names = pack(before, after, out)
    if not names:
        print("No picture changed")
        return 0
    print(f"{len(names)} changed, pictures in the artifact `gitkeeper-screens`:\n")
    for name in names:
        new = "" if (out / name / "before.png").exists() else " (new)"
        print(f"- {name}{new}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
