"""KitsuneFrames.qml: steps she has shown once come from pictures after that."""

import os
import subprocess
import sys

import pytest
from PySide6.QtCore import QObject

from tests.ui.test_kitsune_layer import advance, show  # noqa: F401

# Pictures need Qt's hardware drawing, which its "null" backend offers without a graphics card.
# The backend holds for a whole process, so this part runs in one of its own.
SCRIPT = """
from PySide6.QtCore import Q_ARG, QMetaObject, QObject
from PySide6.QtTest import QTest
from tests.ui.test_qml_accessibility import load_main_window

application, engine, window, *_ = load_main_window()
window.findChild(QObject, "foxPetButton").click()
window.resize(1600, 900)  # Room for one stroll through all of this, also with Windows' wider texts.
window.show()
layer = window.findChild(QObject, "kitsuneLayer")
fox = layer.findChild(QObject, "homeKitsune")
book = layer.findChild(QObject, "kitsuneWalkBook")
layer.setProperty("clockEnabled", False)

def stroll():
    QMetaObject.invokeMethod(layer, "resetClimb")  # she may have picked a climb first
    layer.setProperty("activity", "")
    card = Q_ARG("QVariant", layer.property("builderCard"))
    assert QMetaObject.invokeMethod(layer, "startStroll", card)
    QTest.qWait(30)

def walk(steps):
    shown = []
    for _ in range(steps):
        layer.setProperty("now", layer.property("now") + 40)
        assert layer.property("activity") == "stroll"
        shown.append(book.property("showing"))
        assert fox.opacity() == (0 if shown[-1] else 1)
        QTest.qWait(30)
    return shown

def settled():  # a busy computer may miss a picture; the next round then makes up for it
    for _ in range(10):
        if layer.property("now") % 6000 > 4600:  # she would blink during this round
            layer.setProperty("now", 6000 * (layer.property("now") // 6000 + 1))
        stroll()
        if all(walk(21)):
            return True
    return False

layer.setProperty("now", 6000 * (layer.property("now") // 6000 + 1))
stroll()
walk(22)
assert settled(), "later rounds come from the pictures"
tied = [item for item in book.childItems() if item.property("sourceItem") == fox]
assert len(tied) <= 1, "a picture that stays tied to her makes the memory grow"
x = book.x()
assert fox.property("phase") == 0 and fox.x() == 0, "she is not worked out meanwhile"
assert walk(1) == [True] and book.x() != x, "but she walks on"
layer.setProperty("now", layer.property("now") // 6000 * 6000 + 5720)
assert fox.opacity() == 1 and fox.property("eyelid") < 1, "she blinks herself"
layer.setProperty("now", layer.property("now") // 6000 * 6000 + 6000)
layer.setProperty("tails", 4)
pages = [item for item in book.childItems() if item.property("kept") is not None]
old = [page for page in pages if not page.property("kept") and page.property("source").toString()]
assert len(pages) == 21 and not old, "her old tails don't stay in the pictures"
walk(1)
assert walk(20).count(True) <= 1, "new tails need new pictures"
walk(2)
assert settled()
layer.setProperty("tails", 5)
layer.setProperty("now", layer.property("now") + 40)
layer.setProperty("foxFacing", -layer.property("foxFacing"))
QTest.qWait(30)
assert not book.property("showing") and fox.opacity() == 1, "a turn in the same step: no picture"
walk(21)
assert settled(), "the next round makes up for it"
layer.setProperty("motionEnabled", False)
assert fox.opacity() == 1
print("all fine")
"""


def test_the_second_round_of_a_walk_comes_from_pictures():
    fast = {"QT_QPA_PLATFORM": "offscreen", "QSG_RENDER_LOOP": "basic"}
    fast |= {"QT_QUICK_BACKEND": "rhi", "QSG_RHI_BACKEND": "null"}
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        env={**os.environ, **fast, "PYTHONPATH": os.pathsep.join(sys.path)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0 and "all fine" in done.stdout, done.stderr[-2000:]


def test_without_hardware_drawing_she_is_always_drawn_herself(show):  # noqa: F811
    _, layer = show(0.1)
    advance(layer, 2000)
    fox = layer.findChild(QObject, "homeKitsune")
    assert fox.opacity() == 1 and fox.x() == pytest.approx(layer.property("foxX"))


def test_she_blinks_and_flicks_an_ear_by_her_own_clock(show):  # noqa: F811
    _, layer = show(0.1)
    fox = layer.findChild(QObject, "homeKitsune")
    seen = {}
    for now in (5600, 5690, 5760, 5820, 6000):
        layer.setProperty("now", now)
        seen[now] = (round(fox.property("eyelid"), 2), round(fox.property("earAngle")))
    assert seen == {
        5600: (1, 0),
        5690: (0.08, -12),
        5760: (0.58, -16),
        5820: (1, -14),
        6000: (1, 0),
    }
    for name in (
        "kitsuneBlink",
        "kitsuneEarFlick",
    ):  # an animation would redraw the window 60 times a second
        assert fox.findChild(QObject, name).property("running") is False
