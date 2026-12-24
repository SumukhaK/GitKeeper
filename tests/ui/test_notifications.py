from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.notifications import Notifier
from gitkeeper.ui.viewmodels.home_snapshot import read_snapshot

NOW = datetime(2026, 12, 18, 17, 8, tzinfo=timezone.utc)
REPO = "SumukhaK/GitKeeper"
REVIEW, BUILD = ("opencode-go/step-5",), ("opencode-go/hy4",)


@pytest.fixture
def desk(tmp_path):
    """A GitKeeper on one store file: it can be started again, and it keeps what it sent."""
    with_store = SimpleNamespace(sent=[], store=RelayStore(tmp_path / "relay.sqlite3"))

    def look():
        reading = (lambda _: (REVIEW, BUILD), NOW, NOW)
        with_store.notifier.look(read_snapshot(with_store.store, *reading))
        return with_store.sent

    def start(language="en"):
        translator = Translator()
        translator.set_language(language)
        with_store.notifier = Notifier(translator.text)
        with_store.notifier.wanted.connect(with_store.sent.append)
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
