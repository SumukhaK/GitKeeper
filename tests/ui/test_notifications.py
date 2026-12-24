import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject
from PySide6.QtGui import QAccessible
from test_qml_accessibility import find_control, load_main_window, show_section

from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.notifications import Notifier
from gitkeeper.ui.viewmodels.home_snapshot import read_snapshot

NOW = datetime(2026, 12, 18, 17, 8, tzinfo=timezone.utc)
REPO = "SumukhaK/GitKeeper"
REVIEW, BUILD = ("opencode-go/step-5", "opencode-go/glm-5.3-flash"), ("opencode-go/hy4",)


@pytest.fixture
def desk(tmp_path):
    """A GitKeeper on one store file: it can be started again, and it keeps what it sent."""
    with_store = SimpleNamespace(sent=[], store=RelayStore(tmp_path / "relay.sqlite3"), now=NOW)

    def look():
        reading = (lambda _: (REVIEW, BUILD), with_store.now, with_store.now)
        with_store.notifier.look(read_snapshot(with_store.store, *reading))
        return with_store.sent

    def start(language="en"):
        translator = Translator()
        translator.set_language(language)
        with_store.notifier = Notifier(translator.text)
        with_store.notifier.wanted.connect(lambda text, *_: with_store.sent.append(text))
        return look()

    def pull(number, phase, sha="a", reason=None):
        with_store.store.put(PrRecord(REPO, number, sha * 40, phase, 0, 0, None, reason, "Fox"))

    with_store.look, with_store.start, with_store.pull = look, start, pull
    yield with_store
    with_store.store.close()


def test_a_ready_pull_request_is_told_once(desk):
    desk.pull(606, Phase.review_needed)
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    desk.store.set_last_model(REPO, 606, REVIEW[0])

    desk.look()
    assert desk.look() == ["#606 is ready to merge\nCI passed and step-5 approved it."]


def test_an_approval_without_a_review_model_names_nobody(desk):
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    desk.store.set_last_model(REPO, 606, BUILD[0])  # It fixed the PR; it didn't approve it.

    assert desk.look() == ["#606 is ready to merge\nCI passed and the review approved it."]


def test_a_new_commit_that_is_ready_again_is_told_again(desk):
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    desk.look()
    desk.pull(606, Phase.ci_pending, sha="b")
    assert len(desk.look()) == 1
    desk.pull(606, Phase.ready_to_merge, sha="b")

    assert len(desk.look()) == 2


def test_a_blocked_pull_request_is_told_once_with_its_reason(desk):
    desk.start()
    desk.pull(309, Phase.blocked, reason="size_cap: 612/400")

    desk.look()
    (text,) = desk.look()
    title, reason = text.split("\n")
    assert title == "#309 is blocked"
    assert "612" in reason and "400" in reason


def test_a_failed_build_is_told_once_and_again_after_the_next_start(desk):
    desk.start()
    failure = "hy4: Out of time\nTraceback"
    desk.store.record_event(REPO, 58, "builder_failed", failure, at=NOW)
    desk.look()
    assert desk.look() == ["The build of #58 stopped\nhy4: Out of time"]

    desk.store.record_event(REPO, 58, "builder_start", "feature/58", at=NOW)
    assert len(desk.look()) == 1
    desk.store.record_event(REPO, 58, "builder_failed", failure, at=NOW)
    assert len(desk.look()) == 2


def test_a_build_without_a_commit_is_told_once_and_a_build_the_owner_stopped_never(desk):
    desk.start()
    ending = (
        "no commit: The SDK field is missing.\nhy4: I looked around.\n\nThe SDK field is missing."
    )
    desk.store.record_event(REPO, 58, "builder_no_commit", ending, at=NOW)
    desk.look()
    told = ["The build of #58 stopped\nno commit: The SDK field is missing."]
    assert desk.look() == told

    desk.store.record_event(REPO, 58, "builder_start", "feature/58", at=NOW)
    desk.look()
    desk.store.record_event(REPO, 58, "builder_stopped", "Stopped by you", at=NOW)
    assert desk.look() == told


def test_nothing_that_was_already_true_is_told_at_a_start(desk):
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    desk.pull(309, Phase.blocked, reason="asks_missing")
    desk.store.record_event(REPO, 58, "builder_failed", "Out of time", at=NOW)
    assert len(desk.look()) == 3

    assert len(desk.start()) == 3  # The second GitKeeper on the same store file.
    assert len(desk.look()) == 3


def test_a_read_that_failed_changes_nothing(desk):
    desk.pull(606, Phase.ready_to_merge)
    desk.start()
    desk.notifier.look(None)

    assert desk.look() == []


def test_with_the_setting_off_nothing_is_told_or_saved_up(desk):
    desk.store.set_setting("notify.windows", "false")
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    desk.store.record_event(REPO, 58, "builder_failed", "Out of time", at=NOW)
    assert desk.look() == []

    desk.store.set_setting("notify.windows", "true")
    assert desk.look() == []


def test_the_text_is_in_the_chosen_language(desk):
    desk.start("de")
    desk.pull(606, Phase.ready_to_merge)

    assert desk.look()[0].startswith("#606 ist bereit zum Mergen\nDie CI ist grün")


HOUR = timedelta(hours=1)


def rest(desk, *models, until):
    for minutes, model in enumerate(models):
        desk.store.rest_model(model, until + timedelta(minutes=minutes))


def limit_text(models, back):
    return (
        f"Every {models} model is at its limit\nGitKeeper carries on at {back.astimezone():%H:%M}."
    )


@pytest.mark.parametrize(("role", "models"), [("review", REVIEW), ("build", BUILD)])
def test_a_resting_list_is_told_once_per_rest(desk, role, models):
    desk.store.set_setting("notify.limits", "true")
    desk.start()
    rest(desk, *models, until=NOW + HOUR)
    for _ in range(11):
        assert desk.look() == [limit_text(role, NOW + HOUR)]

    desk.now = NOW + 2 * HOUR  # They are back.
    assert len(desk.look()) == 1
    rest(desk, *models, until=NOW + 3 * HOUR)
    assert desk.look()[1:] == [limit_text(role, NOW + 3 * HOUR)]


def test_a_list_with_a_model_left_is_not_at_its_limit(desk):
    desk.store.set_setting("notify.limits", "true")
    desk.start()
    rest(desk, REVIEW[0], until=NOW + HOUR)

    assert desk.look() == []


def test_a_rest_that_had_already_begun_is_not_told_at_a_start(desk):
    desk.store.set_setting("notify.limits", "true")
    rest(desk, *REVIEW, until=NOW + HOUR)
    desk.start()

    assert desk.look() == []


@pytest.mark.parametrize("saved", [None, "false"])
def test_a_limit_is_not_told_unless_the_owner_asked_for_it(desk, saved):
    if saved is not None:
        desk.store.set_setting("notify.limits", saved)
    desk.start()
    rest(desk, *REVIEW, *BUILD, until=NOW + HOUR)

    assert desk.look() == []


def test_limits_are_told_with_the_other_notifications_off(desk):
    desk.store.set_setting("notify.windows", "false")
    desk.store.set_setting("notify.limits", "true")
    desk.start()
    desk.pull(606, Phase.ready_to_merge)
    rest(desk, *BUILD, until=NOW + HOUR)

    assert desk.look() == [limit_text("build", NOW + HOUR)]


def open_window(**kwargs):
    notifier = Notifier(Translator().text)
    application, engine, window, settings, reviews = load_main_window(
        notifier=notifier, review_phase=Phase.ready_to_merge, **kwargs
    )
    pages = window.findChild(QObject, "handscrollPages")
    return SimpleNamespace(
        notifier=notifier,
        application=application,
        engine=engine,
        window=window,
        settings=settings,
        reviews=reviews,
        page=lambda: pages.property("currentIndex"),
    )


def test_a_notification_opens_reviews_on_its_pull_request_or_home():
    ui = open_window()
    item = ui.reviews.items[0]

    ui.notifier.opened.emit(item["repository"], item["pr_number"])
    assert ui.window.property("panelVisible") is True
    assert ui.page() == 1
    assert ui.reviews.focusPr == f"{item['repository']}#{item['pr_number']}"

    ui.notifier.opened.emit("", 0)
    assert ui.page() == 0
    ui.engine.deleteLater()


def test_what_the_owner_is_looking_at_is_not_told(desk):
    ui = open_window()
    ui.window.requestActivate()
    ui.application.processEvents()
    desk.start()
    ui.notifier.seen_page_changed.connect(
        lambda: desk.notifier.setProperty("seenPage", ui.notifier.seenPage)
    )
    ui.notifier.opened.emit("", 0)  # Home, in the active window.
    desk.store.record_event(REPO, 58, "builder_failed", "Out of time", at=NOW)
    assert desk.look() == []
    desk.pull(606, Phase.ready_to_merge)
    assert len(desk.look()) == 1

    ui.window.findChild(QObject, "reviewsTabButton").click()
    desk.pull(607, Phase.ready_to_merge)
    assert len(desk.look()) == 1

    ui.window.hide()
    ui.application.processEvents()
    desk.pull(608, Phase.ready_to_merge)
    assert len(desk.look()) == 2
    ui.engine.deleteLater()


def test_each_switch_is_saved_and_named():
    ui = open_window()
    ui.window.setProperty("panelVisible", True)
    ui.window.findChild(QObject, "settingsTabButton").click()
    show_section(ui.window, "notifications")
    saved = ui.settings._store.settings
    for key, start, name in (
        ("notify.windows", True, "Windows notifications"),
        ("notify.limits", False, "Tell me when every model hits its limit"),
    ):
        switch = find_control(ui.window, key)
        assert switch.property("checked") is start
        spoken = QAccessible.queryAccessibleInterface(switch).text(QAccessible.Text.Name)
        assert spoken == name
        switch.toggle()
        switch.toggled.emit()
        assert switch.property("checked") is not start
        assert saved[key] == ("false" if start else "true")
    ui.engine.deleteLater()


def test_a_switch_that_cannot_be_saved_goes_back(monkeypatch):
    ui = open_window()
    ui.window.setProperty("panelVisible", True)
    ui.window.findChild(QObject, "settingsTabButton").click()
    show_section(ui.window, "notifications")

    def locked(*_):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(ui.settings._store, "set_setting", locked)
    switch = find_control(ui.window, "notify.windows")
    switch.toggle()
    switch.toggled.emit()

    assert switch.property("checked") is True
    ui.engine.deleteLater()
