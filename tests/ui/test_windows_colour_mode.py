"""GitKeeper is always dark: no control on Home takes its colours from Windows' light mode."""

import pytest
from PySide6.QtCore import QObject, QPointF, QUrl
from PySide6.QtGui import QColor, QPalette
from PySide6.QtQml import QQmlComponent
from test_qml_accessibility import find_control, load_main_window
from test_theme_tokens import THEME


@pytest.fixture(params=["#ffffff", "#000000"], ids=["light", "dark"])
def home(application, request):
    """Home with the sign-in help open, while Windows gives every control this colour."""
    before = application.palette()
    palette = QPalette()
    for role in ("Window", "Base", "Text", "Dark", "Mid", "Midlight", "Highlight"):
        palette.setColor(QPalette.ColorRole[role], QColor(request.param))
    application.setPalette(palette)
    _, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    window._home_view_model._auth_check = lambda: "missing"
    window._home_view_model.checkAuth()
    window._home_view_model.checkAuth()
    application.processEvents()
    component = QQmlComponent(engine, QUrl.fromLocalFile(THEME))
    theme = component.create()
    yield window, lambda name: theme.property(name).name()
    engine.deleteLater()
    application.setPalette(before)


def pixel(window, item, x, y):
    return window.grabWindow().pixelColor(item.mapToScene(QPointF(x, y)).toPoint()).name()


def test_the_autopilot_switch_has_the_colours_of_the_switches_in_settings(home, qtbot):
    window, colour = home
    switch = find_control(window, "handscrollAutopilotSwitch")
    track = switch.property("indicator")

    def painted(share, name):
        assert pixel(window, track, track.width() * share, track.height() / 2) == colour(name)

    # The end of the track that the knob has left, once it has slid away.
    switch.setProperty("checked", True)
    qtbot.waitUntil(lambda: painted(0.2, "matcha"), timeout=5000)
    switch.setProperty("checked", False)
    qtbot.waitUntil(lambda: painted(0.8, "s3"), timeout=5000)


def test_the_retry_field_has_the_colours_of_the_other_fields(home):
    window, colour = home
    field = find_control(window, "homeRetryCommandInput")
    middle = field.height() / 2
    assert field.property("color").name() == colour("text")
    assert pixel(window, field, field.width() - 20, middle) == colour("inset")
    assert pixel(window, field, 0, middle) == colour("hairlineSoft")
    field.forceActiveFocus()
    assert pixel(window, field, 0, middle) == colour("accent")
