"""Every page and popup of the app: how to bring it up and what it must look like."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtQml import QQmlExpression, qmlContext
from PySide6.QtTest import QTest

from gitkeeper.relay.opencode import RunResult, RunUsage
from gitkeeper.relay.run_archive import record_run
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel
from gitkeeper.ui.viewmodels.queue import QueueViewModel
from gitkeeper.ui.viewmodels.settings import SetupViewModel
from tests.ui.test_qml_accessibility import (
    QUOTA,
    QuotaProvider,
    click,
    load_main_window,
    next_task_card_task,
    press,
    show_next_task,
    show_section,
)
from tests.ui.test_queue_viewmodel import A, B, GitHub

WIDTH, HEIGHT = 1280, 800
NOW = datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc)
CONFIRM_DIALOG = "ConfirmDialog"
# What a popup must keep away from its edge; boxes and lines may touch it.
CONTENT = ("QQuickText", "QQuickTextInput", "QQuickTextEdit", "QQuickAbstractButton")
LADDERS = (("opencode-go/kimi-k3.1-pro",), ("opencode-go/glm-5.3",))


@dataclass(frozen=True)
class Screen:
    name: str
    qml: tuple[str, ...]  # files under src/gitkeeper/ui/qml; the last one is what the screen shows
    design: str  # a picture in docs/design/final/, or CONFIRM_DIALOG
    show: Callable[[QObject], None]


def drawn(item):
    """Where the item draws, in its own pixels: words can run out of a text that doesn't clip."""
    box = QRectF(0, 0, item.width(), item.height())
    if not item.inherits("QQuickText") or item.clip():
        return box
    wide, high = item.property("contentWidth"), item.property("contentHeight")
    if wide <= item.width() and high <= item.height():
        return box
    # PySide can't read this property itself. 1 is left, 2 is right and 4 is the middle.
    context = qmlContext(item)  # A text that Qt made itself, as in a plain Button, has none.
    rule = context and QQmlExpression(context, item, "effectiveHorizontalAlignment")
    asked = rule.evaluate()[0] if rule else 1
    before = {2: 1, 4: 0.5}.get(asked, 0)
    return box.united(QRectF((item.width() - wide) * before, 0, wide, high))


def shown(item, clip):
    """Each visible item below this one, with the part of the window it can be seen in."""
    for child in item.childItems():
        if child.isVisible() and child.opacity() > 0:
            seen = child.mapRectToScene(drawn(child)).intersected(clip)
            yield child, seen
            yield from shown(child, seen if child.clip() else clip)


def measured_popup(window):
    """Where the open popup is and how far its text and buttons stay from its edges, in pixels."""
    everywhere = QRectF(0, 0, window.width(), window.height())
    for popup, at in shown(window.contentItem(), everywhere):
        if not popup.inherits("QQuickPopupItem"):
            continue
        boxes, inside = {popup: at}, QRectF()
        for item, box in shown(popup, at):
            boxes[item] = box
            if any(item.inherits(kind) for kind in CONTENT):
                around = item.parentItem()
                whole = boxes[around]
                small = whole.width() < at.width() and whole.height() < at.height()
                # A seal is a letter in a box: the box counts. The colour behind a row doesn't.
                sealed = small and around.inherits("QQuickRectangle")
                inside = inside.united(whole if sealed else box)
        if inside.isNull():
            return None
        left, top = inside.x() - at.x(), inside.y() - at.y()
        right, bottom = at.right() - inside.right(), at.bottom() - inside.bottom()
        return {
            "at": [round(number) for number in at.getRect()],
            "margins": [round(number) for number in (left, top, right, bottom)],
        }
    return None


def open_app(folder, setup=False):
    """The real window on made-up data, every clock at NOW. Returns the window and its clean-up."""
    store, translator = RelayStore(folder / "relay.sqlite3"), Translator()
    store.put(
        PrRecord("o/setu", 56, "a" * 40, Phase.ready_to_merge, 1, 0, "a" * 40, None, "Add fox")
    )
    for source, code, number, detail in (
        ("review", "review.failing", 7, "timeout"),
        ("build", "builder.failed", 58, "Traceback\nWorkspaceError: disk full"),
    ):
        about = {"repository": "o/setu", "number": number, "at": NOW}
        store.record_problem(source, "stopped", code, "", detail, **about)
    result = RunResult("An approval", "none", "", RunUsage(17_000, 1_000, 0, 0, 0, 0.02))
    record_run(store, "review", "o/setu", 58, "go/hy4", ["opencode"], result, NOW, NOW)
    problems = ProblemsViewModel(store, translator, logs=folder / "logs", now=lambda: NOW)
    problems.refresh()
    queue_model = QueueViewModel(
        (A, B),
        GitHub(),
        lambda: RelayStore(folder / "relay.sqlite3"),
        now=lambda: NOW,
        run_async=False,
    )
    first_start = SetupViewModel(folder / "config.toml") if setup else None
    application, engine, window, settings_model, _ = load_main_window(
        review_phase=Phase.ready_to_merge,
        setup_view_model=first_start,
        translator=translator,
        home_store=store,
        quota_provider=QuotaProvider(QUOTA),
        quota_ladders=LADDERS,
        problems=problems,
        queue_view_model=queue_model,
    )
    settings_model._store, settings_model._logs = store, folder / "logs"
    settings_model.set_motion_preference("reduced")
    home_model = window._home_view_model
    home_model._state = "working"
    home_model._now, home_model._utcnow = lambda: NOW.replace(tzinfo=None), lambda: NOW
    home_model._entries = []
    home_model.append("INFO", "#56: reviewing with kimi-k3.1-pro")
    home_model.refreshQuota()
    window.resize(WIDTH, HEIGHT)
    window._problems = problems
    window._kept = (queue_model, first_start)  # QML does not own what it shows.
    if not setup:
        show_next_task(window, next_task_card_task())

    def close():
        engine.deleteLater()
        # Gone before the store closes: a late answer of a thread would still be drawn from it.
        application.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        application.processEvents()
        store.close()

    return window, close


def home(window):
    window.setProperty("panelVisible", True)


def reviews(window):
    click(window, "reviewsTabButton")


def queue(window):
    QTest.keyClick(window, Qt.Key.Key_Q, Qt.ControlModifier | Qt.ShiftModifier)


def diagnostics(window):
    QTest.keyClick(window, Qt.Key.Key_L, Qt.ControlModifier | Qt.ShiftModifier)


def setup(window):
    """It covers the window by itself on the first start."""


def settings(section, button=None):
    def show(window):
        click(window, "settingsTabButton")
        show_section(window, section)
        if button:
            click(window, button)

    return show


def merge(window):
    reviews(window)
    click(window, "reviewMerge56Button")


def start_builder(window):
    press(window, "builderCard", "Start")


def details(window):
    window._problems.open(0)


export = settings("diagnostics", "diagnosticsSettingsExport")
MODELS = ("SettingsPage.qml", "settings/ModelsSection.qml")
REPOSITORIES = ("settings/RepositoriesSection.qml",)
GENERAL = ("settings/GeneralSection.qml",)
ADD_MODEL = ("settings/AddModelSheet.qml",)
REST = "settings-rest.png"
PLAIN = ("GkDialog.qml",)
SCREENS = (
    Screen("home", ("HomePage.qml",), "home.png", home),
    Screen("reviews", ("ReviewsPage.qml",), "reviews.png", reviews),
    Screen("queue", ("QueuePage.qml",), "queue.png", queue),
    Screen("diagnostics", ("DiagnosticsPage.qml",), "queue.png", diagnostics),
    Screen("setup", ("SetupPage.qml",), REST, setup),
    Screen("settings-models", MODELS, "settings-models.png", settings("models")),
    Screen("settings-repositories", REPOSITORIES, REST, settings("repositories")),
    Screen(
        "settings-notifications", ("NotificationSettings.qml",), REST, settings("notifications")
    ),
    Screen("settings-general", GENERAL, REST, settings("general")),
    Screen("settings-diagnostics", ("DiagnosticsSettings.qml",), REST, settings("diagnostics")),
    Screen("start-builder", ("BuilderDialog.qml",), CONFIRM_DIALOG, start_builder),
    Screen("merge", ("ConfirmDialog.qml",), CONFIRM_DIALOG, merge),
    Screen("details", ("ProblemSheet.qml",), "details.png", details),
    Screen("export", ("ExportDialog.qml",), CONFIRM_DIALOG, export),
    Screen("add-review-model", ADD_MODEL, CONFIRM_DIALOG, settings("models", "settingsReviewAdd")),
    Screen("add-build-model", ADD_MODEL, CONFIRM_DIALOG, settings("models", "settingsWorkerAdd")),
    Screen("sign-out", PLAIN, CONFIRM_DIALOG, settings("general", "settingsSignOut")),
    Screen("clear-diagnostics", PLAIN, CONFIRM_DIALOG, settings("diagnostics", "diagnosticsClear")),
)
