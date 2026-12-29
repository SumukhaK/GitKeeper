"""GitKeeper is always dark: no control on Home takes its colours from Windows' light mode."""

import pytest
from PySide6.QtCore import QObject, QPointF, QUrl
from PySide6.QtGui import QColor, QPalette
from PySide6.QtQml import QQmlComponent
from test_qml_accessibility import find_control, load_main_window
from test_settings_switches import track_colour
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


def test_the_autopilot_switch_has_the_colours_of_the_switches_in_settings(home):
    window, colour = home
    switch = find_control(window, "handscrollAutopilotSwitch")
    seen = {}
    for on in (True, False):
        switch.setProperty("checked", on)
        seen[on] = track_colour(window, switch)
    assert seen == {True: colour("matcha"), False: colour("s3")}


def test_the_retry_field_has_the_colours_of_the_other_fields(home):
    window, colour = home
    field = find_control(window, "homeRetryCommandInput")

    def pixel(x, y):
        return window.grabWindow().pixelColor(field.mapToScene(QPointF(x, y)).toPoint()).name()

    middle = field.height() / 2
    assert field.property("color").name() == colour("text")
    assert pixel(field.width() - 20, middle) == colour("inset")
    assert pixel(0, middle) == colour("hairlineSoft")
    field.forceActiveFocus()
    assert pixel(0, middle) == colour("accent")
