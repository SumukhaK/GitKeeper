import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from gitkeeper.relay.state import Phase
from tests.ui.test_qml_accessibility import click, find_control, open_reviews


def test_confirm_dialog_facts_have_twelve_pixels_between_them():
    _, engine, window, _ = open_reviews(Phase.ready_to_merge)
    try:
        click(window, "reviewMerge56Button")
        dialog = find_control(window, "reviewMergeDialog")
        assert dialog.property("visible") is True

        first = find_control(window, "reviewMergeDialogChange").parent()
        second = find_control(window, "reviewMergeDialogReview").parent()
        gap = second.property("y") - (first.property("y") + first.property("height"))
        assert gap == 12
    finally:
        engine.deleteLater()
