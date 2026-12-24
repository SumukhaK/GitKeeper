import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sqlite3
import subprocess
import sys
import time
from unittest.mock import Mock

import pytest

import gitkeeper.__main__ as entrypoint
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


@pytest.mark.parametrize("mode", ["listening", "starting"])
def test_a_second_process_shows_the_first_ones_window(first_copy, tmp_path, mode):
    copy = first_copy(mode)

    assert SingleInstance(tmp_path).claim() is Start.shown
    assert copy.stdout.readline().strip() == "shown"
    assert copy.poll() is None


def test_two_data_folders_both_start(first_copy, tmp_path):
    first_copy("listening")
    other = SingleInstance(tmp_path / "new" / "copy")

    assert other.claim() is Start.first
    assert not other.problem
    other.release()


@pytest.mark.parametrize("mode", ["crash", "closing"])
def test_the_folder_of_a_crashed_or_closing_copy_is_taken_over(first_copy, tmp_path, mode):
    first_copy(mode)
    second = SingleInstance(tmp_path)

    assert second.claim() is Start.first
    second.release()


def test_a_copy_that_never_answers_is_left_alone(first_copy, tmp_path):
    copy = first_copy("silent")
    began = time.monotonic()

    assert SingleInstance(tmp_path, wait_ms=400).claim() is Start.no_answer
    assert 0.4 <= time.monotonic() - began < 5
    assert copy.poll() is None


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
    monkeypatch.setattr(SingleInstance, "claim", lambda self: Start.no_answer)
    assert entrypoint.main([]) == 0  # No database yet, so English.
    with sqlite3.connect(tmp_path / "relay.sqlite3") as saved:
        saved.execute("CREATE TABLE settings (key TEXT, value TEXT)")
        saved.execute("INSERT INTO settings VALUES ('language', 'de')")

    assert entrypoint.main([]) == 0
    english, german = (told.args[0] for told in started.mock_calls)
    assert english.startswith("GitKeeper is already running but doesn't answer.")
    assert german.startswith("GitKeeper läuft bereits")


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
