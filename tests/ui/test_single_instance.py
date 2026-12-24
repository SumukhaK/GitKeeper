import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sqlite3
import subprocess
import sys
import time
from unittest.mock import Mock

import pytest

import gitkeeper.__main__ as entrypoint
from gitkeeper.ui import single_instance
from gitkeeper.ui.single_instance import SingleInstance, Start

# A whole first copy: it takes the folder, listens, and says on stdout what happened.
FIRST = """
import sys, time
from pathlib import Path
from PySide6.QtCore import QCoreApplication, QTimer
from gitkeeper.ui.single_instance import SingleInstance
first = SingleInstance(Path(sys.argv[1]))
print(first.claim().name, flush=True)
mode = sys.argv[2]
if mode == "crash":
    import os
    os._exit(1)
if mode == "silent":
    time.sleep(60)
if mode == "closing":
    time.sleep(1)
    first.release()
    sys.exit()
if mode == "starting":
    time.sleep(1)
app = QCoreApplication([])
first.listen(lambda: print("shown", flush=True))
QTimer.singleShot(60000, app.quit)
app.exec()
"""


@pytest.fixture
def first_copy(tmp_path):
    copies = []

    def start(mode):
        copy = subprocess.Popen(
            [sys.executable, "-c", FIRST, str(tmp_path), mode], stdout=subprocess.PIPE, text=True
        )
        copies.append(copy)
        assert copy.stdout.readline().strip() == "first"
        return copy

    yield start
    for copy in copies:
        copy.kill()
        copy.communicate()


def test_a_second_process_shows_the_first_ones_window_and_does_not_start(first_copy, tmp_path):
    copy = first_copy("listening")

    assert SingleInstance(tmp_path).claim() is Start.shown
    assert copy.stdout.readline().strip() == "shown"
    assert copy.poll() is None


def test_a_second_start_waits_for_a_copy_that_is_still_starting(first_copy, tmp_path):
    copy = first_copy("starting")

    assert SingleInstance(tmp_path).claim() is Start.shown
    assert copy.stdout.readline().strip() == "shown"


def test_two_data_folders_both_start(first_copy, tmp_path):
    first_copy("listening")
    other = SingleInstance(tmp_path / "copy")

    assert other.claim() is Start.first
    other.release()


def test_the_lock_of_a_crashed_copy_is_taken_over(first_copy, tmp_path):
    first_copy("crash").wait()
    second = SingleInstance(tmp_path)

    assert second.claim() is Start.first
    second.release()


def test_a_second_start_waits_for_a_copy_that_is_closing(first_copy, tmp_path):
    first_copy("closing")
    second = SingleInstance(tmp_path)

    assert second.claim() is Start.first
    second.release()


def test_a_copy_that_never_answers_is_left_alone(first_copy, tmp_path):
    copy = first_copy("silent")
    began = time.monotonic()

    assert SingleInstance(tmp_path, wait_ms=400).claim() is Start.no_answer
    assert 0.4 <= time.monotonic() - began < 5
    assert copy.poll() is None


def test_the_data_folder_is_made_on_the_first_run(tmp_path):
    only = SingleInstance(tmp_path / "new" / "GitKeeper")

    assert only.claim() is Start.first
    assert not only.problem
    only.release()


def test_a_lock_that_cannot_be_written_does_not_stop_gitkeeper(tmp_path):
    (tmp_path / "file").write_text("", encoding="utf-8")
    only = SingleInstance(tmp_path / "file" / "GitKeeper")

    assert only.claim() is Start.first
    assert only.problem
    only.listen(Mock())  # Nothing to listen for, and no error.


@pytest.fixture
def started(monkeypatch, tmp_path):
    """main() with everything behind the check replaced."""
    parts = Mock()
    monkeypatch.setattr(entrypoint, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(entrypoint, "store_path", lambda: tmp_path / "relay.sqlite3")
    monkeypatch.setattr(entrypoint, "tell_no_answer", parts.tell)
    for name in ("_start_log", "RelayStore", "compose"):
        monkeypatch.setattr(entrypoint, name, getattr(parts, name))
    monkeypatch.setattr(entrypoint.ui_app, "main", parts.window)
    return parts


def test_a_second_start_opens_nothing(first_copy, started):
    first_copy("listening")

    assert entrypoint.main([]) == 0
    assert started.mock_calls == []


def test_no_answer_is_told_in_the_saved_language(started, monkeypatch, tmp_path):
    with sqlite3.connect(tmp_path / "relay.sqlite3") as saved:
        saved.execute("CREATE TABLE settings (key TEXT, value TEXT)")
        saved.execute("INSERT INTO settings VALUES ('language', 'de')")
    monkeypatch.setattr(SingleInstance, "claim", lambda self: Start.no_answer)

    assert entrypoint.main([]) == 0
    (told,) = started.mock_calls
    assert told.args[0].startswith("GitKeeper läuft bereits")


def test_no_answer_is_told_in_english_without_a_database(started, monkeypatch):
    monkeypatch.setattr(SingleInstance, "claim", lambda self: Start.no_answer)

    assert entrypoint.main([]) == 0
    started.tell.assert_called_once_with(
        "GitKeeper is already running but doesn't answer. Try again in a moment."
    )


def test_an_unwritable_lock_is_logged_once_the_log_is_open(started, monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(entrypoint, "data_dir", lambda: tmp_path / "file" / "GitKeeper")
    monkeypatch.setattr(entrypoint, "config_path", lambda: tmp_path / "config.toml")
    (tmp_path / "file").write_text("", encoding="utf-8")
    started.window.return_value = 5
    started._start_log.side_effect = lambda: caplog.clear()

    assert entrypoint.main([]) == 5
    assert "Can't make sure that only one GitKeeper runs" in caplog.text


def test_the_folder_is_free_again_after_main(started, monkeypatch, tmp_path):
    monkeypatch.setattr(entrypoint, "config_path", lambda: tmp_path / "config.toml")
    started.window.return_value = 5

    assert entrypoint.main([]) == 5
    assert started.window.call_args.kwargs["instance"].problem == ""
    after = SingleInstance(tmp_path, wait_ms=0)
    assert after.claim() is Start.first
    after.release()


def test_the_message_is_a_small_box(monkeypatch):
    box, application = Mock(), Mock()
    monkeypatch.setattr(single_instance, "QMessageBox", box)
    monkeypatch.setattr(single_instance, "QApplication", application)
    monkeypatch.setattr(single_instance, "window_icon", Mock())

    single_instance.tell_no_answer("Try again.")

    box.warning.assert_called_once_with(None, "GitKeeper", "Try again.")
