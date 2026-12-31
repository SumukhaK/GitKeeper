"""A switch in Settings is coloured while it is on, and quiet while it is off."""

import pytest
from PySide6.QtCore import QMetaObject, QObject, QPointF
from PySide6.QtTest import QTest
from test_qml_accessibility import find_control, load_main_window, show_section


def track_colour(window, switch):
    """What is painted at the end of the track that the knob is not on."""
    QTest.qWait(300)  # The knob slides.
    track = switch.property("indicator")
    share = 0.2 if switch.property("checked") else 0.8
    at = track.mapToScene(QPointF(track.width() * share, track.height() / 2))
    return window.grabWindow().pixelColor(at.toPoint()).name()


@pytest.mark.parametrize(
    ("section", "name"),
    [
        ("notifications", "notify.windows"),
        ("notifications", "notify.limits"),
        ("diagnostics", "diagnosticsKeep"),
        ("general", "settingsTitleBarMotion"),
    ],
)
def test_the_track_is_coloured_only_while_the_switch_is_on(section, name, tmp_path, qtbot):
    _, engine, window, settings, _ = load_main_window()
    settings._store.path = tmp_path / "relay.sqlite3"
    window.setProperty("panelVisible", True)
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, section)
    # Diagnostics reads its numbers first, and then puts its switch back to the saved value.
    qtbot.waitUntil(lambda: settings.diagnostics_thread is None)
    switch = find_control(window, name)
    seen = {}
    for _ in range(2):
        for step in ("toggle", "toggled"):  # What a click does.
            QMetaObject.invokeMethod(switch, step)
        settings.changed.emit()  # An update of the page puts an unsaved switch back.
        seen[switch.property("checked")] = track_colour(window, switch)
    assert seen == {True: "#9dbb86", False: "#262624"}
    engine.deleteLater()
