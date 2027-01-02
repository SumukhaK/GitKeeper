import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from unittest.mock import Mock

import pytest
from PySide6.QtCore import (
    Q_ARG,
    QCoreApplication,
    QEvent,
    QMetaObject,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSizeF,
    Qt,
    QUrl,
    qInstallMessageHandler,
)
from PySide6.QtGui import QAccessible, QColor, QFont, QFontMetricsF, QGuiApplication, QWheelEvent
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.checks import CheckConclusion
from gitkeeper.queue.errors import GitHubUnavailable, MergeRefused
from gitkeeper.relay import live_steps
from gitkeeper.relay.config import EXAMPLE, load_config
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import ModelTotals, RelayStore
from gitkeeper.relay.tasks import NextTask
from gitkeeper.relay.usage import Meter, UsageSnapshot
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel
from gitkeeper.ui.viewmodels.settings import SettingsViewModel, SetupViewModel
from tests.ui.test_home_viewmodel import FakeStore as HomeFakeStore
from tests.ui.test_home_viewmodel import UsageStore
from tests.ui.test_home_viewmodel import record as home_record
from tests.ui.test_reviews_viewmodel import APPROVE, CHANGES, HEAD, REPO, Check, Checks
from tests.ui.test_reviews_viewmodel import make as make_reviews
from tests.ui.test_settings_viewmodel import (
    GO_DEEP,
    GO_GLM,
    GO_KIMI,
    FakeStore,
    failing_run,
    fake_run,
    load_catalog,
    make_config,
)


def find_visual_child(root, object_name):
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        match = find_visual_child(child, object_name)
        if match is not None:
            return match
    return None


def connection_status():
    return {"github": "signed in", "account": "", "opencode": "signed in", "error": ""}


def load_main_window(
    review_phase=Phase.done,
    reviews_available=True,
    review_worker_prompt=None,
    autopilot=False,
    settings_config=None,
    catalog_error="",
    catalog_calls=None,
    connection_check=None,
    home_connection_check=None,
    setup_view_model=None,
    translator=None,
    home_store=None,
    quota_provider=None,
    quota_ladders=((), ()),
    settings_updates=None,
    home_next_task=None,
    problems=None,
    queue_view_model=None,
    notifier=None,
):
    application = QApplication.instance() or QApplication([])
    config = settings_config or make_config(enabled=True)
    if catalog_error:
        run = failing_run(catalog_error, calls=catalog_calls)
    else:
        run = fake_run(calls=catalog_calls)
    settings_view_model = SettingsViewModel(
        FakeStore(),
        config,
        run=run,
        connection_check=connection_check or connection_status,
        connections_async=False,
        updates=settings_updates,
    )
    load_catalog(settings_view_model)
    home_view_model = HomeViewModel(
        home_store,
        auth_check=lambda: "",
        connection_check=home_connection_check,
        quota_provider=quota_provider,
        ladders=lambda _store: quota_ladders,
        quota_async=False,
        next_task=home_next_task,
        next_task_async=home_next_task is None,
    )
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    context.setContextProperty("appHomeViewModel", home_view_model)
    context.setContextProperty("appSetupViewModel", setup_view_model)
    context.setContextProperty("appProblemsViewModel", problems)
    context.setContextProperty("appQueueViewModel", queue_view_model)
    context.setContextProperty("appNotifier", notifier)
    translator = translator or Translator()
    translator.setParent(engine)
    context.setContextProperty("i18n", translator)
    reviews_view_model = None
    if reviews_available:
        _, reviews_view_model = make_reviews(
            review_phase,
            worker_prompt=review_worker_prompt,
            autopilot=autopilot,
            translator=translator,
        )
        reviews_view_model.refresh()
        context.setContextProperty("appReviewsViewModel", reviews_view_model)
    qml_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "src",
        "gitkeeper",
        "ui",
        "qml",
        "Main.qml",
    )
    warnings = []
    engine.warnings.connect(
        lambda messages: warnings.extend(message.toString() for message in messages)
    )
    engine.load(QUrl.fromLocalFile(os.path.abspath(qml_path)))
    assert engine.rootObjects(), f"QML window did not load from {qml_path}"
    assert not any("TypeError" in message for message in warnings), warnings
    window = engine.rootObjects()[0]
    window._home_view_model = home_view_model
    window._reviews_view_model = reviews_view_model
    window.show()
    application.processEvents()
    return (
        application,
        engine,
        window,
        settings_view_model,
        reviews_view_model,
    )


@pytest.fixture
def open_home():
    engines = []

    def open_window(width=1200, long_headline=False):
        application, engine, window, settings, _ = load_main_window(home_store=HomeFakeStore())
        engines.append(engine)
        window.findChild(QObject, "foxPetButton").click()
        window.resize(width, 760)
        if long_headline:
            home = window._home_view_model
            home._state = "error"
            home._stage = "A long headline about a pull request that needs your attention" * 20
            home.tick()
        application.processEvents()
        QTest.qWait(20)
        return application, window, settings

    yield open_window
    for engine in engines:
        engine.deleteLater()
    QApplication.processEvents()


def layer_in(window):
    layer = find_control(window, "kitsuneLayer")
    assert layer is not None
    return layer


def obstacles_in(window):
    page = find_control(window, "homePage")
    for item in visual_children(page):
        name = item.objectName()
        if not item.isVisible() or item.property("opacity") == 0:
            continue
        if item.property("text") or name.endswith(("Dot", "Ring")) or item.inherits("QQuickButton"):
            point = item.mapToItem(page, QPointF(0, 0))
            width = item.width()
            if (
                item.property("text")
                and not item.inherits("QQuickButton")
                and item.property("contentWidth") is not None
            ):
                width = min(width, item.property("contentWidth"))
            yield name, QRectF(point, QSizeF(width, item.height()))


def assert_clear(window):
    page = find_control(window, "homePage")
    layer = layer_in(window)
    body = layer.mapRectToItem(page, layer.property("bodyBox"))
    tail = layer.mapRectToItem(page, layer.property("tailBox"))
    assert body.isValid()
    for name, obstacle in obstacles_in(window):
        assert not body.intersects(obstacle), f"body overlaps {name}"
        if tail.isValid():
            assert not tail.intersects(obstacle), f"tail overlaps {name}"


def assert_on_card(window, card_name):
    page = find_control(window, "homePage")
    layer = layer_in(window)
    card = find_control(window, card_name)
    body = layer.mapRectToItem(page, layer.property("bodyBox"))
    edge = card.mapRectToItem(page, card.boundingRect())
    assert body.bottom() == pytest.approx(edge.top(), abs=1)


def force_activity(window, activity, card_name="builderCard"):
    layer = layer_in(window)
    layer.setProperty("clockEnabled", False)
    layer.setProperty("card", find_control(window, card_name))
    layer.setProperty("activity", "perch" if activity == "stroll" else "stroll")
    method = "startStroll" if activity == "stroll" else "startPerch"
    arguments = [Q_ARG("QVariant", None)]
    if activity == "perch":
        arguments.append(Q_ARG("QVariant", False))
    assert QMetaObject.invokeMethod(layer, method, *arguments)
    QApplication.processEvents()
    return layer


def advance(layer, milliseconds):
    for elapsed in range(0, milliseconds, 50):
        layer.setProperty("now", layer.property("now") + min(50, milliseconds - elapsed))
    QApplication.processEvents()


def test_home_uses_the_layer_on_both_cards_and_keeps_the_headline_layout(open_home):
    _, window, _ = open_home()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")
    stage = find_control(window, "homeStatusStage")
    plate = find_control(window, "homeStatusPlate")
    content = find_control(window, "homeStatusContent")
    mark = find_control(window, "homeStatusDot").parentItem()
    headline = find_control(window, "homeStatus")

    assert layer.property("builderCard").objectName() == "builderCard"
    assert layer.property("reviewerCard").objectName() == "reviewerCard"
    assert fox.parentItem().objectName() == "kitsuneLayer"
    assert find_control(window, "homeKitsuneRoam") is None
    assert all(stage.property(name) is None for name in ("roaming", "foxMin", "foxMax"))
    assert (plate.x(), content.x(), content.x() - plate.x()) == (100, 108, 8)
    assert plate.width() == min(stage.width() - plate.x(), headline.width() + 36)
    assert abs(content.y() + content.height() / 2 - stage.height() / 2) <= 1
    assert (mark.width(), mark.height()) == (12, 12)
    font = headline.property("font")
    assert (font.pixelSize(), font.weight()) == (20, 600)


@pytest.mark.parametrize("width", [720, 1200, 1600])
@pytest.mark.parametrize("long_headline", [False, True])
def test_strolls_and_perches_clear_of_home_text_at_every_width(open_home, width, long_headline):
    _, window, _ = open_home(width, long_headline)
    builder = find_control(window, "builderCard")
    reviewer = find_control(window, "reviewerCard")
    if width == 720:
        assert builder.y() + builder.height() <= reviewer.y()

    for card_name in ("builderCard", "reviewerCard"):
        layer = force_activity(window, "stroll", card_name)
        if layer.property("activity") == "stroll":
            assert find_control(window, "homeKitsune").property("pose") == "walk"
            assert_on_card(window, layer.property("card").objectName())
        for _ in range(10):
            advance(layer, 50)
            assert_clear(window)

        layer = force_activity(window, "perch", card_name)
        if layer.property("activity") == "perch":
            assert find_control(window, "homeKitsune").property("pose") == "perch"
            assert_on_card(window, layer.property("card").objectName())
        assert_clear(window)


def test_each_card_has_a_tail_clear_perch_with_a_short_headline(open_home):
    _, window, _ = open_home()
    home = window._home_view_model
    home._state = "paused"
    home.tick()
    QTest.qWait(20)

    for card_name in ("builderCard", "reviewerCard"):
        layer = force_activity(window, "perch", card_name)
        assert layer.property("activity") in ("perch", "yawn")
        assert layer.property("card").objectName() == card_name
        assert_on_card(window, card_name)
        assert_clear(window)


@pytest.mark.parametrize("width", [720, 1200])
def test_motion_off_sits_still_in_a_free_place(open_home, width):
    _, window, settings = open_home(width, long_headline=True)
    home = window._home_view_model
    for card in (*home._builders_rows, *home._reviewer_rows):
        card["headline"] = "A long card headline that leaves no free edge" * 20
        card["line"] = "A long card line that leaves no free edge for the hanging tail" * 20
    home.changed.emit()
    QTest.qWait(20)
    settings.set_motion_preference("reduced")
    QApplication.processEvents()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")

    assert layer.property("activity") == "rest"
    assert layer.property("card") is None
    assert layer.property("canAnimate") is False
    assert fox.property("pose") == "sit"
    assert fox.property("animating") is False
    assert fox.findChild(QObject, "kitsuneBlink").property("running") is False
    assert fox.findChild(QObject, "kitsuneEarFlick").property("running") is False
    assert_clear(window)
    page = find_control(window, "homePage")
    rest_box = layer.mapRectToItem(page, layer.property("bodyBox"))
    assert rest_box.left() >= 0, rest_box
    assert rest_box.right() <= page.width(), rest_box
    position = layer.property("foxX"), layer.property("foxY")
    advance(layer, 500)
    assert position == (layer.property("foxX"), layer.property("foxY"))


def test_kitsune_is_decoration_and_clicks_reach_the_home_action(open_home):
    _, window, _ = open_home()
    layer = layer_in(window)
    fox = find_control(window, "homeKitsune")
    button = find_control(window, "homeAction")
    assert QAccessible.queryAccessibleInterface(layer).childCount() == 0
    assert not any(
        item.metaObject().className() == "QQuickMouseArea" for item in layer.findChildren(QObject)
    )
    assert layer.property("activeFocusOnTab") is False
    assert fox.property("activeFocusOnTab") is False

    point = button.mapToItem(layer, QPointF(0, 0))
    layer.setProperty("foxX", point.x())
    layer.setProperty("foxY", point.y())
    QApplication.processEvents()
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, pos=center)
    assert clicked == [True]


@pytest.mark.parametrize(
    ("state", "auth", "text", "tone", "slot"),
    [
        ("working", "signed_in", "Stop", "secondary", "stop"),
        ("paused", "signed_in", "Start", "primary", "start"),
        ("auth_needed", "signed_out", "Sign in", "primary", "checkAuth"),
    ],
)
def test_the_status_line_has_exactly_one_button(state, auth, text, tone, slot):
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    home._state, home._auth = state, auth
    home.tick()
    application.processEvents()

    line = find_control(window, "homeStatusStage").parentItem()
    buttons = [i for i in visual_children(line) if i.inherits("QQuickButton") and i.isVisible()]
    assert [(b.property("text"), b.property("tone")) for b in buttons] == [(text, tone)]
    assert buttons[0].property("slotName") == slot
    font = find_control(window, "homeStatus").property("font")
    assert (font.pixelSize(), font.weight()) == (20, 600)
    engine.deleteLater()


def test_no_text_on_home_is_smaller_than_12_px():
    application, engine, window, *_ = open_home_quota(home_store=UsageStore())
    home = window._home_view_model
    home._auth_failures = 2
    home._status_map = {"account": "Octo-Dev"}
    home._builder_card = home._builder_card | MERGE_CARD
    home.append("INFO", "Autopilot off.")
    application.processEvents()
    small = {
        (item.objectName(), item.property("text"), item.property("font").pixelSize())
        for item in visual_children(find_control(window, "handscrollPanel"))
        if item.isVisible() and item.property("text") and item.property("font").pixelSize() < 12
    }
    assert small == set()
    engine.deleteLater()


@pytest.mark.parametrize(
    ("cards", "state", "color", "filled"),
    [
        (("needsYou", "problem"), "working", "#ec7b70", True),
        (("none", "needsYou"), "working", "#e4633f", True),
        (("ready", "problem"), "working", "#ec7b70", True),
        (("needsYou", "ready"), "working", "#e4633f", True),
        (("none", "ready"), "working", "#2ed573", True),
        (("none", "none"), "auth_needed", "#ec7b70", True),
        (("none", "none"), "paused", "#6a665e", False),
    ],
)
def test_the_status_mark_takes_the_most_urgent_colour(cards, state, color, filled):
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    home._state = state
    home._builders_rows, home._reviewer_rows = ([{}, {"edge": edge}] for edge in cards)
    home.changed.emit()
    mark = find_control(window, "homeStatusDot").parentItem()
    assert mark.property("tint").name() == color
    assert mark.property("filled") is filled
    engine.deleteLater()


def test_the_status_mark_spins_while_a_model_works_and_stands_still_on_request():
    application, engine, window, settings, _ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    parts = [find_control(window, f"homeStatus{part}") for part in ("Dot", "Ring", "Spin")]
    dot, ring = parts[:2]
    spin = window.findChild(QObject, "homeStatusSpin")
    assert (dot.width(), dot.isVisible(), ring.isVisible()) == (12, True, False)

    home = window._home_view_model
    home._builders_rows = [home._builders_rows[0], {"edge": "working"}]
    home.changed.emit()
    assert (dot.isVisible(), ring.isVisible(), spin.property("running")) == (False, True, True)
    settings.set_motion_preference("reduced")
    assert (ring.isVisible(), spin.property("running")) == (True, False)
    engine.deleteLater()


def next_task_card_task(number=306, state="ready", blocked_by=(), prompt_available=True):
    return NextTask(
        repository="SumukhaK/Setu-mobile",
        number=number,
        title="AT-07 · Connected desktops",
        body="Body",
        url=f"https://github.com/SumukhaK/Setu-mobile/issues/{number}",
        state=state,
        blocked_by=blocked_by,
        branch="feature/AT-07-connected-desktops",
        prompt="# prompt",
        prompt_available=prompt_available,
    )


def show_next_task(window, task=None, error=""):
    home = window._home_view_model
    home._next_task_value, home._next_task_error = task, error
    home.tick()
    if not window.property("panelVisible"):
        window.findChild(QObject, "foxPetButton").click()
    QApplication.processEvents()


def card_part(window, card, part):
    return find_visual_child(find_control(window, card), f"roleCard{part}")


def press(window, card, part):
    button = card_part(window, card, part)
    assert button.property("visible") is True
    QMetaObject.invokeMethod(button, "clicked")
    QApplication.processEvents()


def test_the_builder_card_shows_the_next_task_on_startup():
    task = NextTask(
        "SumukhaK/Setu-mobile",
        306,
        "AT-07 · Connected desktops",
        "Body",
        "https://github.com/SumukhaK/Setu-mobile/issues/306",
        "ready",
        (),
        "feature/AT-07-connected-desktops",
        "# prompt",
        True,
    )
    application, engine, window, *_ = load_main_window(home_next_task=lambda: task)
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    headline = card_part(window, "builderCard", "Headline").property("text")
    assert headline == "Next up #306 · AT-07 · Connected desktops"
    engine.deleteLater()


def test_the_builder_card_follows_a_build():
    application, engine, window, *_ = load_main_window()
    home = window._home_view_model
    home._state = "working"
    show_next_task(window, next_task_card_task())
    start = card_part(window, "builderCard", "Start")
    line = card_part(window, "builderCard", "Line")
    for state, text, startable in (
        ("starting", "Builder is running.", False),
        ("stopped", "On branch feature/AT-07-connected-desktops", True),
    ):
        home._builder_state = state
        home.tick()
        application.processEvents()
        assert (line.property("text"), start.property("visible")) == (text, startable)
    engine.deleteLater()


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        ("authenticating", "Waiting for sign-in"),
        ("auth_needed", "Sign in to build"),
        ("paused", "Autopilot is off. Turn it on to build."),
    ],
)
def test_the_builder_card_shows_what_start_waits_for(state, reason):
    application, engine, window, *_ = load_main_window()
    window._home_view_model._state = state
    show_next_task(window, next_task_card_task())
    assert card_part(window, "builderCard", "Start").property("visible") is False
    assert card_part(window, "builderCard", "Line").property("text") == reason
    engine.deleteLater()


@pytest.mark.parametrize(
    ("task", "error", "headline"),
    [
        (
            dict(state="blocked", blocked_by=(300, 305)),
            "",
            "Waiting on #300 · every task is blocked",
        ),
        (None, "", "Nothing to build"),
        (None, "GitHub is unavailable.", "GitHub is unavailable."),
    ],
)
def test_the_builder_card_offers_no_build_without_a_ready_task(task, error, headline):
    application, engine, window, *_ = load_main_window()
    window._home_view_model._state = "working"
    show_next_task(window, next_task_card_task(**task) if task else None, error)
    assert card_part(window, "builderCard", "Headline").property("text") == headline
    assert card_part(window, "builderCard", "Start").property("visible") is False
    engine.deleteLater()


def test_home_checks_the_next_task_again_only_while_active_and_not_building():
    application, engine, window, *_ = load_main_window()
    home, timer = window._home_view_model, window.findChild(QObject, "nextTaskTimer")
    assert timer.property("running") is False
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    assert timer.property("running") is True

    home._next_task_value = next_task_card_task(306)
    for builder_state, running in (("starting", False), ("running", False), ("failed", True)):
        home._builder_state = builder_state
        home.changed.emit()
        application.processEvents()
        assert timer.property("running") is running

    window.findChild(QObject, "reviewsTabButton").click()
    application.processEvents()
    assert timer.property("running") is False
    engine.deleteLater()


def test_a_refresh_behind_the_start_dialog_never_swaps_the_task():
    started = []
    application, engine, window, *_ = load_main_window(quota_ladders=(("review",), ("worker-x",)))
    home = window._home_view_model
    home._state = "working"
    show_next_task(window, next_task_card_task(306))
    application.processEvents()
    find_control(window, "nextTaskDialog").startRequested.connect(
        lambda repository, number: started.append(number)
    )
    press(window, "builderCard", "Start")

    show_next_task(window, next_task_card_task(307))
    application.processEvents()
    assert find_control(window, "nextTaskDialogTitle").property("text") == "Build Setu-mobile #306?"
    click(window, "nextTaskDialogStart")
    assert started == [306]
    engine.deleteLater()


def test_next_task_start_requires_confirmation():
    application, engine, window, *_ = load_main_window(quota_ladders=(("review",), ("worker-x",)))
    window._home_view_model._state = "working"
    show_next_task(window, next_task_card_task())
    application.processEvents()
    dialog = find_control(window, "nextTaskDialog")

    press(window, "builderCard", "Start")
    assert dialog.property("visible") is True
    assert find_control(window, "nextTaskDialogModel").property("text") == "worker-x"
    click(window, "nextTaskDialogCancel")
    assert dialog.property("visible") is False

    press(window, "builderCard", "Start")
    click(window, "nextTaskDialogStart")
    assert dialog.property("visible") is False
    engine.deleteLater()


def test_the_builder_dialog_is_a_plain_sheet_with_four_facts():
    ladders = (("review",), ("x/hy4", "x/qwen3.7-plus"))
    application, engine, window, *_ = load_main_window(quota_ladders=ladders)
    window._home_view_model._state = "working"
    show_next_task(window, next_task_card_task())
    press(window, "builderCard", "Start")
    shown = {
        name: find_control(window, f"nextTaskDialog{name}").property("text")
        for name in ("Seal", "Title", "Task", "Model", "Branch", "Result", "Cancel", "Start")
    }
    assert shown == {
        "Seal": "建",
        "Title": "Build Setu-mobile #306?",
        "Task": "AT-07 · Connected desktops",
        "Model": "hy4, then qwen3.7-plus",
        "Branch": "feature/AT-07-connected-desktops",
        "Result": "One PR. It never merges by itself.",
        "Cancel": "Cancel",
        "Start": "Start builder",
    }
    sheet = find_control(window, "nextTaskDialogSheet")
    assert (sheet.property("color").name(), sheet.property("radius")) == ("#1e1e1c", 14)
    engine.deleteLater()


def test_the_builder_dialog_starts_on_cancel_and_esc_returns_to_the_opener():
    application, engine, window, *_ = load_main_window(quota_ladders=(("review",), ("worker-x",)))
    window.findChild(QObject, "foxPetButton").click()
    window._home_view_model._state = "working"
    show_next_task(window, next_task_card_task())
    started = []
    dialog = find_control(window, "nextTaskDialog")
    dialog.startRequested.connect(lambda *task: started.append(task))
    opener = card_part(window, "builderCard", "Start")
    opener.forceActiveFocus()

    for key in (Qt.Key.Key_Escape, Qt.Key.Key_Space):
        QTest.keyClick(window, Qt.Key.Key_Space)
        QTest.qWait(200)
        assert window.activeFocusItem().objectName() == "nextTaskDialogCancel"
        QTest.keyClick(window, key)
        QTest.qWait(50)
        assert dialog.property("visible") is False
        assert window.activeFocusItem() == opener
        assert started == []
    engine.deleteLater()


def test_the_two_cards_share_a_row_and_stack_when_narrow():
    application, engine, window, *_ = load_main_window()
    show_next_task(window, next_task_card_task())
    builder, reviewer = (find_control(window, name) for name in ("builderCard", "reviewerCard"))
    for card, name in ((builder, "Builders, "), (reviewer, "Reviewer, ")):
        row = find_visual_child(card, "roleCardRow1")
        assert row.property("accessibleLabel").startswith(name)
    window.setWidth(1000)
    application.processEvents()
    assert builder.y() == reviewer.y()
    assert abs(builder.width() - reviewer.width()) <= 1
    assert abs(reviewer.x() - builder.x() - builder.width() - 14) <= 1

    window.setWidth(700)
    application.processEvents()
    assert builder.x() == reviewer.x() and builder.width() == reviewer.width()
    assert reviewer.y() == builder.y() + builder.height() + 14
    window.setHeight(740)
    QTest.qWait(50)
    page, activity = find_control(window, "homePage"), find_control(window, "homeActivity")
    assert activity.height() >= 44
    assert activity.mapToItem(page, QPointF(0, activity.height())).y() <= page.height()
    engine.deleteLater()


def test_the_reviewer_card_opens_its_pull_request_in_reviews():
    application, engine, window, *_ = load_main_window(
        home_store=HomeFakeStore([home_record(56, Phase.ready_to_merge)])
    )
    window.findChild(QObject, "foxPetButton").click()
    opened = []
    window._home_view_model.openReviews.connect(lambda *pr: opened.append(pr))
    press(window, "reviewerCard", "Primary")
    assert opened == [("repo", 56)]
    engine.deleteLater()


def test_each_button_acts_on_the_pull_request_of_its_own_row(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(PrRecord(REPO, 606, "a" * 40, Phase.ready_to_merge, 0, 0, None, None))
    store.put(PrRecord(REPO, 309, "b" * 40, Phase.blocked, 3, 0, None, "a_new_code"))
    now = datetime.now(timezone.utc)
    for number in (309, 606):
        values = dict(repository=REPO, number=number, at=now)
        store.record_problem("review", "stopped", "review.failing", "", f"of {number}", **values)
    problems = ProblemsViewModel(store, Translator(), logs=tmp_path / "logs")
    application, engine, window, *_ = load_main_window(home_store=store, problems=problems)
    window.findChild(QObject, "foxPetButton").click()
    home, opened = window._home_view_model, []
    home.openReviews.connect(lambda *pr: opened.append(pr))
    home.refreshStore()
    application.processEvents()
    card = find_control(window, "reviewerCard")
    rows = [find_visual_child(card, f"roleCardRow{n}") for n in (1, 2)]
    why = find_visual_child(rows[1], "roleCardSecondary")
    why.forceActiveFocus()
    for _ in range(3):  # Every second the rows get new maps.
        home.tick()
        application.processEvents()
        assert window.activeFocusItem() == why

    QMetaObject.invokeMethod(find_visual_child(rows[0], "roleCardPrimary"), "clicked")
    assert opened == [(REPO, 606)]
    QMetaObject.invokeMethod(why, "clicked")
    assert problems.current["detail"] == "of 309"
    engine.deleteLater()
    application.processEvents()
    store.close()


def test_a_fix_starts_and_ends_on_the_left_card_and_moves_nothing():
    record = home_record(56, Phase.changes_requested)
    application, engine, window, *_ = load_main_window(home_store=HomeFakeStore([record]))
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    home._state = "working"
    names = ("builderCard", "reviewerCard", "homeActivityPanel", "quotaPanel")

    def look():
        home.tick()
        QTest.qWait(20)
        fix = find_visual_child(find_control(window, "builderCard"), "roleCardRow2")
        items = [find_control(window, name) for name in names]
        rects = [item.mapRectToScene(item.boundingRect()) for item in items]
        assert [rect.height() for rect in rects[:2]] == [150, 150]
        return find_visual_child(fix, "roleCardHeadline").property("text"), rects

    waiting, before = look()
    live_steps.begin_run("reviewer", "fix", "opencode-go/hy4", "repo", 56, "A title")
    try:
        running, during = look()
    finally:
        live_steps.end("reviewer")
    assert running.startswith("Fixing #56") and not waiting.startswith("Fixing")
    assert before == during == look()[1]
    engine.deleteLater()


@pytest.fixture(params=["Reviews", "Home"])
def why(request, tmp_path):
    """The Why? button of a blocked pull request, on Reviews or on the Reviewer card."""
    store = RelayStore(tmp_path / "relay.sqlite3")
    store.put(PrRecord(REPO, 309, "a" * 40, Phase.blocked, 3, 0, None, "a_new_code"))
    problems = ProblemsViewModel(store, Translator(), logs=tmp_path / "logs")
    application, engine, window, _, reviews = load_main_window(home_store=store, problems=problems)
    window.findChild(QObject, "foxPetButton").click()

    def button():
        window._home_view_model.refreshStore()
        application.processEvents()
        if request.param == "Home":
            return card_part(window, "reviewerCard", "Secondary")
        reviews._store.list_active.return_value = store.list_active()
        reviews._store.problems.side_effect = store.problems
        reviews.refresh()
        window.findChild(QObject, "reviewsTabButton").click()
        QTest.qWait(50)
        return find_control(window, "reviewsWhy309Button")

    yield SimpleNamespace(button=button, store=store, problems=problems, window=window)
    engine.deleteLater()
    application.processEvents()
    store.close()


def test_why_opens_the_newest_problem_of_that_pull_request(why):
    now = datetime.now(timezone.utc)
    for number, detail in ((309, "older"), (309, "newer"), (310, "another pull request")):
        code = "ci.infra" if detail == "older" else "review.failing"
        values = dict(repository=REPO, number=number, at=now)
        why.store.record_problem("review", "stopped", code, "", detail, **values)
    button = why.button()
    assert button.property("text") == "Why?"
    name = QAccessible.queryAccessibleInterface(button).text(QAccessible.Text.Name)
    assert name == "Why is PR 309 blocked"

    QMetaObject.invokeMethod(button, "clicked")
    QApplication.processEvents()

    assert why.problems.current["detail"] == "newer"
    assert why.window.findChild(QObject, "problemSheet").property("opened")


def test_why_without_a_problem_opens_diagnostics(why):
    QMetaObject.invokeMethod(why.button(), "clicked")
    QApplication.processEvents()

    assert find_control(why.window, "diagnosticsPage").property("active")
    assert why.problems.current == {}


@pytest.mark.parametrize(
    ("phase", "card", "row"),
    [(Phase.review_needed, "reviewerCard", 1), (Phase.changes_requested, "builderCard", 2)],
)
def test_the_start_of_a_row_starts_gitkeeper(phase, card, row):
    store = HomeFakeStore([home_record(56, phase)])
    application, engine, window, *_ = load_main_window(home_store=store)
    home = window._home_view_model
    home.stop()
    window.findChild(QObject, "foxPetButton").click()
    found = find_visual_child(find_control(window, card), f"roleCardRow{row}")
    QMetaObject.invokeMethod(find_visual_child(found, "roleCardPrimary"), "clicked")
    assert home.state == "working"
    engine.deleteLater()


def test_settings_shows_the_current_version():
    application, engine, window, *_ = load_main_window(
        settings_updates=SimpleNamespace(mode="source", version="0.1.4")
    )
    window.findChild(QObject, "settingsTabButton").click()
    application.processEvents()

    status = find_control(window, "settingsUpdateStatus").property("text")
    assert status == "v0.1.4 · Not checked yet."
    engine.deleteLater()


def test_pet_opens_and_closes_handscroll_panel():
    application, engine, window, settings_view_model, *_ = load_main_window()
    fox_button = window.findChild(QObject, "foxPetButton")
    close_button = window.findChild(QObject, "handscrollCloseButton")

    assert fox_button is not None
    assert fox_button.property("accessibleLabel") == "Open the GitKeeper panel"
    assert fox_button.property("activeFocusOnTab") is True
    assert window.property("panelVisible") is False

    fox_button.click()
    assert window.property("panelVisible") is True

    close_button.click()
    assert window.property("panelVisible") is False
    application.processEvents()
    engine.deleteLater()


def test_pet_opens_handscroll_with_keyboard():
    application, engine, window, settings_view_model, *_ = load_main_window()

    window.requestActivate()
    QTest.keyClick(window, Qt.Key.Key_Tab)
    application.processEvents()
    assert window.activeFocusItem().objectName() == "foxPetButton"
    QTest.keyClick(window, Qt.Key.Key_Space)
    application.processEvents()

    assert window.property("panelVisible") is True
    engine.deleteLater()


def test_pet_keeps_its_own_space_in_the_home_layout():
    application, engine, window, _, _ = load_main_window()
    application.processEvents()
    fox = window.findChild(QQuickItem, "foxPetButton")
    assert (fox.width(), fox.height()) == (192, 192)
    fox_box = fox.mapRectToScene(fox.boundingRect())
    texts = [item for item in fox.parentItem().childItems() if item is not fox]
    assert texts
    for text in texts:
        assert not fox_box.intersects(text.mapRectToScene(text.boundingRect()))


def test_the_title_bar_is_one_calm_line():
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    account = find_control(window, "panelAccount")
    assert account.isVisible() is False
    home._status_map = {"account": "Octo-Dev"}
    home.changed.emit()
    application.processEvents()

    font = find_control(window, "panelBrandText").property("font")
    assert (font.pixelSize(), font.weight(), font.letterSpacing()) == (14, 600, 0)
    assert font.capitalization() == QFont.Capitalization.MixedCase
    assert (account.property("text"), account.isVisible()) == ("Octo-Dev", True)
    home._next_task_value = next_task_card_task()
    home._builder_state, home._state, home._auth = "running", "working", "signed_out"
    home.changed.emit()
    assert account.isVisible() is False, "nobody is signed in, also while a run ends"
    home._builder_state, home._auth = "idle", "signed_in"
    home.changed.emit()
    application.processEvents()
    names = ["foxLogoMark", "homeTabButton", "reviewsTabButton", "settingsTabButton"]
    items = [find_control(window, n) for n in [*names, "panelAccount", "handscrollAutopilotSwitch"]]
    boxes = [item.mapRectToScene(item.boundingRect()) for item in items]
    assert [box.left() for box in boxes] == sorted(box.left() for box in boxes)
    assert max(box.center().y() for box in boxes) - min(box.center().y() for box in boxes) <= 1
    engine.deleteLater()


@pytest.mark.parametrize("width", [720, 899, 900])
def test_the_title_bar_fits_in_every_language(width):
    translator = Translator()
    _, _, window, reviews = open_reviews(translator=translator)
    window._home_view_model._status_map = {"account": "a-login-name-of-25-letters"}
    window._home_view_model.changed.emit()
    reviews._items = [reviews.items[0] | {"owner": "you", "pr_number": n} for n in range(12)]
    reviews.changed.emit()
    window.resize(width, 700)
    close = find_control(window, "handscrollCloseButton")
    for language in range(5):
        translator.select_language(language)
        QTest.qWait(30)
        assert close.mapRectToScene(close.boundingRect()).right() <= width - 20
    assert find_control(window, "reviewsTabButton").property("badge") == "12"
    assert find_control(window, "panelAccount").isVisible() is (width >= 900)

    flexible = find_control(window, "panelAccount" if width >= 900 else "panelBrandText")
    window._home_view_model._status_map = {"account": "octo"}
    window._home_view_model.changed.emit()
    QTest.qWait(30)
    assert flexible.property("truncated") is False, "Chinese leaves room for the whole text"
    window._home_view_model._status_map = {"account": "a-login-name-of-25-letters"}
    window._home_view_model.changed.emit()
    QTest.qWait(30)

    # A wider font, or longer words: the text that can give way does, and Close stays inside.
    tab, before = find_control(window, "settingsTabButton"), flexible.width()
    while flexible.width() >= before:
        tab.setProperty("text", tab.property("text") + "n")
        QTest.qWait(10)
        assert close.mapRectToScene(close.boundingRect()).right() <= width - 20


def test_panel_header_carries_the_fox_logo_beside_the_wordmark():
    _, _, window, _ = open_reviews()

    mark = window.findChild(QQuickItem, "foxLogoMark")
    assert mark is not None, "the panel header has no fox mark"
    assert mark.property("visible") is True
    assert abs(mark.width() - mark.height()) <= 1, "the mark must stay square"
    assert 20 <= mark.width() <= 26, "the mark is sized for the 20 px header"

    brand = find_control(window, "panelBrandText")
    mark_box = mark.mapRectToScene(mark.boundingRect())
    brand_box = brand.mapRectToScene(brand.boundingRect())
    assert mark_box.right() <= brand_box.left(), "the mark overlaps the wordmark"
    offset = abs(mark_box.center().y() - brand_box.center().y())
    assert offset <= 4, "the mark is not on the wordmark's line"


@pytest.mark.parametrize("motion_preference", ["reduced", "disabled"])
def test_motion_preferences_keep_pet_and_controls_available(motion_preference):
    application, engine, window, settings_view_model, *_ = load_main_window()
    fox_button = window.findChild(QObject, "foxPetButton")

    assert window.setProperty("motionPreference", motion_preference)
    assert fox_button.property("visible") is True
    fox_button.click()
    application.processEvents()

    assert window.property("panelVisible") is True
    settings_button = window.findChild(QObject, "settingsTabButton")
    settings_button.click()
    show_section(window, "general")
    assert window.findChild(QObject, "settingsMotionPreference").property("visible") is True
    engine.deleteLater()


def visual_children(root):
    yield root
    for child in root.childItems():
        yield from visual_children(child)


def find_control(window, object_name):
    visual = find_visual_child(window.contentItem(), object_name)
    return visual if visual is not None else window.findChild(QObject, object_name)


def open_reviews(phase=Phase.review_needed, more=False, **kwargs):
    application, engine, window, _, reviews = load_main_window(review_phase=phase, **kwargs)
    window.findChild(QObject, "foxPetButton").click()
    window.findChild(QObject, "reviewsTabButton").click()
    QTest.qWait(10)
    application.processEvents()
    window._qml_engine = engine
    window._reviews_view_model = reviews
    if more:
        click(window, "reviewMore56Button")
    return application, engine, window, reviews


def chip(window, number=56):
    """The state of a row, in the words a screen reader says."""
    return find_control(window, f"reviewsItem{number}").property("accessibleLabel").split(", ")[1]


def click(window, object_name):
    QMetaObject.invokeMethod(find_control(window, object_name), "clicked")
    application = QApplication.instance()
    application.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_home_is_first_with_named_controls_log_and_motion_support():
    application, engine, window, settings, _ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 0
    names = ("homeAction", "homeActivity", "homeStatus")
    controls = [find_control(window, name) for name in names]
    assert all(controls) and all(
        c.property("accessibleLabel") or c.property("text") for c in controls
    )
    assert find_control(window, "homeStatus").property("text") == "Idle · nothing to do"
    kitsune = find_control(window, "homeKitsune")
    assert kitsune.property("animating") is True
    settings.set_motion_preference("reduced")
    assert find_control(window, "homeClock").property("running")
    assert find_control(window, "homePage").property("motionEnabled") is False
    assert kitsune.property("animating") is False
    settings.set_motion_preference("")
    window.findChild(QObject, "settingsTabButton").click()
    application.processEvents()
    assert kitsune.property("animating") is False
    engine.deleteLater()


def test_home_shows_no_round_chip():
    store = HomeFakeStore(active=[home_record(56, Phase.changes_requested, 2, 0)])
    application, engine, window, *_ = load_main_window(home_store=store)
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    texts = [item.property("text") for item in visual_children(find_control(window, "homePage"))]
    assert not [text for text in texts if isinstance(text, str) and "/ 3" in text]
    assert find_control(window, "homeReviewChip") is None
    engine.deleteLater()


def test_opening_a_pr_from_home_ends_on_reviews_with_it_on_top(qtbot):
    application, engine, window, _, reviews = load_main_window(review_phase=Phase.ready_to_merge)
    window.findChild(QObject, "foxPetButton").click()
    pages = window.findChild(QObject, "handscrollPages")
    assert pages.property("currentIndex") == 0
    window._home_view_model.openReviewsFor(REPO, 56)
    application.processEvents()
    assert pages.property("currentIndex") == 1
    assert reviews.focusPr == f"{REPO}#56"
    # The list draws its cards at the next frame.
    qtbot.waitUntil(lambda: find_control(window, "reviewsFocus56") is not None)
    assert find_control(window, "reviewsFocus56").property("visible") is True
    engine.deleteLater()


class QuotaProvider:
    def __init__(self, snapshot):
        self.snapshot_value, self.calls = snapshot, []

    def snapshot(self, refresh=False, key=None):
        self.calls.append(refresh)
        return self.snapshot_value


QUOTA = UsageSnapshot(
    meters=(
        Meter("rolling", 32, False, "2026-12-08T12:14:00Z"),
        Meter("weekly", 48, False, "2026-12-14T00:00:00Z"),
        Meter("monthly", 61, True, "2027-01-01T00:00:00Z"),
    ),
    source="official",
)


def open_home_quota(
    snapshot=QUOTA,
    ladders=(("opencode-go/kimi-k3.1-pro",), ("opencode-go/glm-5.3",)),
    home_store=None,
):
    provider = QuotaProvider(snapshot)
    application, engine, window, settings, _ = load_main_window(
        quota_provider=provider,
        quota_ladders=ladders,
        home_store=home_store,
    )
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    return application, engine, window, settings, provider


def show_home_in(code, engine, window):
    """Switch what Home's page reads and what its view model writes: here each has a translator."""
    page_texts = engine.rootContext().contextProperty("i18n")
    for texts in (page_texts, window._home_view_model._translator):
        texts.set_language(code)
    shown = find_control(window, "quotaRefresh").property("text")
    assert shown == page_texts.strings["quota.refresh"]
    assert (shown == "Refresh") is (code == "en")


def test_home_quota_panel_names_meters_and_refresh():
    application, engine, window, _, provider = open_home_quota()

    assert find_control(window, "usageHeader").property("text") == "Usage"
    assert find_control(window, "quotaGoCard").property("visible") is True
    expected = (
        ("32% used", "resets "),
        ("48% used", "resets Mon 00:00 UTC"),
        ("61% used", "resets 1 Jan"),
    )
    for index, (percent, reset) in enumerate(expected):
        meter = find_control(window, f"quotaMeter{index}")
        assert percent in meter.property("accessibleLabel")
        assert reset in meter.property("accessibleLabel")
    assert find_control(window, "usageRow0") is None
    assert find_control(window, "quotaUpdated").property("text").startswith("Updated ")

    before = len(provider.calls)
    click(window, "quotaRefresh")
    assert provider.calls[before:] == [True]
    engine.deleteLater()


def test_the_go_plan_comes_first_and_shows_every_meter_without_scrolling():
    models = ("kimi-k3.1-pro", "glm-5.3", "hy4", "step-5", "minimax-m3")
    ladder = tuple(f"opencode-go/{model}" for model in models)
    application, engine, window, *_ = open_home_quota(
        ladders=(ladder, ladder), home_store=UsageStore()
    )
    window.resize(1280, 900)
    application.processEvents()

    def scene(name):
        item = find_control(window, name)
        return item.mapRectToScene(item.boundingRect())

    # quotaBody clips and scrolls, so its rectangle is what the owner sees.
    assert find_control(window, "quotaBody").property("contentY") == 0
    body = scene("quotaBody")
    for index in range(3):
        meter = scene(f"quotaMeter{index}")
        assert body.contains(meter.topLeft()) and body.contains(meter.bottomRight()), index
    assert scene("quotaGoCard").bottom() <= scene("usageRow0").top()
    card = find_control(window, "quotaGoCard")
    texts = [str(item.property("text")) for item in card.findChildren(QObject)]
    assert not [text for text in texts if any(model in text for model in models)]
    engine.deleteLater()


def test_home_hides_the_go_card_for_other_providers_and_toggles_the_period():
    application, engine, window, _, provider = open_home_quota(
        ladders=(("anthropic/claude",), ("ollama/qwen", "openai/gpt")), home_store=UsageStore()
    )
    home = window._home_view_model

    assert find_control(window, "quotaGoCard").property("visible") is False
    assert provider.calls == []
    assert find_control(window, "usageRow1").property("accessibleLabel").startswith("ollama/qwen")
    assert find_control(window, "usageRow2") is None
    assert find_control(window, "usageNote").property("text") == (
        "Counts only runs GitKeeper started. Costs are estimates; subscription plans may show $0."
    )
    click(window, "usageWeek")
    assert home.usagePeriod == "week"
    click(window, "usageToday")
    assert home.usagePeriod == "today"
    engine.deleteLater()


def test_the_usage_panel_has_one_line_per_meter_and_model():
    application, engine, window, *_ = open_home_quota(home_store=UsageStore())
    panel = find_control(window, "quotaPanel")
    assert (panel.property("color").name(), panel.property("radius")) == ("#1a1b1e", 12)
    labels = [find_control(window, f"quotaLabel{i}").property("text") for i in range(3)]
    assert labels == ["OpenCode Go, 5h", "week", "month"]
    assert find_control(window, "quotaValue2").property("text") == "61% used · resets 1 Jan"
    assert find_control(window, "usageValue0").property("text") == "2 runs · $0.04"
    assert "1 limited" in find_control(window, "usageRow0").property("accessibleLabel")
    assert find_control(window, "usageEmpty").isVisible() is False
    order = ("quotaMeter2", "usageRow0", "usageRow1", "usageNote")
    tops = [find_control(window, n).mapToScene(QPointF(0, 0)).y() for n in order]
    assert tops == sorted(tops)
    engine.deleteLater()


@pytest.mark.parametrize("code", ["en", "es", "fr", "de", "zh"])
def test_the_whole_usage_note_is_read_without_scrolling_at_900_by_680(code):
    application, engine, window, *_ = open_home_quota()
    show_home_in(code, engine, window)
    window.resize(900, 680)
    QTest.qWait(50)
    body, note = (find_control(window, n) for n in ("quotaBody", "usageNote"))
    assert body.property("contentY") == 0 and note.isVisible()
    assert not note.property("truncated") and note.height() == note.property("contentHeight")
    rect = note.mapRectToScene(note.boundingRect())
    parent = note.parent()
    while parent is not None:
        if parent.property("clip") is True:
            frame = parent.mapRectToScene(parent.boundingRect())
            assert frame.contains(rect.topLeft()) and frame.contains(rect.bottomRight())
        parent = parent.parent()
    engine.deleteLater()


def test_the_wheel_reaches_home_when_usage_has_many_rows():
    store = UsageStore()
    store.usage_since = lambda since: [
        ModelTotals(f"opencode-go/model{index}", 2, 0, 100, 20, 0, 0, 0, 0.04)
        for index in range(12)
    ]
    application, engine, window, *_ = open_home_quota(home_store=store)
    window.resize(900, 620)
    QTest.qWait(50)
    page, body = (find_control(window, name) for name in ("homePage", "quotaBody"))
    assert body.property("contentHeight") > body.height() and page.property("interactive") is False
    progression = [(body.property("contentY"), page.property("contentY"))]
    for _ in range(20):
        QTest.wheelEvent(window, body.mapToScene(QPointF(body.width() / 2, 10)), QPoint(0, -120))
        QTest.qWait(20)
        progression.append((body.property("contentY"), page.property("contentY")))
    bodies, homes = zip(*progression, strict=True)
    assert bodies[0] == 0 < bodies[-1] and bodies == tuple(sorted(bodies))
    assert bodies[-1] == pytest.approx(body.property("contentHeight") - body.height(), abs=2)
    assert set(homes) == {0} and page.property("interactive") is False
    engine.deleteLater()


def test_a_period_without_runs_offers_the_other_one():
    application, engine, window, *_ = open_home_quota()
    assert find_control(window, "usageEmpty").isVisible() is True
    for text, period in (("7 days", "week"), ("Today", "today")):
        assert find_control(window, "usageOther").property("text") == text
        click(window, "usageOther")
        assert window._home_view_model.usagePeriod == period
    engine.deleteLater()


@pytest.mark.parametrize("ladder", ["opencode-go/glm-5.3", "openai/gpt"])
@pytest.mark.parametrize("size", [(900, 680), (900, 500), (720, 680)])
@pytest.mark.parametrize("code", ["en", "es", "fr", "de", "zh"])
def test_the_whole_message_and_button_fit_when_nothing_ran(code, size, ladder):
    application, engine, window, *_ = open_home_quota(ladders=((ladder,), (ladder,)))
    page_texts = engine.rootContext().contextProperty("i18n")
    page_texts.set_language(code)
    window.resize(*size)
    QTest.qWait(50)

    def scene(name):
        item = find_control(window, name)
        return item.mapRectToScene(item.boundingRect())

    text, button = scene("usageEmptyText"), scene("usageOther")
    message = find_control(window, "usageEmptyText").property("text")
    assert message == page_texts.strings["usage.none"]
    assert not text.intersects(button)
    card = scene("quotaPanel").adjusted(20, 16, -20, -16)
    for frame in (card, scene("quotaBody")):
        for shown in (text, button):
            assert frame.contains(shown.topLeft()) and frame.contains(shown.bottomRight())
    assert button.bottom() <= scene("usageNote").top()
    if size == (900, 680):  # The size Home opens with.
        assert find_control(window, "homePage").property("interactive") is False
    engine.deleteLater()


def test_activity_and_usage_are_equally_high_side_by_side():
    application, engine, window, *_ = open_home_quota(home_store=UsageStore())
    window.resize(1100, 760)
    QTest.qWait(50)
    log, usage = (find_control(window, name) for name in ("homeActivityPanel", "quotaPanel"))
    assert log.height() == usage.height() > 300
    assert log.y() == usage.y() and usage.x() == log.x() + log.width() + 14
    assert (log.property("color").name(), log.property("radius")) == ("#1a1b1e", 12)
    window.resize(720, 740)  # The narrowest window: still side by side, and nothing is cut off.
    QTest.qWait(50)
    assert log.height() == usage.height() and log.x() < usage.x()
    page = find_control(window, "homePage")
    assert log.mapToItem(page, QPointF(0, log.height())).y() <= page.height()
    engine.deleteLater()


@pytest.mark.parametrize("code", ["en", "es", "fr", "de", "zh"])
def test_every_meter_says_its_reset_in_full_in_a_narrow_window(code):
    application, engine, window, *_ = open_home_quota()
    show_home_in(code, engine, window)
    window.resize(720, 700)
    body = find_control(window, "quotaBody")
    names = [f"quota{part}{index}" for index in range(3) for part in ("Label", "Value")]

    def whole(name):
        text = find_control(window, name)
        right = text.mapRectToItem(body, text.boundingRect()).right()
        room = text.width() >= text.property("contentWidth") and right <= body.width()
        return room and not text.property("truncated")

    for _ in range(100):  # The layout may take a few frames to settle.
        QTest.qWait(20)
        if all(map(whole, names)):
            break
    assert [name for name in names if not whole(name)] == []
    engine.deleteLater()


def test_the_wheel_over_the_usage_panel_scrolls_home():
    application, engine, window, *_ = open_home_quota(home_store=UsageStore())
    window.resize(720, 640)
    QTest.qWait(50)
    page, body = (find_control(window, name) for name in ("homePage", "quotaBody"))
    assert page.property("contentY") == 0
    for _ in range(20):
        point = body.mapToScene(QPointF(body.width() / 2, 10))
        event = QWheelEvent(
            point,
            window.mapToGlobal(point),
            QPoint(),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        application.sendEvent(window, event)
        QTest.qWait(20)
    assert page.property("contentY") > 0
    engine.deleteLater()


@pytest.mark.parametrize("code", ["en", "fr", "de"])
def test_the_last_control_on_home_can_be_reached_in_the_smallest_window(code):
    application, engine, window, *_ = open_home_quota()
    show_home_in(code, engine, window)
    page, refresh = (find_control(window, name) for name in ("homePage", "quotaRefresh"))

    def lower_edge():
        return refresh.mapToItem(page, QPointF(0, refresh.height())).y()

    window.resize(1100, 760)
    QTest.qWait(50)
    assert page.property("interactive") is False and lower_edge() <= page.height()

    window.resize(720, 500)
    QTest.qWait(50)
    assert page.property("interactive") is True and lower_edge() > page.height()
    page.setProperty("contentY", page.property("contentHeight") - page.height())
    assert lower_edge() <= page.height()
    engine.deleteLater()


def test_activity_rows_say_when_who_and_what():
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    home = window._home_view_model
    assert find_control(window, "homeActivityEmpty").isVisible() is True

    home.append("OK", "Builder: opened PR 606")
    home.append("INFO", "#606: approved by step-5")
    home.append("INFO", "Autopilot off.")
    application.processEvents()
    assert find_control(window, "homeActivityEmpty").isVisible() is False
    rows = [find_control(window, f"homeActivityRow{index}") for index in range(3)]
    texts = [[label.property("text") for label in row.childItems()[:3]] for row in rows]
    assert [text[1:] for text in texts] == [
        ["Builder", "opened PR 606"],
        ["Reviewer", "#606: approved by step-5"],
        ["GitKeeper", "Autopilot off."],
    ]
    colors = [row.childItems()[2].property("color").name() for row in rows]
    assert colors == ["#9dbb86", "#a9a398", "#ece7dc"]  # passed, older, newest
    engine.deleteLater()


def test_empty_activity_offers_the_queue():
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    asked = []
    find_control(window, "homePage").queueRequested.connect(lambda: asked.append(True))
    click(window, "homeActivityQueue")
    assert asked == [True]
    engine.deleteLater()


def test_home_quota_panel_shows_one_inline_error_without_bars():
    application, engine, window, *_ = open_home_quota(UsageSnapshot(error="missing key"))
    error = find_control(window, "quotaError")
    assert error.property("visible") is True
    assert "Settings" in error.property("text")
    assert find_control(window, "quotaMeters").property("visible") is False
    engine.deleteLater()


def test_home_quota_panel_keeps_text_updates_with_reduced_motion():
    application, engine, window, settings, provider = open_home_quota()
    settings.set_motion_preference("reduced")
    application.processEvents()
    assert find_control(window, "quotaPanel").property("motionEnabled") is False
    before = len(provider.calls)
    click(window, "quotaRefresh")
    assert len(provider.calls) == before + 1
    assert find_control(window, "quotaUpdated").property("text").startswith("Updated ")
    engine.deleteLater()


def test_quota_and_activity_text_use_readable_sizes():
    application, engine, window, *_ = open_home_quota()

    assert find_control(window, "quotaValue0").property("font").pixelSize() >= 12
    assert find_control(window, "quotaUpdated").property("font").pixelSize() >= 12
    assert find_control(window, "homeActivity").property("height") > 0
    engine.deleteLater()


def test_quota_footer_stays_inside_the_card_and_the_body_scrolls():
    application, engine, window, *_ = open_home_quota(
        ladders=(
            (
                "opencode-go/deepseek-v4-pro",
                "opencode-go/kimi-k3.1-pro",
                "opencode-go/gemini-4-argon",
            ),
            (
                "opencode-go/subq-savant-1.4-free",
                "opencode-go/deepseek-v4.1-flash",
                "opencode-go/deepseek-v4-pro",
                "opencode-go/glm-5.3",
                "opencode-go/glm-5.3-flash",
            ),
        ),
        home_store=UsageStore(),
    )
    window.resize(720, 500)
    application.processEvents()

    panel = find_control(window, "quotaPanel")
    body = find_control(window, "quotaBody")
    frame = panel.mapRectToScene(panel.boundingRect())
    for name in ("quotaUpdated", "quotaRefresh"):
        item = find_control(window, name)
        rect = item.mapRectToScene(item.boundingRect())
        assert frame.contains(rect.topLeft()), name
        assert frame.contains(rect.bottomRight()), name
    assert body.property("contentHeight") > body.property("height")
    engine.deleteLater()


def test_home_auth_fallback_exposes_commands_terminal_and_retry_controls():
    application, engine, window, _, _ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    home = window._home_view_model
    home._auth_check = lambda: "missing"
    home.checkAuth()
    home.checkAuth()
    application.processEvents()
    names = ("homeAuthCommands", "homeOpenTerminal", "homeRetryCommandInput", "homeRetryAuth")
    controls = [find_control(window, name) for name in names]
    assert all(controls) and all(
        c.property("accessibleLabel") or c.property("text") for c in controls
    )
    engine.deleteLater()


def test_review_card_shows_the_current_head():
    application, _, window, _ = open_reviews()

    head = find_control(window, "reviewsHead56")
    assert head.property("text") == "HEAD aaaaaaa"
    assert head.property("accessibleLabel") == ("Current head " + "a" * 40)
    application.processEvents()


def test_reviews_page_exposes_named_pr_controls():
    application, _, window, _ = open_reviews()

    pages = window.findChild(QObject, "handscrollPages")
    assert pages.property("currentIndex") == 1
    assert window.findChild(QObject, "reviewsTabButton").property("text") == "Reviews"
    for object_name in (
        "reviewsItem56",
        "reviewsTitle56",
        "reviewsStatusLine56",
        "reviewPacket56Button",
        "reviewVerdict56Input",
        "reviewVerdictRecord56Button",
    ):
        control = find_control(window, object_name)
        assert control is not None, object_name
        assert control.property("accessibleLabel") or control.property("text"), object_name
    assert find_control(window, "reviewsTitle56").property("text") == "#56 · Add fox pet"
    assert find_control(window, "reviewsItem56").property("width") > 0


def test_focused_pr_is_marked_and_closed_focus_is_cleared_in_reviews():
    application, _, window, reviews = open_reviews()
    reviews._store.focus_pr.return_value = (REPO, 56)
    assert reviews.refresh() is True
    application.processEvents()
    assert find_control(window, "reviewsFocus56").property("visible") is True

    reviews._store.focus_pr.return_value = (REPO, 99)
    assert reviews.refresh() is True
    application.processEvents()
    assert "no longer open" in find_control(window, "reviewsFocusNotice").property("text")


def test_awaiting_verdict_card_offers_re_review_and_returns_to_the_queue():
    application, _, window, reviews = open_reviews(Phase.awaiting_verdict, more=True)
    button = find_control(window, "reviewReReview56Button")
    assert button is not None and button.property("visible") is True
    assert button.property("text") == "Re-review"
    assert button.property("accessibleLabel") == "Re-review for PR #56"
    assert find_control(window, "reviewPacket56Button").property("visible") is True
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is True

    click(window, "reviewReReview56Button")

    assert chip(window) == "review needed"
    assert find_control(window, "reviewReReview56Button").property("visible") is False
    assert reviews.items[0]["phase"] == "review_needed"
    application.processEvents()


def test_copy_review_packet_refreshes_phase_and_exposes_verdict_controls():
    application, _, window, _ = open_reviews(more=True)
    click(window, "reviewPacket56Button")
    copied = application.clipboard().text()
    assert copied.startswith("Review this:\n")
    assert "Pull request #56: Add fox pet" in copied
    assert f"head {HEAD}" in copied
    assert "+ fox spirit" in copied
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"
    assert chip(window) == "awaiting verdict"
    assert find_control(window, "reviewVerdict56Input").property("visible") is True
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is True


def test_review_copied_label_disappears_after_three_seconds():
    _, _, window, _ = open_reviews()
    timer = window.findChild(QObject, "reviewCopyFeedbackTimer")
    assert timer.property("interval") == 3000
    timer.setProperty("interval", 50)

    click(window, "reviewPacket56Button")
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"

    QTest.qWait(200)
    assert find_control(window, "reviewCopyFeedback56").property("text") == ""


def test_review_copied_label_does_not_carry_over_to_the_next_step():
    _, _, window, _ = open_reviews()
    click(window, "reviewPacket56Button")
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"

    find_control(window, "reviewVerdict56Input").setProperty("text", APPROVE)
    click(window, "reviewVerdictRecord56Button")

    assert chip(window) == "ready to merge"
    assert find_control(window, "reviewCopyFeedback56").property("text") == ""


def test_changes_requested_verdict_can_copy_returned_worker_prompt():
    application, _, window, _ = open_reviews(Phase.awaiting_verdict)
    find_control(window, "reviewVerdict56Input").setProperty("text", CHANGES)
    click(window, "reviewVerdictRecord56Button")
    assert chip(window) == "changes requested"
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is False
    prompt = find_control(window, "reviewWorkerPrompt56Text")
    expected = "Fix PR 56 on feature/fox: Fix the fox."
    assert prompt.property("text") == expected
    copy_button = find_control(window, "reviewWorkerPrompt56Button")
    assert copy_button.property("enabled") is True
    click(window, "reviewWorkerPrompt56Button")
    assert application.clipboard().text() == expected
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"


def test_approval_refreshes_ready_to_merge_controls():
    _, _, window, _ = open_reviews(Phase.awaiting_verdict)
    find_control(window, "reviewVerdict56Input").setProperty("text", APPROVE)
    click(window, "reviewVerdictRecord56Button")
    assert chip(window) == "ready to merge"
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is False
    assert find_control(window, "reviewMerge56Button").property("visible") is True
    assert find_control(window, "reviewMerge56Button").property("enabled") is True


def test_long_verdict_wraps_and_scrolls_with_wheel_and_keyboard():
    application, _, window, _ = open_reviews(Phase.awaiting_verdict, more=True)
    verdict = find_control(window, "reviewVerdict56Input")
    box = find_control(window, "reviewVerdict56Scroll")
    view = box.property("contentItem")
    empty_height = box.height()

    verdict.setProperty("text", "\n".join(f"{n}. " + "long finding " * 40 for n in range(30)))
    QTest.qWait(50)
    assert empty_height < box.height() <= 160
    assert verdict.property("contentWidth") <= box.width()
    assert view.property("contentHeight") > view.height()
    assert find_control(window, "reviewVerdict56ScrollBar").property("visible") is True

    verdict.forceActiveFocus()
    verdict.setProperty("cursorPosition", 0)
    QTest.qWait(50)
    assert view.property("contentY") == 0
    QTest.keyClick(window, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
    QTest.qWait(50)
    assert view.property("contentY") > 0

    verdict.setProperty("cursorPosition", 0)
    QTest.qWait(50)
    middle = box.mapToScene(QPointF(box.width() / 2, box.height() / 2))
    wheel = QWheelEvent(
        middle,
        window.mapToGlobal(middle),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    application.sendEvent(window, wheel)
    QTest.qWait(300)
    assert view.property("contentY") > 0


def test_stored_worker_prompt_is_copyable_without_a_current_session_verdict():
    expected = "Fix the request stored before this session."
    application, _, window, _ = open_reviews(
        Phase.changes_requested, more=True, review_worker_prompt=expected
    )
    prompt = find_control(window, "reviewWorkerPrompt56Text")
    assert prompt.property("text") == expected
    copy_button = find_control(window, "reviewWorkerPrompt56Button")
    assert copy_button.property("visible") is True
    assert copy_button.property("enabled") is True
    click(window, "reviewWorkerPrompt56Button")
    assert application.clipboard().text() == expected


def test_ci_failure_can_copy_worker_prompt():
    application, _, window, _ = open_reviews(Phase.ci_failed)
    click(window, "reviewCiPrompt56Button")
    assert "CI-fix attempt 2 of 3" in application.clipboard().text()
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"
    application.processEvents()
    card = find_control(window, "reviewsItem56")
    prompt = find_control(window, "reviewWorkerPrompt56Text")
    for _ in range(20):
        if prompt.property("y") + prompt.property("height") + 10 <= card.property("height"):
            break
        QTest.qWait(10)
        application.processEvents()
    assert prompt.property("width") <= card.property("width")
    assert prompt.property("y") + prompt.property("height") + 10 <= card.property("height")


def test_merge_requires_confirmation_and_preserves_head_sha_validation():
    _, _, window, reviews_view_model = open_reviews(Phase.ready_to_merge)
    merge_button = find_control(window, "reviewMerge56Button")
    assert merge_button.property("enabled") is True
    click(window, "reviewMerge56Button")
    dialog = find_control(window, "reviewMergeDialog")
    assert dialog.property("visible") is True
    assert not reviews_view_model._github.merge_pull_request.called
    click(window, "reviewMergeCancel56Button")
    assert dialog.property("visible") is False
    assert not reviews_view_model._github.merge_pull_request.called
    click(window, "reviewMerge56Button")
    click(window, "reviewMergeConfirm56Button")
    reviews_view_model._github.merge_pull_request.assert_called_once_with(
        REPO, 56, expected_head_sha=HEAD
    )
    assert dialog.property("visible") is False


def test_running_merge_disables_the_card_until_it_is_refused(monkeypatch):
    import gitkeeper.ui.viewmodels.reviews as reviews_module

    release, calls = threading.Event(), []

    class FakeStore:
        def __init__(self, path):
            pass

        def close(self):
            pass

    class FakeActions:
        def __init__(self, *args, **kwargs):
            pass

        def merge(self, repository, pr_number):
            calls.append(pr_number)
            release.wait(5)
            raise MergeRefused()

    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    monkeypatch.setattr(reviews_module, "RelayStore", FakeStore)
    monkeypatch.setattr(reviews_module, "RelayActions", FakeActions)
    reviews._actions_async = True
    merge = find_control(window, "reviewMerge56Button")
    try:
        reviews.merge(REPO, 56)
        QTest.qWait(50)
        assert merge.property("enabled") is False
        assert merge.property("text") == "Merging…"
        assert find_control(window, "reviewsItem56").property("opacity") < 1
        assert reviews.merge(REPO, 56) is False
    finally:
        release.set()
    deadline = time.monotonic() + 2
    while reviews.busyActions and time.monotonic() < deadline:
        QTest.qWait(10)
    QTest.qWait(50)

    assert calls == [56]
    merge = find_control(window, "reviewMerge56Button")
    assert merge.property("enabled") is True
    assert merge.property("text") == "Review and merge"
    assert find_control(window, "reviewsItem56").property("opacity") == 1
    assert chip(window) == "ready to merge"
    assert find_control(window, "reviewsErrorText").property("text") == str(MergeRefused())


def test_merged_card_stays_disabled_until_it_leaves_the_list(monkeypatch):
    import gitkeeper.ui.viewmodels.reviews as reviews_module

    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    relay = reviews._store
    monkeypatch.setattr(reviews_module, "RelayStore", lambda path: Mock())
    monkeypatch.setattr(reviews_module, "RelayActions", lambda *a, **k: Mock(merge=lambda *a: True))
    reviews._actions_async = True
    reviews.merge(REPO, 56)
    reviews._action_thread and reviews._action_thread.join(2)
    QTest.qWait(100)

    merge = find_control(window, "reviewMerge56Button")
    assert merge.property("enabled") is False
    assert merge.property("text") == "Merging…"
    assert reviews.merge(REPO, 56) is False

    relay.list_active.return_value = []
    reviews.refresh()
    assert reviews.items == []
    assert reviews.busyActions == {}


MERGE_CARD = {"number": 606, "seal": "GK", "model": "step-5", "modelNote": "note", "timer": "0:21"}
MERGE_FACTS = {
    "Seal": "合",
    "Title": "Merge #56 into develop?",
    "Change": "Add fox pet",
    "Review": "Approved in round 2",
    "Ci": "2 of 2 checks passed",
    "Commit": "aaaaaaa, the one that was reviewed",
}


def merge_dialog_texts(window):
    return {n: find_control(window, f"reviewMergeDialog{n}").property("text") for n in MERGE_FACTS}


def test_the_merge_dialog_is_a_plain_sheet_with_four_facts():
    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    click(window, "reviewMerge56Button")
    assert merge_dialog_texts(window) == MERGE_FACTS
    assert find_control(window, "reviewMergeConfirm56Button").property("text") == "Merge"
    assert find_control(window, "reviewMergeDialogSheet").property("radius") == 14
    click(window, "reviewMergeCancel56Button")

    for required, line in (
        ({}, "No required checks, your choice"),
        ({REPO: ("unit-tests",)}, "1 check passed"),
    ):
        reviews._required_checks = required
        reviews.refresh()
        click(window, "reviewMerge56Button")
        assert merge_dialog_texts(window) == MERGE_FACTS | {"Ci": line}
        click(window, "reviewMergeCancel56Button")


def test_the_merge_dialog_names_missing_and_failed_checks_and_disables_merge():
    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    relay = reviews._github
    reviews._required_checks[REPO] = (
        "unit-tests",
        "detekt",
        "lint",
        "deploy",
        "No such check",
    )
    relay.get_check_state.return_value = Checks(
        HEAD,
        (
            Check("unit-tests", "1", HEAD, CheckConclusion.success),
            Check("detekt", "2", HEAD, CheckConclusion.success),
            Check("lint", "3", HEAD, CheckConclusion.success),
            Check("deploy", "4", HEAD, CheckConclusion.success),
        ),
    )
    reviews.refresh()
    click(window, "reviewMerge56Button")
    assert merge_dialog_texts(window)["Ci"] == '4 of 5 passed · "No such check" never ran'
    assert find_control(window, "reviewMergeConfirm56Button").property("enabled") is False
    click(window, "reviewMergeCancel56Button")

    relay.get_check_state.return_value = Checks(
        HEAD,
        (
            Check("unit-tests", "1", HEAD, CheckConclusion.success),
            Check("detekt", "2", HEAD, CheckConclusion.failure),
            Check("lint", "3", HEAD, CheckConclusion.success),
            Check("deploy", "4", HEAD, CheckConclusion.success),
            Check("No such check", "5", HEAD, CheckConclusion.success),
        ),
    )
    reviews.refresh()
    click(window, "reviewMerge56Button")
    assert merge_dialog_texts(window)["Ci"] == '4 of 5 passed · "detekt" failed'
    assert find_control(window, "reviewMergeConfirm56Button").property("enabled") is False
    click(window, "reviewMergeCancel56Button")

    relay.get_check_state.side_effect = GitHubUnavailable()
    reviews.refresh()
    click(window, "reviewMerge56Button")
    assert merge_dialog_texts(window)["Ci"] == "GitHub can't be reached"
    assert find_control(window, "reviewMergeConfirm56Button").property("enabled") is False
    click(window, "reviewMergeCancel56Button")


def test_the_open_merge_dialog_shows_the_answer_when_it_arrives():
    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    reviews._refresh_async = True
    answer, asked, relay = threading.Event(), threading.Event(), reviews._github
    relay.get_check_state.side_effect = lambda *a: (asked.set(), answer.wait(5), relay.checks)[2]
    click(window, "reviewMerge56Button")
    assert asked.wait(5)
    go = find_control(window, "reviewMergeConfirm56Button").property
    assert (merge_dialog_texts(window)["Ci"], go("enabled")) == ("Checking…", False)
    answer.set()
    reviews._facts_thread.join(5)
    QCoreApplication.sendPostedEvents(None, QEvent.MetaCall)
    assert find_control(window, "reviewMergeDialog").property("opened") is False
    assert (merge_dialog_texts(window)["Ci"], go("enabled")) == ("2 of 2 checks passed", True)
    click(window, "reviewMergeCancel56Button")


def test_esc_closes_the_merge_dialog_without_merging():
    _, _, window, reviews = open_reviews(Phase.ready_to_merge)
    find_control(window, "reviewMerge56Button").forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_Space)
    QTest.qWait(200)
    assert window.activeFocusItem().objectName() == "reviewMergeCancel56Button"
    QTest.keyClick(window, Qt.Key.Key_Escape)
    QTest.qWait(50)
    assert find_control(window, "reviewMergeDialog").property("visible") is False
    assert not reviews._github.merge_pull_request.called


def test_no_scroll_drawing_is_left_in_the_app():
    qml = Path(__file__).parents[2] / "src/gitkeeper/ui/qml"
    text = "".join(path.read_text(encoding="utf-8") for path in qml.rglob("*.qml"))
    assert "Georgia" not in text and "fibres" not in text and "Rollers" not in text


def test_blocked_review_can_be_reset_from_the_page():
    _, _, window, reviews_view_model = open_reviews(Phase.blocked)
    reset_button = find_control(window, "reviewReset56Button")
    assert reset_button.property("enabled") is True
    click(window, "reviewReset56Button")
    assert reviews_view_model.items[0]["phase"] == "ci_pending"
    assert "reset" not in reviews_view_model.items[0]["allowed_actions"]


@pytest.mark.parametrize("motion_mode", ["reduced", "disabled"])
def test_review_waiting_badge_is_named_and_visible_with_motion_restricted(motion_mode):
    application, _, window, _ = open_reviews()
    window.setProperty("motionMode", motion_mode)
    window.setProperty("panelVisible", False)  # The badge is on the start screen.
    application.processEvents()
    badge = window.findChild(QObject, "reviewWaitingBadge")
    assert badge is not None
    assert badge.property("visible") is True
    assert badge.property("accessibleLabel") == "Review waiting"
    assert window.findChild(QObject, "foxPetButton").property("activeFocusOnTab") is True


def test_autopilot_line_is_hidden_when_autopilot_is_off():
    _, _, window, _ = open_reviews()
    assert find_control(window, "autopilotBar").property("visible") is False


def test_autopilot_line_shows_status_without_a_second_switch():
    application, _, window, reviews = open_reviews(autopilot=True)
    reviews.autopilot_status_posted.emit("#56: approved by kimi-k3.1-pro")
    application.processEvents()
    assert find_control(window, "autopilotBar").property("visible") is True
    status = find_control(window, "autopilotStatusText")
    assert status.property("text") == "Autopilot: on · #56: approved by kimi-k3.1-pro"
    assert window.findChild(QObject, "autopilotPauseSwitch") is None


def test_an_empty_reviews_page_lays_out_without_a_binding_loop():
    warnings = []
    previous = qInstallMessageHandler(lambda kind, context, text: warnings.append(text))
    try:
        _, _, window, _ = open_reviews(Phase.done)
        window.grabWindow()
    finally:
        qInstallMessageHandler(previous)
    assert find_control(window, "reviewsEmptyText").property("height") > 0
    assert [text for text in warnings if "Binding loop" in text] == []


def test_reviews_empty_state_and_absent_model_are_safe():
    _, _, window, _ = open_reviews(Phase.done)
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 1
    assert window.findChild(QObject, "reviewsEmptyText").property("text") == "No reviews waiting."
    _, _, window, _ = open_reviews(reviews_available=False)
    assert window.findChild(QObject, "reviewsUnavailableText").property("text") == (
        "Reviews are unavailable in this application session."
    )


def test_remote_text_components_use_plain_text_format():
    qml_directory = Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml"

    for component in ("ReviewsPage.qml", "SettingsPage.qml"):
        component_path = qml_directory / component
        assert component_path.is_file(), f"Missing QML component: {component}"
        source = component_path.read_text(encoding="utf-8")
        assert "textFormat: Text.PlainText" in source


@pytest.mark.parametrize("motion_preference", ["reduced", "disabled"])
def test_settings_page_motion_preference(motion_preference):
    application, engine, window, settings_view_model, _ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, "general")
    combo = window.findChild(QObject, "settingsMotionPreference")
    assert combo is not None
    assert combo.property("visible") is True
    engine.deleteLater()


def _relative_luminance(color):
    channels = [
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in (color.redF(), color.greenF(), color.blueF())
    ]
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first, second):
    lighter, darker = sorted(
        (_relative_luminance(first), _relative_luminance(second)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def test_settings_dropdown_rows_stay_readable_on_the_dark_popup():
    application, engine, window, _ = open_settings()
    combo = window.findChild(QObject, "settingsMotionPreference")

    option_text = QColor(combo.property("optionText"))
    popup_fill = QColor(combo.property("popupFill"))
    assert _contrast(option_text, popup_fill) >= 4.5

    highlight_text = QColor(combo.property("optionHighlightText"))
    highlight_fill = QColor(combo.property("optionHighlightFill"))
    assert _contrast(highlight_text, highlight_fill) >= 4.5

    closed_text = QColor(combo.property("contentItem").property("color"))
    closed_fill = QColor(combo.property("background").property("color"))
    assert _contrast(closed_text, closed_fill) >= 4.5
    application.processEvents()
    engine.deleteLater()


def test_settings_dropdown_closed_control_is_skinned_from_the_theme():
    application, engine, window, _ = open_settings()

    for object_name in ("settingsMotionPreference",):
        combo = window.findChild(QObject, object_name)
        assert combo is not None, object_name
        background = combo.property("background")

        fill = QColor(combo.property("controlFill"))
        assert fill == QColor("#1E1E1C"), object_name
        assert QColor(background.property("color")) == fill, object_name
        assert background.property("radius") == 6, object_name
        assert QColor(combo.property("chevronInk")) == QColor("#A9A398"), object_name
        assert combo.property("indicator").property("source") is None, object_name
        assert combo.property("implicitHeight") == 36, object_name

    motion = window.findChild(QObject, "settingsMotionPreference")
    assert motion.property("implicitWidth") == 140
    application.processEvents()
    engine.deleteLater()


SETTINGS_SECTIONS = {
    "models": ("settingsEnginesCard", "settingsGithub", "settingsGoSection"),
    "repositories": ("settingsRepositories",),
    "notifications": ("settingsNotifications",),
    "general": (
        "settingsGeneral",
        "settingsLanguage",
        "settingsMotionPreference",
        "settingsUpdates",
    ),
}


def show_section(window, section):
    find_control(window, "settingsPage").setProperty("section", section)
    QApplication.processEvents()


def visible_sections(window):
    names = [name for controls in SETTINGS_SECTIONS.values() for name in controls]
    return [name for name in names if find_control(window, name).property("visible")]


def card_around(window, control_name):
    """The first card-coloured rounded ancestor of a control, if it has one."""
    item = find_control(window, control_name)
    while item is not None:
        colour = item.property("color")
        if item.property("radius") == 12 and colour is not None and colour.name() == "#161615":
            return item
        item = item.parent()
    return None


def card_space(card):
    column = card.childItems()[0]
    return (
        column.x(),
        column.y(),
        card.width() - column.width(),
        card.property("implicitHeight") - column.property("implicitHeight"),
    )


def assert_same_card(card, general, qtbot):
    general.setProperty("visible", True)
    qtbot.waitUntil(lambda: general.width() > 0)
    assert card is not None and card.isVisible() and general.isVisible()
    columns = [c.childItems()[0] for c in (card, general)]
    assert card.width() == general.width() > 0 and all(c.width() > 0 for c in columns)
    assert card.property("color").name() == general.property("color").name()
    assert card.property("radius") == general.property("radius")
    assert card_space(card) == card_space(general) == (20, 16, 40, 32)


@pytest.mark.parametrize("section", SETTINGS_SECTIONS)
def test_each_settings_section_shows_its_own_cards(section):
    updates = SimpleNamespace(mode="source", version="0.1.7")
    application, engine, window, _ = open_settings(settings_updates=updates)
    row = find_control(window, f"settingsMenu_{section}")
    QTest.mouseClick(
        window, Qt.LeftButton, pos=row.mapToScene(QPointF(row.width() / 2, 10)).toPoint()
    )
    assert visible_sections(window) == list(SETTINGS_SECTIONS[section])
    assert row.property("current") is True
    engine.deleteLater()


@pytest.mark.parametrize(
    ("section", "control"),
    [
        ("general", "settingsLanguage"),
        ("repositories", "settingsRepositoryAdd"),
        ("notifications", "notify.windows"),
        ("diagnostics", "diagnosticsKeep"),
    ],
)
def test_every_settings_section_stands_on_the_general_card(section, control, tmp_path, qtbot):
    application, engine, window, settings, _ = load_main_window()
    settings._store.path = tmp_path / "relay.sqlite3"
    window.setProperty("panelVisible", True)
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, section)
    application.processEvents()
    general = card_around(window, "settingsLanguage")
    card = card_around(window, control)
    assert_same_card(card, general, qtbot)
    engine.deleteLater()


FOCUS = {
    "notifications": [
        ("notify.windows", "Windows notifications"),
        ("notify.limits", "Tell me when every model hits its limit"),
    ],
    "diagnostics": [
        ("diagnosticsKeep", "Keep model replies and logs"),
        ("diagnosticsKeepDays", "Keep for"),
        ("diagnosticsOpenFolder", "Open folder"),
        ("diagnosticsSettingsExport", "Export"),
        ("diagnosticsClear", "Clear"),
    ],
}


@pytest.mark.parametrize("section", FOCUS)
def test_notification_and_diagnostic_controls_keep_their_names_order_and_focus(
    section, tmp_path, qtbot
):
    expected = FOCUS[section]
    application, engine, window, settings, _ = load_main_window()
    settings._store.path = tmp_path / "relay.sqlite3"
    window.setProperty("panelVisible", True)
    window.findChild(QObject, "settingsTabButton").click()
    show_section(window, section)
    qtbot.waitUntil(lambda: not settings.diagnosticsBusy)
    assert find_control(window, "diagnosticsNotice").property("activeFocusOnTab") is False
    window.requestActivate()
    find_control(window, "settingsMenu").forceActiveFocus()
    seen = []
    for _ in expected:
        QTest.keyClick(window, Qt.Key_Tab)
        application.processEvents()
        focus = window.activeFocusItem()
        name = QAccessible.queryAccessibleInterface(focus).text(QAccessible.Text.Name)
        seen.append((focus.objectName(), name))
    assert seen == expected
    engine.deleteLater()


def test_the_settings_menu_follows_the_arrow_keys_and_keeps_its_section():
    application, engine, window, _ = open_settings()
    assert visible_sections(window) == list(SETTINGS_SECTIONS["models"])
    menu = find_control(window, "settingsMenu")
    assert menu.width() == 160
    window.requestActivate()
    menu.forceActiveFocus()
    QTest.keyClick(window, Qt.Key_Down)
    assert visible_sections(window) == list(SETTINGS_SECTIONS["models"])  # Enter shows it.
    QTest.keyClick(window, Qt.Key_Return)
    assert visible_sections(window) == list(SETTINGS_SECTIONS["repositories"])

    window.findChild(QObject, "homeTabButton").click()
    window.findChild(QObject, "settingsTabButton").click()
    application.processEvents()
    assert visible_sections(window) == list(SETTINGS_SECTIONS["repositories"])
    engine.deleteLater()


def open_settings(**kwargs):
    application, engine, window, settings_view_model, _ = load_main_window(**kwargs)
    window.findChild(QObject, "foxPetButton").click()
    window.findChild(QObject, "settingsTabButton").click()
    settings_view_model.engines_thread.join(5)  # Its answer brings the rows of the Engines card.
    application.processEvents()
    return application, engine, window, settings_view_model


def test_autopilot_models_section_lists_the_ladders_with_named_controls():
    application, engine, window, _ = open_settings()

    assert find_control(window, "settingsLadders").property("visible") is True
    rows = ("settingsReviewModel0", "settingsReviewModel1", "settingsWorkerModel0")
    for object_name in rows:
        assert find_control(window, object_name) is not None, object_name
    buttons = (
        "settingsReviewMoveUp0",
        "settingsReviewMoveDown0",
        "settingsReviewRemove0",
        "settingsReviewMoveUp1",
        "settingsReviewMoveDown1",
        "settingsReviewRemove1",
        "settingsWorkerMoveUp0",
        "settingsWorkerMoveDown0",
        "settingsWorkerRemove0",
        "settingsReviewAdd",
        "settingsWorkerAdd",
        "settingsRefreshCatalog",
        "settingsSaveLadders",
        "settingsResetLadders",
    )
    for object_name in buttons:
        control = find_control(window, object_name)
        assert control is not None, object_name
        assert control.property("accessibleLabel") or control.property("text"), object_name
    for object_name in ("settingsReviewAdd", "settingsWorkerAdd"):
        assert find_control(window, object_name).property("text") == "Add model"
    assert find_control(window, "settingsReviewState0").property("text") == "Ready"
    name = find_control(window, "settingsReviewName1").property("accessibleLabel")
    assert name == f"2. {GO_DEEP.split('/')[1]}, OpenCode, Ready"
    engine.deleteLater()


def test_go_key_controls_are_masked_named_and_save_the_key():
    application, engine, window, settings = open_settings()
    field = find_control(window, "settingsGoKeyInput")
    assert field.property("masked") is True and field.property("accessibleLabel")
    assert find_control(window, "settingsGoHeading").property("text") == "OpenCode Go plan on Home"
    assert find_control(window, "settingsGoSection").property("visible") is True
    state = find_control(window, "settingsGoKeyState")
    assert state.property("text") == "No key"

    for name in ("settingsGoKeySave", "settingsGoKeyClear"):
        assert find_control(window, name).property("accessibleLabel")
    field.setProperty("text", "sk-secret-value")
    click(window, "settingsGoKeySave")
    assert (settings.goKeySet, state.property("text")) == (
        True,
        "Key saved in Windows Credential Manager.",
    )
    assert field.property("visible") is False

    click(window, "settingsGoKeyReplace")
    assert field.property("visible") is True and field.property("activeFocus") is True
    field.setProperty("text", "sk-other-value")
    click(window, "settingsGoKeySave")
    assert (settings.goKeySet, field.property("visible")) == (True, False)

    click(window, "settingsGoKeyClear")
    assert (settings.goKeySet, state.property("text")) == (False, "Key cleared.")
    assert field.property("visible") is True
    engine.deleteLater()


def test_the_go_key_is_hidden_without_a_go_model_or_key():
    config = make_config(review=("anthropic/claude",), worker=("ollama/qwen",))
    application, engine, window, _ = open_settings(settings_config=config)

    assert find_control(window, "settingsGoSection").property("visible") is False
    engine.deleteLater()


@pytest.mark.parametrize("opencode", ["", "not signed in"])
def test_settings_speaks_of_opencode_only_when_a_list_uses_it(opencode):
    status = dict(connection_status(), opencode=opencode, engines=[])
    status["opencode_error"] = "OpenCode is not installed." if opencode else ""
    application, engine, window, _ = open_settings(
        connection_check=lambda: status, catalog_error="no opencode"
    )
    assert find_control(window, "settingsOpencodeError").property("visible") is False
    for name in ("OpencodeStatus", "CatalogError"):
        shown = find_control(window, "settings" + name).property("visible")
        assert shown is bool(opencode), name
    engine.deleteLater()


def test_repositories_section_lists_and_names_its_controls():
    application, engine, window, _ = open_settings()
    show_section(window, "repositories")
    assert find_control(window, "settingsRepositories").property("visible") is True
    assert find_control(window, "settingsRepositoryName0").property("text") == REPO
    note = find_control(window, "settingsRepositoryWatchedNote")
    assert note.property("text") == "All configured repositories are watched."
    assert "SHA-256" in find_control(window, "settingsSha256Note").property("text")
    for name in (
        "settingsRepositoryEdit0",
        "settingsRepositoryRemove",
        "settingsRepositoryInput",
        "settingsRepositoryChecksInput",
        "settingsRepositoryAdd",
        "settingsRepositorySave",
    ):
        control = find_control(window, name)
        assert control.property("accessibleLabel") or control.property("text"), name
    engine.deleteLater()


def test_each_repository_says_which_checks_it_requires():
    config = make_config()
    names = ("me/four", "me/one", "me/none")
    config.repositories = names
    config.required_checks = dict(zip(names, (("a", "b", "c", "d"), ("a",), ()), strict=True))
    config.review_status = frozenset({"me/four"})
    application, engine, window, _ = open_settings(settings_config=config)

    lines = [
        find_control(window, f"settingsRepositoryChecks{n}").property("text") for n in range(3)
    ]
    assert lines == [
        "4 required checks · posts its review status",
        "1 required check",
        "No required checks, your choice",
    ]
    engine.deleteLater()


def test_a_repository_is_added_edited_and_removed(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    application, engine, window, settings = open_settings(settings_config=load_config(path))
    settings._config_path = path
    show_section(window, "repositories")
    form = find_control(window, "settingsRepositoryForm")
    checks = find_control(window, "settingsRepositoryChecksInput")
    assert form.property("visible") is False

    click(window, "settingsRepositoryAdd")
    find_control(window, "settingsRepositoryInput").setProperty("text", "me/new")
    click(window, "settingsRepositorySave")  # No check is named, so the form stays open.
    message = find_control(window, "settingsRepositoryMessage")
    assert (form.property("visible"), message.property("text")) == (
        True,
        "Enter at least one required check, or tick “No required checks”.",
    )
    click(window, "settingsRepositoryCancel")
    assert message.property("text") == ""
    click(window, "settingsRepositoryAdd")
    find_control(window, "settingsRepositoryInput").setProperty("text", "me/new")
    checks.setProperty("text", "lint")
    click(window, "settingsRepositorySave")
    assert form.property("visible") is False
    assert load_config(path).required_checks["me/new"] == ("lint",)

    click(window, "settingsRepositoryEdit1")
    assert find_control(window, "settingsRepositoryEditing").property("text") == "me/new"
    assert checks.property("text") == "lint"
    checks.setProperty("text", "")
    assert find_control(window, "settingsRepositorySave").property("enabled") is False
    checks.setProperty("text", "lint, Tests (ubuntu-latest, 3.10), test")
    for _ in range(2):  # Typed first, then saved again as it stands.
        click(window, "settingsRepositorySave")
        names = load_config(path).required_checks["me/new"]
        assert names == ("lint", "Tests (ubuntu-latest, 3.10)", "test")
        click(window, "settingsRepositoryEdit1")

    click(window, "settingsRepositoryRemove")
    assert form.property("visible") is False
    assert "me/new" not in load_config(path).repositories
    engine.deleteLater()


def test_a_repository_with_an_unclosed_quote_keeps_the_typed_checks(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    application, engine, window, settings = open_settings(settings_config=load_config(path))
    settings._config_path = path
    show_section(window, "repositories")
    form = find_control(window, "settingsRepositoryForm")
    checks = find_control(window, "settingsRepositoryChecksInput")
    click(window, "settingsRepositoryAdd")
    find_control(window, "settingsRepositoryInput").setProperty("text", "me/new")
    checks.setProperty("text", '"say ""hi')
    click(window, "settingsRepositorySave")
    message = find_control(window, "settingsRepositoryMessage")
    assert (form.property("visible"), message.property("text")) == (
        True,
        "A required check starts with a quote that is not closed.",
    )
    assert checks.property("text") == '"say ""hi'
    assert path.read_text(encoding="utf-8") == before
    engine.deleteLater()


def test_autopilot_models_section_stays_visible_when_autopilot_is_disabled():
    application, engine, window, _ = open_settings(settings_config=make_config(enabled=False))

    assert find_control(window, "settingsLadders").property("visible") is True
    engine.deleteLater()


def test_not_in_plan_models_are_marked_in_text():
    config = make_config(review=(GO_KIMI, "opencode-go/rogue"))
    application, engine, window, _ = open_settings(settings_config=config)

    states = [find_control(window, f"settingsReviewState{n}").property("text") for n in (0, 1)]
    assert states == ["Ready", "not in your model list"]
    engine.deleteLater()


def test_a_resting_model_shows_when_it_is_back():
    application, engine, window, settings = open_settings()
    until = datetime.now(timezone.utc) + timedelta(hours=1)
    settings.followSnapshot(SimpleNamespace(resting={GO_KIMI: until}))
    application.processEvents()

    states = [find_control(window, f"settingsReviewState{n}").property("text") for n in (0, 1)]
    assert states == [f"Back {until.astimezone():%H:%M}", "Ready"]
    settings.followSnapshot(None)  # A failed read changes nothing.
    settings.followSnapshot(SimpleNamespace(resting={GO_KIMI: until - timedelta(hours=2)}))
    application.processEvents()
    assert find_control(window, "settingsReviewState0").property("text") == "Ready"
    engine.deleteLater()


def test_settings_names_a_ladder_with_no_available_model():
    config = make_config(review=("gone/reviewer",), worker=(GO_GLM, "gone/worker"))
    application, engine, window, _ = open_settings(settings_config=config)

    assert find_control(window, "settingsModelNotice0").property("text") == (
        "None of your review models are available. Pick models below."
    )
    assert find_control(window, "settingsModelNotice1").property("text") == (
        "Skipped, not available: gone/worker"
    )
    engine.deleteLater()


def test_add_model_pickers_list_the_catalog():
    application, engine, window, _ = open_settings()

    left = {"settingsReviewAdd": [GO_GLM], "settingsWorkerAdd": [GO_KIMI, GO_DEEP]}
    for object_name, models in left.items():
        assert find_control(window, object_name).property("accessibleLabel"), object_name
        click(window, object_name)
        picker = find_control(window, "addModelSheetCatalog")
        assert picker.property("model") == models, object_name
        click(window, "addModelSheetClose")
    engine.deleteLater()


def test_row_buttons_and_page_controls_drive_the_view_model():
    application, engine, window, settings = open_settings()
    before = [row["id"] for row in settings.reviewModels]

    click(window, "settingsReviewMoveUp1")
    assert [row["id"] for row in settings.reviewModels] == [before[1], before[0]]

    click(window, "settingsReviewRemove0")
    assert [row["id"] for row in settings.reviewModels] == [before[0]]

    click(window, "settingsResetLadders")
    assert [row["id"] for row in settings.reviewModels] == before

    click(window, "settingsReviewMoveUp1")
    click(window, "settingsSaveLadders")
    assert settings.ladderSource == "set in the app"
    engine.deleteLater()


def test_the_build_list_works_like_the_review_list():
    config = make_config(worker=(GO_GLM, GO_KIMI))
    application, engine, window, settings = open_settings(settings_config=config)

    def models():
        return [row["id"] for row in settings.workerModels]

    click(window, "settingsWorkerMoveDown0")
    assert models() == [GO_KIMI, GO_GLM]
    click(window, "settingsWorkerRemove0")
    assert models() == [GO_GLM]
    click(window, "settingsWorkerAdd")
    picker = find_control(window, "addModelSheetCatalog")
    picker.setProperty("currentIndex", 1)
    picker.activated.emit(1)
    click(window, "addModelSheetAdd")
    assert models() == [GO_GLM, GO_DEEP]
    engine.deleteLater()


def test_a_long_state_stays_inside_the_model_list():
    config = make_config(review=(GO_KIMI, "opencode-go/rogue"))
    application, engine, window, _ = open_settings(settings_config=config)
    window.resize(1000, 800)
    QTest.qWait(50)

    card = find_control(window, "settingsReviewList")
    remove = find_control(window, "settingsReviewRemove1")
    right = remove.mapToItem(card, QPointF(remove.width(), 0)).x()
    assert right <= card.width() - 20
    engine.deleteLater()


def test_the_bar_says_what_is_not_saved_and_undoes_it():
    application, engine, window, settings = open_settings()
    bar = find_control(window, "settingsUnsavedBar")
    count = find_control(window, "settingsUnsavedCount")
    assert bar.property("visible") is False

    click(window, "settingsReviewMoveUp1")
    assert (bar.property("visible"), count.property("text")) == (True, "1 change not saved")
    click(window, "settingsWorkerRemove0")
    assert count.property("text") == "2 changes not saved"
    assert bar.mapToScene(QPointF(0, bar.height())).y() <= window.height()

    click(window, "settingsUndoLadders")
    assert bar.property("visible") is False
    assert [row["id"] for row in settings.workerModels] == [GO_GLM]
    engine.deleteLater()


def test_the_model_lists_are_side_by_side_until_the_page_is_narrow():
    application, engine, window, _ = open_settings()

    def corner(name):
        card = find_control(window, name)
        return card.mapToScene(QPointF(0, 0)), card.width()

    window.resize(1100, 800)
    QTest.qWait(50)
    (build, width), (review, other) = corner("settingsWorkerList"), corner("settingsReviewList")
    assert build.y() == review.y() and build.x() < review.x()
    assert abs(width - other) <= 1
    window.resize(760, 800)
    QTest.qWait(50)
    (build, _), (review, _) = corner("settingsWorkerList"), corner("settingsReviewList")
    assert build.x() == review.x() and build.y() < review.y()
    engine.deleteLater()


def test_refresh_button_reloads_the_catalog():
    calls = []
    application, engine, window, _ = open_settings(catalog_calls=calls)

    assert [call[1:] for call in calls] == [["--version"], ["models"]]

    click(window, "settingsRefreshCatalog")
    for _ in range(500):
        if len(calls) >= 4:
            break
        QTest.qWait(10)
    assert [call[1:] for call in calls] == [
        ["--version"],
        ["models"],
        ["--version"],
        ["models"],
    ]
    engine.deleteLater()


def test_catalog_error_names_the_fix_for_an_empty_go_plan():
    application, engine, window, _ = open_settings(catalog_error="opencode: not logged in")

    error = find_control(window, "settingsCatalogError")
    assert error.property("visible") is True
    assert "opencode auth login" in error.property("text")
    assert find_control(window, "settingsReviewAdd").property("visible") is False
    engine.deleteLater()


def test_validation_error_is_shown_after_a_failed_save():
    application, engine, window, settings = open_settings()

    settings.addModel("review", "opencode-go/rogue")
    settings.save()
    application.processEvents()

    error = find_control(window, "settingsValidationError")
    assert error.property("visible") is True
    assert "not in your model list" in error.property("text")
    engine.deleteLater()


def test_setup_screen_has_named_controls(tmp_path):
    setup = SetupViewModel(tmp_path / "config.toml")
    application, engine, window, *_ = load_main_window(setup_view_model=setup)
    assert find_control(window, "setupPage").property("visible") is True
    for name in (
        "setupOwnerInput",
        "setupRepositoryInput",
        "setupChecksInput",
        "setupSave",
        "setupOwnerHint",
    ):
        assert find_control(window, name) is not None, name
    assert find_control(window, "setupOwnerHint").property("text") == (
        "The PR author GitKeeper watches. Settings follows the signed-in GitHub "
        "account, not the repository owner."
    )
    engine.deleteLater()


def read_aloud(window):
    """The object name of everything that a screen reader finds in the window."""
    names = set()

    def walk(item):
        if item.state().invisible:  # Windows leaves these out.
            return
        names.add(item.object().objectName())
        for at in range(item.childCount()):
            walk(item.child(at))

    walk(QAccessible.queryAccessibleInterface(window))
    return names


START_SCREEN = {"foxPetButton", "launchGithubButton"}


def test_each_setup_field_is_read_with_its_visible_label(tmp_path):
    _, engine, window, *_ = load_main_window(
        setup_view_model=SetupViewModel(tmp_path / "config.toml")
    )
    for field in ("Owner", "Repository", "Checks"):
        box = QAccessible.queryAccessibleInterface(find_control(window, f"setup{field}Input"))
        label = find_control(window, f"setup{field}Label").property("text")
        assert label and box.text(QAccessible.Text.Name) == label
    button = find_control(window, "setupSave")
    name = QAccessible.queryAccessibleInterface(button).text(QAccessible.Text.Name)
    assert name == "Save: Save the first configuration"
    engine.deleteLater()


def test_a_covered_start_screen_is_not_read(tmp_path):
    application, engine, window, *_ = load_main_window()
    assert read_aloud(window) >= START_SCREEN

    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    names = read_aloud(window)
    assert "settingsTabButton" in names and not START_SCREEN & names

    window.findChild(QObject, "handscrollCloseButton").click()
    application.processEvents()
    assert read_aloud(window) >= START_SCREEN
    engine.deleteLater()

    setup = SetupViewModel(tmp_path / "config.toml")
    _, engine, window, *_ = load_main_window(setup_view_model=setup)
    names = read_aloud(window)
    assert "setupOwnerInput" in names and not START_SCREEN & names
    engine.deleteLater()


def test_no_checks_box_disables_the_checks_field_and_saves(tmp_path):
    setup = SetupViewModel(tmp_path / "config.toml")
    application, engine, window, *_ = load_main_window(setup_view_model=setup)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    box = find_control(window, "setupNoChecks")
    assert box.property("text") == "No required checks (this repository has no CI)"
    assert find_control(window, "setupChecksInput").property("enabled") is True
    QMetaObject.invokeMethod(box, "toggle")
    box.toggled.emit()
    application.processEvents()
    assert find_control(window, "setupChecksInput").property("enabled") is False
    setup.save()
    assert (setup.error, setup.saved) == ("", True)
    engine.deleteLater()


def test_settings_offers_no_required_checks_for_a_new_repository():
    application, engine, window, _ = open_settings()
    box = find_control(window, "settingsRepositoryNoChecks")
    assert box.property("text") == "No required checks (this repository has no CI)"
    engine.deleteLater()


def test_connections_refresh_only_when_settings_opens():
    calls = []
    status = {"github": "signed in", "account": "SumukhaK", "opencode": "signed in", "error": ""}

    def check():
        calls.append(1)
        return status

    application, engine, window, *_ = load_main_window(connection_check=check)
    assert calls == []
    window.findChild(QObject, "foxPetButton").click()
    window.findChild(QObject, "settingsTabButton").click()
    assert len(calls) == 1
    status_line = find_control(window, "settingsGithubStatus")
    assert status_line.property("text") == "Signed in as SumukhaK"
    engine.deleteLater()


def test_settings_page_scrolls_inside_the_panel():
    application, engine, window, _ = open_settings()

    scroll = find_control(window, "settingsScroll")
    assert scroll is not None
    assert scroll.property("clip") is True
    assert scroll.property("contentHeight") > scroll.property("height")
    assert scroll.property("height") <= scroll.parentItem().property("height")
    engine.deleteLater()


def test_autopilot_switch_lives_in_the_drawer_header():
    application, engine, window, _ = open_settings(settings_config=make_config(enabled=False))

    assert find_control(window, "handscrollAutopilotSwitch").property("checked") is False
    assert window.findChild(QObject, "settingsAutopilotSwitch") is None
    assert window.findChild(QObject, "autopilotPauseSwitch") is None
    assert find_control(window, "settingsLadders").property("visible") is True
    engine.deleteLater()


def test_settings_update_section_is_named_and_unavailable_without_a_checker():
    application, engine, window, _ = open_settings(settings_config=make_config(enabled=False))
    show_section(window, "general")

    assert find_control(window, "settingsUpdates").property("visible") is True
    check = find_control(window, "settingsCheckUpdates")
    assert check.property("text") == "Check"
    assert check.property("accessibleLabel") == "Check for updates"
    assert check.property("enabled") is False
    assert "unavailable" in find_control(window, "settingsUpdateStatus").property("text").lower()
    assert find_control(window, "settingsUpdateNow").property("visible") is False
    assert find_control(window, "settingsOpenRelease").property("visible") is False
    engine.deleteLater()


def test_add_model_pickers_fit_the_widest_model_name():
    application, engine, window, _ = open_settings()

    for object_name in ("settingsReviewAdd", "settingsWorkerAdd"):
        click(window, object_name)
        picker = find_control(window, "addModelSheetCatalog")
        names = picker.property("model")
        assert names, object_name
        widest = max(QFontMetricsF(picker.property("font")).horizontalAdvance(n) for n in names)
        assert picker.property("width") >= widest, object_name
        click(window, "addModelSheetClose")
    engine.deleteLater()


_LAUNCH_STATUS = dict(
    github="not signed in", account="", github_error="", opencode="signed in", opencode_error=""
)


def _launch_status(**overrides):
    return dict(_LAUNCH_STATUS, **overrides)


@pytest.mark.parametrize(
    ("account", "text"),
    [("", "GitHub: Sign in"), ("Octo-Dev", "Switch account")],
)
def test_launch_account_control(account, text):
    opened = []
    status = _launch_status(github="signed in" if account else "not signed in", account=account)
    _, engine, window, *_ = load_main_window(home_connection_check=lambda: status)
    window._home_view_model._open_terminal = lambda commands: opened.append(commands) or "Opened."
    window._home_view_model.refreshConnections()
    QGuiApplication.instance().processEvents()
    button = find_control(window, "launchGithubButton")
    assert button.property("text") == text
    assert button.property("implicitHeight") >= 32
    assert find_control(window, "launchGithubStatus").property("text") == (
        "GitHub: @Octo-Dev" if account else ""
    )
    if not account:
        window.requestActivate()
        for expected in ("foxPetButton", "launchGithubButton"):
            QTest.keyClick(window, Qt.Key.Key_Tab)
            QGuiApplication.instance().processEvents()
            assert window.activeFocusItem().objectName() == expected
    button.click()
    assert opened and "gh auth login" in opened[0]
    engine.deleteLater()


def test_the_start_screen_offline_asks_for_no_sign_in_and_recovers_by_itself():
    answers = [_launch_status(github_offline=True), _launch_status(github_offline=True)]
    online = _launch_status(github="signed in", account="Octo-Dev", github_offline=False)
    application, engine, window, *_ = load_main_window(
        home_connection_check=lambda: answers.pop() if answers else online
    )
    retry = window.findChild(QObject, "launchRetry")
    assert retry.property("running") is False
    window._home_view_model.refreshConnections()

    status, button = (find_control(window, f"launchGithub{end}") for end in ("Status", "Button"))
    pill = find_control(window, "idleStatusText")
    assert status.property("text") == "GitHub can't be reached"
    assert (button.isVisible(), pill.property("text")) == (False, "offline")

    assert (retry.property("running"), retry.property("repeat")) == (True, True)
    retry.setProperty("interval", 1)
    for _ in range(200):
        if window._home_view_model.githubAccount:
            break
        QTest.qWait(5)
    assert status.property("text") == "GitHub: @Octo-Dev"
    assert (button.isVisible(), pill.property("text")) == (True, "No reviews waiting")
    assert retry.property("running") is False
    engine.deleteLater()


def test_settings_sign_out_confirms_pauses_refreshes_and_names_errors():
    calls, paused = [], []
    _, engine, window, settings, *_ = open_settings()
    settings._sign_out = lambda: calls.append("logout")
    settings._pause_runtime = lambda: paused.append(True)
    settings._connection_check = lambda: _launch_status(
        github="signed in",
        account="Octo-Dev",
        github_error="GitHub token is missing or expired.",
        opencode_error="OpenCode is not installed.",
    )
    settings._config.owner = "ConfigOwner"
    settings.refreshConnections()
    QGuiApplication.instance().processEvents()
    status = find_control(window, "settingsGithubStatus").property("text")
    owner = find_control(window, "settingsConfigOwner").property("text")
    assert "Octo-Dev" in status and owner == "Watching PRs by @ConfigOwner"
    errors = find_control(window, "settingsGithubError").property("text") + find_control(
        window, "settingsOpencodeError"
    ).property("text")
    assert "expired" in errors and "not installed" in errors
    show_section(window, "general")
    account = find_control(window, "settingsAccount")
    assert account.property("text") == "Signed in as Octo-Dev"
    button = find_control(window, "settingsSignOut")
    assert button.property("text") == "Sign out"
    click(window, "settingsSignOut")
    dialog = find_control(window, "settingsSignOutDialog")
    assert "Other local tools" in find_control(window, "settingsSignOutWarning").property("text")
    click(window, "settingsSignOutCancel")
    assert not dialog.property("visible") and calls == []
    settings._connection_check = lambda: _launch_status(github="not signed in")
    click(window, "settingsSignOut")
    click(window, "settingsSignOutConfirm")
    assert calls == ["logout"] and paused == [True] and not dialog.property("visible")
    assert "Signed out" in find_control(window, "settingsSignOutFeedback").property("text")
    assert "not signed in" in find_control(window, "settingsGithubStatus").property("text")
    engine.deleteLater()


def test_worker_prompt_is_collapsed_and_toggles_per_pr():
    application, engine, window, _ = open_reviews(Phase.awaiting_verdict, more=True)
    find_control(window, "reviewVerdict56Input").setProperty("text", CHANGES)
    click(window, "reviewVerdictRecord56Button")
    prompt = find_control(window, "reviewWorkerPrompt56Text")

    assert prompt.property("visible") is False
    click(window, "reviewWorkerPromptToggle56Button")
    assert prompt.property("visible") is True
    click(window, "reviewWorkerPromptToggle56Button")
    assert prompt.property("visible") is False
    engine.deleteLater()


def open_popup(name):
    if name == "nextTaskDialog":
        application, engine, window, *_ = load_main_window()
        show_next_task(window, next_task_card_task())
    elif name == "reviewMergeDialog":
        application, engine, window, _ = open_reviews(Phase.ready_to_merge)
    else:
        application, engine, window, *_ = open_settings()
    window._popup_engine = engine
    return application, window, find_control(window, name)


def popup_rect(dialog):
    frame = dialog.property("contentItem").parentItem()
    return frame.mapRectToScene(frame.boundingRect())


@pytest.mark.parametrize("name", ["nextTaskDialog", "reviewMergeDialog", "settingsSignOutDialog"])
def test_a_popup_opens_and_stays_in_the_middle_of_the_window(name):
    application, window, dialog = open_popup(name)
    window.resize(900, 620)
    application.processEvents()
    dialog.open()

    for width, height in ((900, 620), (1920, 1080), (720, 500)):
        window.resize(width, height)
        application.processEvents()
        popup = popup_rect(dialog)
        assert abs(popup.center().x() - width / 2) <= 1, (width, popup)
        assert abs(popup.center().y() - height / 2) <= 1, (height, popup)
        assert popup.left() >= 0 and popup.right() <= width
        assert popup.top() >= 0 and popup.bottom() <= height
    dialog.close()
    window._popup_engine.deleteLater()


PLAIN_POPUPS = {
    "settingsSignOutDialog": ("settingsSignOutCancel", "settingsSignOutConfirm"),
    "diagnosticsClearDialog": ("diagnosticsClearCancel", "diagnosticsClearConfirm"),
    "exportDialog": ("exportClose", "exportSave"),
    "addModelSheet": ("addModelSheetClose", "addModelSheetAdd"),
}


@pytest.mark.parametrize("language", ["en", "es", "fr", "de", "zh"])
@pytest.mark.parametrize("name", PLAIN_POPUPS)
def test_every_popup_has_the_builder_dialogs_sheet_and_margins(name, language):
    translator = Translator()
    translator.set_language(language)
    application, engine, window, _ = open_settings(translator=translator)
    dialog = window.findChild(QObject, name)
    dialog.open()
    application.processEvents()

    sheet = find_control(window, name + "Sheet")
    assert (sheet.property("color").name(), sheet.property("radius")) == ("#1e1e1c", 14)
    assert find_control(window, name + "Title").property("font").pixelSize() == 20
    assert find_control(window, name + "Seal").property("visible") is False
    cancel, confirm = (find_control(window, button) for button in PLAIN_POPUPS[name])
    assert cancel.property("tone") == "secondary"
    corner = confirm.mapToItem(sheet, QPointF(confirm.width(), confirm.height()))
    assert (corner.x(), corner.y()) == (sheet.width() - 24, sheet.height() - 24)
    assert cancel.mapToItem(sheet, QPointF(0, 0)).x() >= 24
    dialog.close()
    engine.deleteLater()


OWNER_EDGE = {"working": "#4c5c40", "tokiwa": "#2ed573", "fail": "#ec7b70", "hairline": "#2a2927"}
ACTION_BUTTONS = (
    "reviewPacket56Button",
    "reviewVerdictRecord56Button",
    "reviewReReview56Button",
    "reviewCiPrompt56Button",
    "reviewWorkerPrompt56Button",
    "reviewMerge56Button",
    "reviewReset56Button",
)


def test_gitkeeper_card_shows_who_has_it_and_one_escape_hatch():
    _, _, window, _ = open_reviews(autopilot=True)
    assert chip(window) == "up next"
    line = find_control(window, "reviewsStatusLine56")
    assert line.property("visible") is True
    assert line.property("text") == "GitKeeper reviews this next · round 2 of 3"
    assert find_control(window, "reviewsItem56").property("edge") == QColor(OWNER_EDGE["hairline"])
    assert all(find_control(window, name).property("visible") is False for name in ACTION_BUTTONS)
    more = find_control(window, "reviewMore56Button")
    assert more.property("visible") is True
    assert more.property("text") == "More"
    assert more.property("accessibleLabel") == "More for PR #56"
    assert find_control(window, "reviewsItem56").property("accessibleLabel") == (
        "PR 56, up next, GitKeeper reviews this next, round 2 of 3"
    )


def test_ci_pending_card_has_no_buttons_or_escape_hatch():
    _, _, window, _ = open_reviews(Phase.ci_pending, autopilot=True)
    assert chip(window) == "ci running"
    assert find_control(window, "reviewsStatusLine56").property("text") == (
        "Waiting for CI · 1 of 2 checks done"
    )
    assert find_control(window, "reviewsItem56").property("edge") == QColor(OWNER_EDGE["hairline"])
    assert all(find_control(window, name).property("visible") is False for name in ACTION_BUTTONS)
    assert find_control(window, "reviewMore56Button").property("visible") is False


def test_by_hand_shows_the_buttons_and_the_warning_line():
    _, _, window, _ = open_reviews(autopilot=True)
    warning = find_control(window, "reviewByHandWarning56")
    assert warning.property("visible") is False
    assert find_control(window, "reviewPacket56Button").property("visible") is False

    click(window, "reviewMore56Button")

    assert find_control(window, "reviewByHand56").property("text") == "Do it by hand"
    assert warning.property("visible") is True
    assert warning.property("text") == "GitKeeper may start on this at any moment."
    assert find_control(window, "reviewPacket56Button").property("visible") is True
    assert find_control(window, "reviewMore56Button").property("text") == "Less"

    click(window, "reviewMore56Button")

    assert warning.property("visible") is False
    assert find_control(window, "reviewPacket56Button").property("visible") is False


def test_by_hand_collapses_on_the_next_phase_change():
    from dataclasses import replace

    application, _, window, reviews = open_reviews(autopilot=True)
    click(window, "reviewMore56Button")
    assert find_control(window, "reviewPacket56Button").property("visible") is True

    reviews._store.list_active.return_value = [
        replace(reviews._store.record, phase=Phase.awaiting_verdict)
    ]
    reviews.refresh()
    application.processEvents()

    assert find_control(window, "reviewPacket56Button").property("visible") is False
    assert find_control(window, "reviewByHandWarning56").property("visible") is False
    assert find_control(window, "reviewMore56Button").property("visible") is True


@pytest.mark.parametrize(("shift", "duration"), [(0, "4 minutes"), (3, "1 minute")])
def test_running_card_hides_buttons_and_names_the_owner(monkeypatch, shift, duration):
    from dataclasses import replace
    from datetime import timedelta

    from tests.ui.test_reviews_viewmodel import live_step, set_live

    application, _, window, reviews = open_reviews(autopilot=True)
    click(window, "reviewMore56Button")
    assert find_control(window, "reviewPacket56Button").property("visible") is True
    step = live_step("fix", "opencode-go/hy4")
    started = step.started_at + timedelta(minutes=shift)
    set_live(monkeypatch, replace(step, started_at=started))
    reviews._poll_live_reviewer()
    application.processEvents()

    assert chip(window) == "fixing"
    line = find_control(window, "reviewsStatusLine56").property("text")
    assert line.startswith("hy4 is fixing 1 point from round 1 · ")
    timer = find_control(window, "reviewsTimer56").property("text")
    assert timer.startswith(f"{4 - shift}:")
    assert find_control(window, "reviewsItem56").property("edge") == QColor(OWNER_EDGE["working"])
    assert find_control(window, "reviewsItem56").property("accessibleLabel") == (
        f"PR 56, fixing, hy4 is fixing this now, {duration}"
    )
    assert all(find_control(window, name).property("visible") is False for name in ACTION_BUTTONS)
    assert find_control(window, "reviewMore56Button").property("visible") is False
    reviews._live_timer.stop()

    set_live(monkeypatch, None)
    reviews._poll_live_reviewer()
    application.processEvents()

    assert chip(window) == "up next"
    assert find_control(window, "reviewsItem56").property("accessibleLabel") == (
        "PR 56, up next, GitKeeper reviews this next, round 2 of 3"
    )
    assert all(find_control(window, name).property("visible") is False for name in ACTION_BUTTONS)
    assert find_control(window, "reviewByHandWarning56").property("visible") is False
    assert find_control(window, "reviewMore56Button").property("visible") is True

    for phase in (Phase.awaiting_verdict, Phase.review_needed):
        reviews._store.list_active.return_value = [replace(reviews._store.record, phase=phase)]
        reviews.refresh()
        application.processEvents()
        assert all(
            find_control(window, name).property("visible") is False for name in ACTION_BUTTONS
        )
        assert find_control(window, "reviewByHandWarning56").property("visible") is False
        assert find_control(window, "reviewMore56Button").property("visible") is True


@pytest.mark.parametrize(
    ("phase", "words", "button", "edge"),
    [
        (Phase.review_needed, "review needed", "reviewStart56Button", "hairline"),
        (Phase.ready_to_merge, "ready to merge", "reviewMerge56Button", "tokiwa"),
        (Phase.blocked, "blocked", "reviewReset56Button", "fail"),
    ],
)
def test_you_cards_name_their_state_and_keep_their_button_and_edge(phase, words, button, edge):
    _, _, window, _ = open_reviews(phase)

    assert chip(window) == words
    assert find_control(window, button).property("visible") is True
    assert find_control(window, "reviewsItem56").property("edge") == QColor(OWNER_EDGE[edge])
    more = find_control(window, "reviewMore56Button").property("visible")
    assert more is (phase is Phase.review_needed)


def test_a_ready_pr_is_green_and_keeps_its_orange_button():
    _, _, window, _ = open_reviews(Phase.ready_to_merge)

    assert find_control(window, "reviewsItem56").property("edge") == QColor("#2ed573")
    mark = find_control(window, "reviewsMark56Dot")
    assert mark.property("color").name() == "#2ed573"
    assert mark.property("color").alpha() > 0
    assert find_control(window, "reviewsSteps56").property("mark").name() == "#2ed573"
    assert find_control(window, "reviewMerge56Button").property("fill").name() == "#e4633f"


def test_you_card_line_and_accessible_name_name_the_owner():
    _, _, window, _ = open_reviews()

    assert find_control(window, "reviewsStatusLine56").property("text") == (
        "GitKeeper is stopped. Start it on Home, or do this by hand."
    )
    assert find_control(window, "reviewsItem56").property("accessibleLabel") == (
        "PR 56, review needed, GitKeeper is stopped. Start it on Home, or do this by hand."
    )


def test_ready_to_merge_card_says_who_approved():
    _, _, window, _ = open_reviews(Phase.ready_to_merge)

    line = find_control(window, "reviewsStatusLine56").property("text")
    assert line == "CI passed · approved in round 2"
    assert find_control(window, "reviewsItem56").property("accessibleLabel") == (
        "PR 56, ready to merge, CI passed, approved in round 2"
    )


def test_blocked_card_line_is_todays_reason():
    _, _, window, _ = open_reviews(Phase.blocked)

    reason = find_control(window, "reviewsStatusLine56")
    assert reason.property("visible") is True
    assert reason.property("text") == (
        "Blocked: CI stopped before it could test the code. Re-run the failed jobs on GitHub."
    )


@pytest.mark.parametrize(
    "stored, resolved",
    [
        (
            "checks_missing: lint, test",
            "These required checks never ran: lint, test. "
            "Compare their names in Settings with the workflow on GitHub.",
        ),
        (
            "size_cap: 624/400",
            "The fix needs about 624 lines; the limit is 400. Split the work into a second "
            "issue, or push a smaller fix yourself.",
        ),
    ],
)
def test_blocked_accessible_name_resolves_the_details(stored, resolved):
    from dataclasses import replace

    application, _, window, reviews = open_reviews(Phase.blocked)
    reviews._store.list_active.return_value = [
        replace(reviews._store.record, blocked_reason=stored)
    ]
    reviews.refresh()
    application.processEvents()

    assert find_control(window, "reviewsStatusLine56").property("text") == f"Blocked: {resolved}"
    assert resolved in find_control(window, "reviewsItem56").property("accessibleLabel")
    assert "{" not in find_control(window, "reviewsItem56").property("accessibleLabel")


def test_reviews_tab_badge_counts_only_you_cards():
    from dataclasses import replace

    application, _, window, reviews = open_reviews(autopilot=True)
    tab = find_control(window, "reviewsTabButton")
    assert tab.property("badge") == ""

    reviews._store.list_active.return_value = [
        reviews._store.record,
        replace(reviews._store.record, number=57, phase=Phase.ready_to_merge),
    ]
    reviews.refresh()
    application.processEvents()
    assert tab.property("badge") == "1"

    reviews.setAutopilotOn(False)
    reviews.refresh()
    application.processEvents()
    assert tab.property("badge") == "2"


def test_owner_chip_and_more_button_follow_the_chosen_language():
    translator = Translator()
    application, _, window, _ = open_reviews(autopilot=True, translator=translator)
    more = find_control(window, "reviewMore56Button")
    assert chip(window) == "up next"
    assert more.property("accessibleLabel") == "More for PR #56"
    translator.select_language(1)
    application.processEvents()
    assert chip(window) == "a continuación"
    assert more.property("text") == "Más"
    assert more.property("accessibleLabel") == "Más del PR #56"


def test_owner_strings_are_in_every_language():
    from gitkeeper.ui import i18n

    keys = (
        "reviews.chip.fixing",
        "reviews.chip.reviewing",
        "reviews.chip.ciRunning",
        "reviews.chip.upNext",
        "reviews.action.byHand",
        "reviews.byHandWarning",
        "reviews.owner.accessible",
        "reviews.owner.minute",
        "reviews.owner.minutes",
    )
    for code, _ in i18n.LANGUAGES:
        catalogue = i18n._CATALOGUES[code]
        assert all(catalogue.get(key, "").strip() for key in keys), code
        assert "{n}" in catalogue["reviews.owner.minutes"]
        assert "{pr}" in catalogue["reviews.owner.accessible"]
    assert i18n._CATALOGUES["es"]["reviews.chip.upNext"] != "Up next"


@pytest.mark.parametrize(
    ("code", "none", "one"),
    (
        ("en", "No open PRs", "1 open PR"),
        ("es", "No hay PR abiertos", "1 PR abierto"),
        ("fr", "Aucune PR ouverte", "1 PR ouverte"),
        ("de", "Keine offenen PRs", "1 offener PR"),
        ("zh", "没有打开的 PR", "1 个打开的 PR"),
    ),
)
def test_the_footer_counts_open_prs(code, none, one):
    for phase, text in ((Phase.done, none), (Phase.review_needed, one)):
        translator = Translator()
        translator.set_language(code)
        _, engine, window, *_ = load_main_window(phase, translator=translator)
        window.findChild(QObject, "foxPetButton").click()
        assert find_control(window, "panelQueueCount").property("text") == text
        engine.deleteLater()


def test_the_footer_follows_a_run_under_every_tab():
    application, engine, window, *_ = load_main_window(Phase.review_needed)
    window.findChild(QObject, "foxPetButton").click()
    click(window, "reviewsTabButton")
    footer = find_control(window, "panelAutopilotStatus")
    assert footer.property("text") == window._home_view_model.headline
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "repo", 58, "Title")
    try:
        deadline = time.time() + 5
        while time.time() < deadline and footer.property("text") != "Building #58 with hy4":
            QTest.qWait(50)
        assert footer.property("text") == "Building #58 with hy4"
    finally:
        live_steps.end("builder")
    font = footer.property("font")
    assert (font.pixelSize(), font.letterSpacing()) == (12, 0)
    assert font.family() == application.font().family()


def test_a_build_is_on_its_way_in_reviews_until_its_pull_request_opens():
    _, _, window, _ = open_reviews()
    section = find_control(window, "onItsWay")
    assert section.property("visible") is False
    live_steps.begin_run("builder", "build", "opencode-go/hy4", "setu-desktop", 58, "Pair by QR")
    try:
        window._home_view_model.followRun()
        QTest.qWait(50)
        assert section.property("visible") is True
        card = find_control(window, "reviewsItem56")
        below = card.mapToItem(section, QPointF(0, card.height())).y()
        assert below < 0
        texts = {
            "Title": "#58 · Pair by QR",
            "Line": "hy4 is building this one. Its PR appears here when it is done.",
            "HeadingCount": "1",
            "Timer": "0:00",
        }
        for name, text in texts.items():
            assert find_control(window, f"onItsWay{name}").property("text") == text
        steps = [find_control(window, f"onItsWayStep{n}") for n in range(4)]
        assert [s.property("text") for s in steps] == ["Build", "CI", "Review", "Merge"]
        assert [s.property("font").bold() for s in steps] == [True, False, False, False]
        assert find_control(window, "onItsWaySpin").property("running") is True
        find_control(window, "homePage").setProperty("motionPreference", "reduced")
        assert find_control(window, "onItsWaySpin").property("running") is False
        assert find_control(window, "onItsWayRow").property("accessibleLabel") == (
            "On its way, setu-desktop issue 58, Pair by QR, building with hy4, 0 minutes"
        )
    finally:
        live_steps.end("builder")
    window._home_view_model.followRun()
    QApplication.processEvents()
    assert section.property("visible") is False
