"""CardSurface.qml: slate, light on its upper rim, and a glow on the card where Kitsune is."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import gitkeeper.ui
from tests.ui.test_kitsune_layer import advance
from tests.ui.test_qml_accessibility import find_control, load_main_window
from tests.ui.test_theme_tokens import contrast

SURFACE = Path(gitkeeper.ui.__file__).parent / "qml" / "CardSurface.qml"
CARDS = ("builderCard", "reviewerCard", "homeActivityPanel", "quotaPanel")


@pytest.fixture
def draw():
    application = QApplication.instance() or QApplication([])
    views = []

    def load(**properties):
        view = QQuickView()
        views.append(view)
        view.setInitialProperties({"motionEnabled": False, "width": 200, "height": 90} | properties)
        view.setColor(QColor("#0E0E0D"))
        view.setSource(QUrl.fromLocalFile(str(SURFACE)))
        assert not view.errors()
        view.show()
        application.processEvents()
        return view.grabWindow()

    yield load
    for view in views:
        view.close()


def test_the_rim_is_softer_than_a_line_and_lightest_at_the_top(draw):
    card = draw()
    face, top, side = (card.pixelColor(*at) for at in ((100, 45), (100, 0), (0, 45)))
    assert face.name() == "#1a1b1e"
    assert face.lightness() < side.lightness() < top.lightness()
    assert contrast(top, face) < 1.35


def test_a_colour_with_a_meaning_goes_all_the_way_round(draw):
    card = draw(edge=QColor("#2ED573"), edgeWidth=1, lit=True)
    for at in ((100, 0), (0, 45), (199, 45), (100, 89)):
        assert card.pixelColor(*at).name() == "#2ed573"


def test_the_glow_is_warm_faint_and_off_the_small_print(draw):
    dark, lit = draw(), draw(lit=True)
    warm = [lit.pixelColor(100, y).red() - dark.pixelColor(100, y).red() for y in range(90)]
    assert 0 < max(warm) <= 0.2 * (232 - 26)
    assert set(warm[46:80]) == {0}, "the glow ends above the first small print"
    # The titles and the notes beside them are the texts that lie in it.
    for text in ("#ECE7DC", "#A9A398"):
        assert contrast(QColor(text), lit.pixelColor(100, 11)) >= 4.5


@pytest.fixture
def home():
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    window.resize(1200, 760)
    layer = find_control(window, "kitsuneLayer")
    layer.setProperty("clockEnabled", False)
    application.processEvents()
    yield window, layer
    engine.deleteLater()


def lit_cards(window):
    return [name for name in CARDS if find_control(window, name).property("lit")]


def places(window):
    cards = [find_control(window, name) for name in CARDS]
    return [card.mapRectToScene(card.boundingRect()) for card in cards]


def go(layer, script):
    expression = QQmlExpression(qmlContext(layer), layer, script)
    expression.evaluate()
    assert not expression.hasError(), expression.error().toString()


@pytest.mark.parametrize(
    ("script", "card"),
    [
        ("startStroll(builderCard)", "builderCard"),
        ("startStroll(reviewerCard)", "reviewerCard"),
        ("card = null; activity = 'nap'", "homeActivityPanel"),
        ("card = null; activity = 'peek'", None),
    ],
)
def test_the_card_under_her_paws_glows(home, script, card):
    window, layer = home
    go(layer, script)
    assert lit_cards(window) == ([card] if card else [])


def test_a_card_glows_while_she_climbs_over_its_text(home):
    window, layer = home
    go(
        layer,
        "routeLines = snapshotLines(); card = null; activity = 'climb';"
        "routeStep = { lineId: 'homeActivityTitle', kind: 'step', duration: 440, x: 0, y: 0 }",
    )
    assert lit_cards(window) == ["homeActivityPanel"]


def test_the_glow_fades_from_card_to_card_and_moves_nothing(home):
    window, layer = home
    go(layer, "startStroll(builderCard)")
    before = places(window)
    reviewer = find_control(window, "reviewerCard")
    glow = reviewer.findChild(QObject, "cardGlow")
    for _ in range(200):  # she may have been there before
        if glow.opacity() == 0:
            break
        QTest.qWait(10)
    assert glow.opacity() == 0
    go(layer, "startStroll(reviewerCard)")
    assert glow.opacity() < 1, "it comes slowly"
    advance(layer, 40)
    assert places(window) == before


def test_the_reviewer_glows_when_it_needs_the_owner(home):
    window, layer = home
    go(layer, "startStroll(builderCard)")
    assert lit_cards(window) == ["builderCard"]
    find_control(window, "reviewerCard").setProperty("rows", [{}, {"state": "blocked"}])
    assert find_control(window, "homePage").property("needsOwner")
    assert "reviewerCard" in lit_cards(window)
