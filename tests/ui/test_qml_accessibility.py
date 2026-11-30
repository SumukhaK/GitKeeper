import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest

from gitkeeper.host_mode.command_broker import CommandRequest, render_request
from gitkeeper.policy.models import DEFAULT_MODEL_ID, OWNER_LADDER, ModelLadder
from gitkeeper.relay.state import Phase
from gitkeeper.ui.app import create_viewmodels
from gitkeeper.ui.viewmodels.command_approval import CommandApprovalViewModel
from gitkeeper.ui.viewmodels.settings import SettingsViewModel
from gitkeeper.ui.viewmodels.telemetry import TelemetryViewModel
from tests.fakes.fake_queue_service import FakeQueueService
from tests.ui.test_queue_viewmodel import make_item as make_queue_item
from tests.ui.test_reviews_viewmodel import APPROVE, CHANGES, HEAD, REPO
from tests.ui.test_reviews_viewmodel import make as make_reviews
from tests.ui.test_status_viewmodel import make_item as make_status_item


def find_visual_child(root, object_name):
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        match = find_visual_child(child, object_name)
        if match is not None:
            return match
    return None


def load_main_window(
    queue_items=None,
    model_ladder=None,
    review_phase=Phase.done,
    reviews_available=True,
    review_worker_prompt=None,
):
    application = QGuiApplication.instance() or QGuiApplication([])
    queue_items = queue_items or [make_queue_item(42)]
    queue_pr_items = {item.pr_number: item for item in queue_items if item.pr_number != 42}
    service = FakeQueueService(
        items={
            42: make_status_item(),
            43: make_status_item(
                pr_number=43,
                current_head_sha="sha-43-ready",
                check_state="passed",
                state="ready",
                remote_labels=[],
            ),
            **queue_pr_items,
        },
        queue_items=queue_items,
    )
    status_view_model, queue_view_model = create_viewmodels(service)
    settings_view_model = SettingsViewModel(model_ladder=model_ladder)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("appStatusViewModel", status_view_model)
    context.setContextProperty("appQueueViewModel", queue_view_model)
    context.setContextProperty("appSettingsViewModel", settings_view_model)
    context.setContextProperty("appTelemetryViewModel", TelemetryViewModel(None))
    reviews_view_model = None
    if reviews_available:
        _, reviews_view_model = make_reviews(review_phase, worker_prompt=review_worker_prompt)
        reviews_view_model.refresh()
        context.setContextProperty("appReviewsViewModel", reviews_view_model)
    approval_view_model = CommandApprovalViewModel()
    context.setContextProperty("appCommandApprovalViewModel", approval_view_model)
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
        status_view_model,
        queue_view_model,
        settings_view_model,
        reviews_view_model,
        approval_view_model,
    )


def test_pet_opens_and_closes_handscroll_panel():
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )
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
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )

    window.requestActivate()
    QTest.keyClick(window, Qt.Key.Key_Tab)
    application.processEvents()
    assert window.activeFocusItem().objectName() == "foxPetButton"
    QTest.keyClick(window, Qt.Key.Key_Space)
    application.processEvents()

    assert window.property("panelVisible") is True
    engine.deleteLater()


@pytest.mark.parametrize("motion_preference", ["reduced", "disabled"])
def test_motion_preferences_keep_pet_and_controls_available(motion_preference):
    queued = make_queue_item(42)
    blocked = make_queue_item(44)
    blocked.state = "blocked"
    running = make_queue_item(45)
    running.state = "running"
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window([queued, blocked, running])
    )
    fox_button = window.findChild(QObject, "foxPetButton")
    queue_button = window.findChild(QObject, "queueTabButton")

    assert window.setProperty("motionPreference", motion_preference)
    assert fox_button.property("visible") is True
    fox_button.click()
    application.processEvents()

    assert window.property("panelVisible") is True
    assert queue_button.property("visible") is True
    queue_button.click()
    application.processEvents()
    assert window.findChild(QObject, "queueItemsText").property("visible") is True
    assert window.findChild(QObject, "queuePauseResumeButton").property("visible") is True
    queue_list = window.findChild(QObject, "queueControlList")
    assert find_visual_child(queue_list, "queueRetryButton_44").property("visible") is True
    assert find_visual_child(queue_list, "queueCancelButton_45").property("visible") is True
    window.findChild(QObject, "statusTabButton").click()
    assert window.findChild(QObject, "statusStateText").property("visible") is True
    window.findChild(QObject, "settingsTabButton").click()
    assert window.findChild(QObject, "settingsWorkerEnabledCheckBox").property("visible") is True
    window.findChild(QObject, "telemetryTabButton").click()
    assert window.findChild(QObject, "telemetryEventsText").property("visible") is True
    engine.deleteLater()


def test_status_and_queue_pages_render_textual_state():
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )
    status_text = window.findChild(QObject, "statusStateText")
    repository_text = window.findChild(QObject, "statusRepositoryText")
    worker_state_text = window.findChild(QObject, "workerStateText")
    last_update_text = window.findChild(QObject, "lastUpdateText")
    queue_text = window.findChild(QObject, "queueItemsText")
    queue_button = window.findChild(QObject, "queueTabButton")
    status_button = window.findChild(QObject, "statusTabButton")
    stack = window.findChild(QObject, "handscrollPages")

    assert status_text is not None
    assert status_text.property("text") == "Queued"
    assert status_text.property("accessibleLabel") == "Queued"
    assert repository_text is not None
    assert worker_state_text.property("text") == "Local worker: queued"
    assert last_update_text.property("text") == "Last update: 2026-11-20T00:00:00+00:00"
    assert queue_text is not None
    assert queue_text.property("text") == "PR #42 - deterministic_check_failure - attempt 1"
    assert queue_button.property("accessibleLabel") == "Show queue"
    assert status_button.property("accessibleLabel") == "Show PR status"

    queue_button.click()
    assert stack.property("currentIndex") == 2
    status_button.click()
    assert stack.property("currentIndex") == 1
    application.processEvents()
    engine.deleteLater()


def test_queue_controls_are_accessible_and_update_only_after_service_refresh():
    queued = make_queue_item(42)
    blocked = make_queue_item(44)
    blocked.state = "blocked"
    running = make_queue_item(45)
    running.state = "running"
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window([queued, blocked, running])
    )
    window.findChild(QObject, "foxPetButton").click()
    window.findChild(QObject, "queueTabButton").click()
    application.processEvents()

    pause_resume = window.findChild(QObject, "queuePauseResumeButton")
    queue_list = window.findChild(QObject, "queueControlList")
    retry = find_visual_child(queue_list, "queueRetryButton_44")
    cancel = find_visual_child(queue_list, "queueCancelButton_45")

    assert pause_resume is not None
    assert pause_resume.property("text") == "Pause"
    assert retry is not None
    assert cancel is not None
    queue_source = (
        Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml" / "QueuePage.qml"
    ).read_text(encoding="utf-8")
    assert "Pause local worker queue" in queue_source
    assert 'Accessible.name: "Retry PR #"' in queue_source
    assert 'Accessible.name: "Cancel worker for PR #"' in queue_source

    pause_resume.click()
    application.processEvents()
    assert queue_view_model.is_paused is True

    retry.click()
    cancel = find_visual_child(queue_list, "queueCancelButton_45")
    cancel.click()
    application.processEvents()
    states = {item["pr_number"]: item["state"] for item in queue_view_model.items}
    assert states[44] == "queued"
    assert states[45] == "blocked"
    engine.deleteLater()


def test_handscroll_exposes_settings_and_manual_feedback_controls():
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    feedback_input = window.findChild(QObject, "feedbackTextInput")
    feedback_sha = window.findChild(QObject, "feedbackHeadShaInput")
    submit_feedback = window.findChild(QObject, "feedbackSubmitButton")
    settings_button = window.findChild(QObject, "settingsTabButton")
    settings_model_input = window.findChild(QObject, "settingsModelIdInput")
    settings_model_picker = window.findChild(QObject, "settingsModelPicker")
    settings_model_suggestion = window.findChild(QObject, "settingsModelSuggestion")
    settings_motion_combo = window.findChild(QObject, "settingsMotionPreference")

    assert feedback_input is not None
    assert feedback_sha.property("text") == "abc123"
    assert submit_feedback is not None
    assert settings_button is not None
    assert settings_model_input is not None
    assert settings_model_input.property("text") == ""
    assert settings_model_picker.property("count") == 0
    assert settings_model_suggestion.property("text") == ""
    assert settings_motion_combo is not None

    settings_button.click()
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 3
    engine.deleteLater()


def test_feedback_can_select_a_ready_pr_outside_the_repair_queue():
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    pr_number_input = window.findChild(QObject, "feedbackPrNumberInput")
    load_pr_button = window.findChild(QObject, "feedbackLoadPrButton")
    assert pr_number_input is not None
    assert load_pr_button is not None

    pr_number_input.setProperty("text", "43")
    load_pr_button.click()
    application.processEvents()

    assert status_view_model.pr_number == 43
    assert status_view_model.current_sha == "sha-43-ready"
    assert window.findChild(QObject, "feedbackHeadShaInput").property("text") == "sha-43-ready"
    assert queue_view_model.items[0]["pr_number"] == 42
    engine.deleteLater()


def test_handscroll_includes_local_telemetry_and_retention_controls():
    application, engine, window, status_view_model, queue_view_model, settings_view_model, *_ = (
        load_main_window()
    )
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    telemetry_button = window.findChild(QObject, "telemetryTabButton")
    assert telemetry_button is not None
    telemetry_button.click()
    application.processEvents()
    events_text = window.findChild(QObject, "telemetryEventsText")
    retention_input = window.findChild(QObject, "telemetryRetentionDays")
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 4
    assert events_text.property("text") == "Telemetry service unavailable."
    assert retention_input.property("value") == 90
    engine.deleteLater()


def test_remote_text_components_use_plain_text_format():
    qml_directory = Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml"

    for component in ("PRStatusPage.qml", "QueuePage.qml", "ReviewsPage.qml"):
        component_path = qml_directory / component
        assert component_path.is_file(), f"Missing QML component: {component}"
        source = component_path.read_text(encoding="utf-8")
        assert "textFormat: Text.PlainText" in source


def find_control(window, object_name):
    visual = find_visual_child(window.contentItem(), object_name)
    return visual if visual is not None else window.findChild(QObject, object_name)


def open_reviews(phase=Phase.review_needed, **kwargs):
    application, engine, window, *_, reviews, _ = load_main_window(review_phase=phase, **kwargs)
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


def test_reviews_empty_state_and_absent_model_are_safe():
    _, _, window, _ = open_reviews(Phase.done)
    assert window.findChild(QObject, "handscrollPages").property("currentIndex") == 0
    assert window.findChild(QObject, "reviewsEmptyText").property("text") == "No reviews waiting."
    _, _, window, _ = open_reviews(reviews_available=False)
    assert window.findChild(QObject, "reviewsUnavailableText").property("text") == (
        "Reviews are unavailable in this application session."
    )


def make_command_request(pr_number=42):
    return CommandRequest(
        executable="py",
        cwd=str(Path(__file__).parents[2]),
        repository="SumukhaK/GitKeeper",
        pr_number=pr_number,
        starting_sha="a" * 40,
        purpose="Apply the repair for the failed deterministic check",
        argv=("py", "-m", "pytest", "-q"),
        environment_names=("PYTHONPATH",),
    )


def present_pending_command(approval_view_model, pr_number=42):
    request = make_command_request(pr_number)
    return request, approval_view_model.show(request.digest, render_request(request))


def test_command_approval_dialog_stays_hidden_until_a_command_is_pending():
    application, engine, window, *_, approval_view_model = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    dialog = window.findChild(QObject, "commandApprovalDialog")
    assert approval_view_model.status == "idle"
    assert dialog is not None
    assert dialog.property("visible") is False
    assert (
        window.findChild(QObject, "commandApprovalStatusText").property("text")
        == "No command is waiting for review."
    )
    engine.deleteLater()


def test_command_approval_dialog_shows_every_rendered_line_before_a_decision():
    application, engine, window, *_, approval_view_model = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    request, rendered = present_pending_command(approval_view_model)
    application.processEvents()

    details = window.findChild(QObject, "commandApprovalDetails")
    approve = window.findChild(QObject, "commandApprovalApproveButton")
    deny = window.findChild(QObject, "commandApprovalDenyButton")
    subject = window.findChild(QObject, "commandApprovalSubjectText")

    assert window.findChild(QObject, "commandApprovalDialog").property("visible") is True
    assert details.property("text") == "\n".join(rendered.lines)
    assert f"Request digest: {request.digest}" in details.property("text")
    assert "SumukhaK/GitKeeper #42" in subject.property("text")
    assert approve.property("text") == "Approve once"
    assert deny.property("text") == "Deny"
    assert approve.property("activeFocusOnTab") is True
    assert deny.property("activeFocusOnTab") is True
    assert approve.property("enabled") is True
    assert deny.property("enabled") is True
    assert (
        window.findChild(QObject, "commandApprovalStatusText").property("text")
        == "Review the exact command below before it runs."
    )
    engine.deleteLater()


def test_command_approval_dialog_reports_only_the_clicked_decision():
    application, engine, window, *_, approval_view_model = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    present_pending_command(approval_view_model)
    application.processEvents()
    window.findChild(QObject, "commandApprovalDenyButton").click()
    application.processEvents()

    assert approval_view_model.status == "denied"
    assert (
        window.findChild(QObject, "commandApprovalStatusText").property("text")
        == "Denied. The command was not run."
    )
    assert window.findChild(QObject, "commandApprovalDialog").property("visible") is False

    approval_view_model.reset()
    present_pending_command(approval_view_model)
    application.processEvents()
    window.findChild(QObject, "commandApprovalApproveButton").click()
    application.processEvents()

    assert approval_view_model.status == "queued-for-execution"
    assert (
        window.findChild(QObject, "commandApprovalStatusText").property("text")
        == "Approved once. Waiting for the worker to report the result."
    )
    engine.deleteLater()


@pytest.mark.parametrize("motion_preference", ["reduced", "disabled"])
def test_command_approval_keeps_details_and_controls_without_motion(motion_preference):
    application, engine, window, *_, approval_view_model = load_main_window()
    approval_view_model.set_motion_preference(motion_preference)
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    present_pending_command(approval_view_model)
    application.processEvents()

    assert window.findChild(QObject, "commandApprovalPulse").property("visible") is False
    assert window.findChild(QObject, "commandApprovalDetails").property("visible") is True
    assert window.findChild(QObject, "commandApprovalApproveButton").property("visible") is True
    assert window.findChild(QObject, "commandApprovalDenyButton").property("visible") is True
    engine.deleteLater()


def test_command_approval_details_are_read_only_plain_text():
    source = (
        Path(__file__).parents[2] / "src" / "gitkeeper" / "ui" / "qml" / "CommandApprovalDialog.qml"
    ).read_text(encoding="utf-8")

    assert "readOnly: true" in source
    assert "textFormat: TextEdit.PlainText" in source
    assert "Accessible.name: text" in source


def test_settings_handscroll_exposes_the_local_model_ladder():
    ladder = ModelLadder.from_ids(OWNER_LADDER, active=DEFAULT_MODEL_ID)
    application, engine, window, *_ = load_main_window(model_ladder=ladder)
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()

    picker = window.findChild(QObject, "settingsModelPicker")
    suggestion = window.findChild(QObject, "settingsModelSuggestion")
    input_field = window.findChild(QObject, "settingsModelIdInput")

    assert picker is not None
    assert picker.property("count") == len(OWNER_LADDER)
    assert picker.property("currentIndex") == 0
    assert picker.property("enabled") is False
    assert input_field.property("text") == DEFAULT_MODEL_ID
    assert input_field.property("readOnly") is True
    assert "opencode/glm-5.3" in suggestion.property("text")
    assert "owner confirms" in suggestion.property("text")
    assert window.findChild(QObject, "settingsModelSuggestionButton") is None


def test_settings_page_has_no_remote_config_publication_controls():
    application, engine, window, *_ = load_main_window()
    window.findChild(QObject, "foxPetButton").click()
    application.processEvents()
    window.findChild(QObject, "settingsTabButton").click()
    application.processEvents()

    for object_name in (
        "settingsWorkerEnabledCheckBox",
        "settingsWorkerGateText",
        "settingsPublishButton",
        "settingsConfigPrText",
        "settingsValidationText",
        "settingsPublicationErrorText",
    ):
        assert window.findChild(QObject, object_name) is None, object_name

    assert window.findChild(QObject, "settingsMotionPreference") is not None
    engine.deleteLater()
