"""Keep the pictures of the screens that a pull request changed.

Runs in CI after ``tests/ui/test_screens.py`` drew the app twice: at the merge base and at
the PR's commit. A screen whose picture differs gets a folder with ``before.png``,
``after.png`` and ``design.png``, the picture it must look like. Judging the difference is
the reviewer's work, so a difference is never an error.

A model overlooks a wrong margin in a picture of the whole window. So a popup's measured
margins go into ``screens.json``, and ``closeup.png`` shows the popup, or the changed part
of a page, enlarged: before, after and, for a popup, design.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QPainter

DESIGNS = Path(__file__).resolve().parents[1] / "docs" / "design" / "final"
# A popup without a design of its own must look like this one, so its picture is the design.
CONFIRM_DIALOG = "ConfirmDialog"
AROUND = 16  # pixels of the window that a close-up shows around its subject
NEARBY = 64  # and how much more of a page, whose change can be one word
LINE = 4  # pixels between two pictures of a close-up
LONGEST = 1500  # A model gets a longer picture scaled down, and the detail is lost again.
_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def _picture(folder: Path, name: str) -> Path:
    return folder / f"{name}.png"


def _design(screen: dict, screens: list[dict], before: Path, after: Path) -> Path:
    if screen["design"] != CONFIRM_DIALOG:
        return DESIGNS / screen["design"]
    dialog = next(s["name"] for s in screens if f"{CONFIRM_DIALOG}.qml" in s["qml"])
    approved = _picture(before, dialog)
    return approved if approved.exists() else _picture(after, dialog)


def _popup(picture: Path) -> dict | None:
    """What the drawing measured: ``at`` and ``margins``; None for a page."""
    measured = picture.with_suffix(".popup.json")
    return json.loads(measured.read_text(encoding="utf-8")) if measured.exists() else None


def changed_part(old: QImage, new: QImage) -> QRect | None:
    """The smallest box around every pixel that differs; None when they can't be compared."""
    if old.isNull() or new.isNull() or old.size() != new.size():
        return None
    old, new = (image.convertToFormat(QImage.Format.Format_RGB32) for image in (old, new))
    found = QRect()
    length = old.width() * 4
    for y in range(old.height()):
        rows = [bytes(image.constScanLine(y)[:length]) for image in (old, new)]
        if rows[0] != rows[1]:
            bits = int.from_bytes(rows[0], "little") ^ int.from_bytes(rows[1], "little")
            first, last = ((bits & -bits).bit_length() - 1) // 32, (bits.bit_length() - 1) // 32
            found = found.united(QRect(first, y, last - first + 1, 1))
    return None if found.isNull() else found


def _close_up(parts: list[tuple[QImage, QRect]]) -> QImage:
    """The parts below each other, or beside each other when they are tall, enlarged."""
    edge = (-AROUND, -AROUND, AROUND, AROUND)
    crops = [image.copy(box.adjusted(*edge).intersected(image.rect())) for image, box in parts]
    wide = crops[0].width() > crops[0].height()
    across, along = [crop.width() for crop in crops], [crop.height() for crop in crops]
    lines = LINE * (len(crops) - 1)
    size = (max(across), sum(along) + lines) if wide else (sum(across) + lines, max(along))
    sheet = QImage(*size, QImage.Format.Format_RGB32)
    sheet.fill(Qt.GlobalColor.magenta)  # No part of the app: where one picture ends.
    painter, place = QPainter(sheet), 0
    for crop in crops:
        painter.drawImage(*((0, place) if wide else (place, 0)), crop)
        place += LINE + (crop.height() if wide else crop.width())
    painter.end()
    factor = min(2, LONGEST / max(size))
    smooth = Qt.TransformationMode.SmoothTransformation
    keep = Qt.AspectRatioMode.KeepAspectRatio
    return sheet.scaled(sheet.size() * factor, keep, smooth)


def _parts(old: Path, new: Path, design: Path) -> list[tuple[QImage, QRect]]:
    """What the close-up shows. Nothing when a page changed everywhere: its picture shows that."""
    if _popup(new):
        return [(QImage(str(p)), QRect(*at["at"])) for p in (old, new, design) if (at := _popup(p))]
    images = QImage(str(old)), QImage(str(new))
    box = changed_part(*images)
    if box is None or 2 * box.width() * box.height() > images[1].width() * images[1].height():
        return []
    room = box.adjusted(-NEARBY, -NEARBY, NEARBY, NEARBY)  # To see what it belongs to.
    return [(image, room) for image in images]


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
        design = _design(screen, screens, before, after)
        shutil.copyfile(design, folder / "design.png")
        if _popup(new):
            sides = {"before": _popup(old), "after": _popup(new), "design": _popup(design)}
            screen["popup"] = {side: found["margins"] for side, found in sides.items() if found}
        if parts := _parts(old, new, design):
            _close_up(parts).save(str(folder / "closeup.png"))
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
