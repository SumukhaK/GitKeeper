import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from gitkeeper.relay.state import Phase
from gitkeeper.ui.viewmodels.settings import SettingsViewModel
from tests.ui.test_reviews_viewmodel import APPROVE, CHANGES, HEAD, REPO
from tests.ui.test_reviews_viewmodel import make as make_reviews


def find_visual_child(root, object_name):
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        match = find_visual_child(child, object_name)
        if match is not None:
            return match
    return None


def load_main_window(
    review_phase=Phase.done,
    reviews_available=True,
    review_worker_prompt=None,
    autopilot=False,
):
    application = QGuiApplication.instance() or QGuiApplication([])
    settings_view_model = SettingsViewModel()
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    reviews_view_model = None
    if reviews_available:
        _, reviews_view_model = make_reviews(
            review_phase, worker_prompt=review_worker_prompt, autopilot=autopilot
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
    window.show()
    application.processEvents()
    return (
        application,
        engine,
        window,
        settings_view_model,
        reviews_view_model,
    )


def test_pet_opens_and_closes_handscroll_panel():
    application, engine, window, settings_view_model, *_ = load_main_window()
    fox_button = window.findChild(QObject, "foxPetButton")
    close_button = window.findChild(QObject, "handscrollCloseButton")

    assert fox_button is not None
    assert fox_button.property("accessibleLabel") == "Open GitKeeper handscroll"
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
    assert (fox.width(), fox.height()) == (104, 104)
    fox_box = fox.mapRectToScene(fox.boundingRect())
    texts = [item for item in fox.parentItem().childItems() if item is not fox]
    assert texts
    for text in texts:
        assert not fox_box.intersects(text.mapRectToScene(text.boundingRect()))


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
    assert window.findChild(QObject, "settingsMotionPreference").property("visible") is True
    engine.deleteLater()


def find_control(window, object_name):
    visual = find_visual_child(window.contentItem(), object_name)
    return visual if visual is not None else window.findChild(QObject, object_name)


def open_reviews(phase=Phase.review_needed, **kwargs):
    application, engine, window, _, reviews = load_main_window(review_phase=phase, **kwargs)
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    window._qml_engine = engine
    window._reviews_view_model = reviews
    return application, engine, window, reviews


def click(window, object_name):
    QMetaObject.invokeMethod(find_control(window, object_name), "clicked")
    application = QGuiApplication.instance()
    application.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_reviews_page_is_first_and_exposes_named_pr_controls():
    application, _, window, _ = open_reviews()

    pages = window.findChild(QObject, "handscrollPages")
    assert pages.property("currentIndex") == 0
    assert window.findChild(QObject, "reviewsTabButton").property("text") == "Reviews"
    for object_name in (
        "reviewsItem56",
        "reviewsRepository56",
        "reviewsTitle56",
        "reviewsPhase56",
        "reviewPacket56Button",
        "reviewVerdict56Input",
        "reviewVerdictRecord56Button",
    ):
        control = find_control(window, object_name)
        assert control is not None, object_name
        assert control.property("accessibleLabel") or control.property("text"), object_name
    assert find_control(window, "reviewsRepository56").property("text").startswith(REPO)
    assert find_control(window, "reviewsTitle56").property("text") == "Add fox pet"
    assert find_control(window, "reviewsItem56").property("width") > 0


def test_copy_review_packet_refreshes_phase_and_exposes_verdict_controls():
    application, _, window, _ = open_reviews()
    click(window, "reviewPacket56Button")
    copied = application.clipboard().text()
    assert copied.startswith("Review this:\n")
    assert "Pull request #56: Add fox pet" in copied
    assert f"head {HEAD}" in copied
    assert "+ fox spirit" in copied
    assert find_control(window, "reviewCopyFeedback56").property("text") == "Copied"
    assert find_control(window, "reviewsPhase56").property("text") == "awaiting_verdict"
    assert find_control(window, "reviewVerdict56Input").property("visible") is True
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is True


def test_changes_requested_verdict_can_copy_returned_worker_prompt():
    application, _, window, _ = open_reviews(Phase.awaiting_verdict)
    find_control(window, "reviewVerdict56Input").setProperty("text", CHANGES)
    click(window, "reviewVerdictRecord56Button")
    assert find_control(window, "reviewsPhase56").property("text") == "changes_requested"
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
    assert find_control(window, "reviewsPhase56").property("text") == "ready_to_merge"
    assert find_control(window, "reviewVerdictRecord56Button").property("visible") is False
    assert find_control(window, "reviewMerge56Button").property("visible") is True
    assert find_control(window, "reviewMerge56Button").property("enabled") is True


def test_stored_worker_prompt_is_copyable_without_a_current_session_verdict():
    expected = "Fix the request stored before this session."
    application, _, window, _ = open_reviews(Phase.changes_requested, review_worker_prompt=expected)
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
    merge_sha_text = find_control(window, "reviewMergeHeadShaText").property("text")
    assert f"reviewed head SHA: {HEAD}" in merge_sha_text
    assert "unavailable" not in merge_sha_text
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
    application.processEvents()
    badge = window.findChild(QObject, "reviewWaitingBadge")
    assert badge is not None
    assert badge.property("visible") is True
    assert badge.property("accessibleLabel") == "Review waiting"
    assert window.findChild(QObject, "foxPetButton").property("activeFocusOnTab") is True


def test_autopilot_line_is_hidden_when_autopilot_is_off():
    _, _, window, _ = open_reviews()
    assert find_control(window, "autopilotBar").property("visible") is False


def test_autopilot_line_shows_status_and_pause_switch_with_text_state():
    application, _, window, reviews = open_reviews(autopilot=True)
    reviews.autopilot_status_posted.emit("#56: approved by kimi-k3.1-pro")
    application.processEvents()
    assert find_control(window, "autopilotBar").property("visible") is True
    status = find_control(window, "autopilotStatusText")
    assert status.property("text") == "Autopilot: on · #56: approved by kimi-k3.1-pro"
    switch = find_control(window, "autopilotPauseSwitch")
    assert switch.property("text") == "Pause autopilot"
    QMetaObject.invokeMethod(switch, "click")
    application.processEvents()
    assert reviews.autopilotPaused is True
    assert status.property("text").startswith("Autopilot: paused")
    assert switch.property("text") == "Resume autopilot"


def test_reviews_empty_state_and_absent_model_are_safe():
    _, _, window, _ = open_reviews(Phase.done)
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 0
    assert window.findChild(QObject, "reviewsEmptyText").property("text") == "No reviews waiting."
    _, _, window, _ = open_reviews(reviews_available=False)
    assert window.findChild(QObject, "reviewsUnavailableText").property("text") == (
        "Reviews are unavailable in this application session."
    )


def test_remote_text_components_use_plain_text_format():
    qml_directory = Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml"

    for component in ("ReviewsPage.qml",):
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
    application.processEvents()
    combo = window.findChild(QObject, "settingsMotionPreference")
    assert combo is not None
    assert combo.property("visible") is True
    engine.deleteLater()
