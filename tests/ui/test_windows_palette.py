"""The tooltip, the scroll bars and selected text look the same in Windows' light and dark mode.

Qt's Basic style reads its colours once, from a file, so each mode needs a process of its own.
"""

import json
import os
import subprocess
import sys

import pytest

MODES = {
    "light": dict(Mid="#bdbdbd", Dark="#353637", Highlight="#0078d4", ToolTipBase="#ffffff"),
    "dark": dict(Mid="#8a8a8a", Dark="#c9c9c9", Highlight="#4cc2ff", ToolTipBase="#2b2b2b"),
}
LINE, TEXT, SURFACE, ACCENT, ACCENT_INK = "#6a665e", "#ece7dc", "#161615", "#ff6b2c", "#100a07"


def colours_in_the_window():
    from PySide6.QtCore import QObject
    from PySide6.QtQml import QQmlExpression, qmlContext

    from tests.ui.test_qml_accessibility import find_control, load_main_window

    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    bars, selected = {}, {}

    def walk(item):
        if "ScrollBar" in item.metaObject().className():
            bar = item.property("contentItem").property("color").name()
            bars[item.parentItem().objectName()] = bar
        if item.property("selectionColor") and item.objectName():
            names = ("selectionColor", "selectedTextColor")
            selected[item.objectName()] = [item.property(name).name() for name in names]
        for child in item.childItems():
            walk(child)

    walk(window.contentItem())
    page = find_control(window, "homePage")

    def evaluate(text):
        return QQmlExpression(qmlContext(page), page, text).evaluate()[0]

    QQmlExpression(qmlContext(page), page, 'ToolTip.show("tokens")').evaluate()
    parts = ("background.color", "background.border.color", "contentItem.color")
    tip = [evaluate(f"ToolTip.toolTip.{part}").name() for part in parts]
    print(json.dumps(dict(bars=bars, selected=selected, tip=tip)))
    sys.stdout.flush()
    os._exit(0)  # Nothing here is worth an orderly end of Qt.


@pytest.mark.parametrize("mode", MODES)
def test_hovering_scrolling_and_selecting_keep_the_colours_of_gitkeeper(mode, tmp_path):
    palette = tmp_path / "palette.conf"
    lines = [f"Palette\\{role}={colour}" for role, colour in MODES[mode].items()]
    palette.write_text("\n".join(["[Basic]", *lines]), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-c", f"from {__name__} import *; colours_in_the_window()"],
        env=os.environ
        | {"QT_QUICK_CONTROLS_CONF": str(palette), "PYTHONPATH": os.pathsep.join(sys.path)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    seen = json.loads(done.stdout.splitlines()[-1])

    assert {"homePage", "quotaBody", "queueList", "settingsScroll"} <= set(seen["bars"])
    assert set(seen["bars"].values()) == {LINE}
    assert {"queueFilter", "homeRetryCommandInput", "setupOwnerInput"} <= set(seen["selected"])
    assert [c for c in seen["selected"].values() if c != [ACCENT, ACCENT_INK]] == []
    assert seen["tip"] == [SURFACE, LINE, TEXT]
