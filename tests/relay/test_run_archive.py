import json
import re
import time
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay.opencode import RunResult, build_argv
from gitkeeper.relay.run_archive import (
    RunArchive,
    archive_for,
    clear_diagnostics,
    export_diagnostics,
)
from gitkeeper.relay.store import RelayStore

REPO = "SumukhaK/GitKeeper"
TOKEN = "ghp_" + "a1B2" * 9
START = datetime(2026, 12, 18, 13, 59, 2, tzinfo=timezone.utc)
RESULT = RunResult("A reply", "none", "", stdout='{"type":"text"}\n', stderr="log line\n")


def save(archive, *, kind="review", number=553, result=RESULT, at=START, argv=("opencode",)):
    finished = at + timedelta(seconds=41)
    return archive.save(kind, REPO, number, "opencode/big-pickle", argv, result, at, finished)


def saved(tmp_path) -> list[str]:
    return sorted(path.name for path in (tmp_path / "runs").iterdir())


def test_a_run_is_saved_as_four_files(tmp_path) -> None:
    argv = build_argv("opencode/big-pickle", "a long prompt", directory="C:\\w", files=["p.md"])
    run_id = save(RunArchive(tmp_path), argv=argv)

    folder = tmp_path / "runs" / run_id
    texts = {path.name: path.read_text(encoding="utf-8") for path in folder.iterdir()}
    meta = json.loads(texts.pop("meta.json"))
    assert texts == {
        "reply.md": "A reply",
        "events.jsonl": '{"type":"text"}\n',
        "opencode.log": "log line\n",
    }
    argv[argv.index("a long prompt")] = "<prompt>"
    assert meta == {
        "kind": "review",
        "repository": REPO,
        "number": 553,
        "model": "opencode/big-pickle",
        "outcome": "ok",
        "error_kind": "none",
        "raw_error": "",
        "started": START.isoformat(),
        "finished": (START + timedelta(seconds=41)).isoformat(),
        "seconds": 41.0,
        "argv": argv,
    }


def test_a_stopped_run_keeps_only_the_files_with_text(tmp_path) -> None:
    archive = RunArchive(tmp_path)
    run_id = save(archive, result=RunResult("", "interrupted", "", stdout="", stderr="log line\n"))

    files = sorted(path.name for path in (tmp_path / "runs" / run_id).iterdir())
    assert files == ["meta.json", "opencode.log"]
    assert archive.read(run_id, "reply.md") == archive.read(run_id, "events.jsonl") == ""
    assert archive.read(run_id, "opencode.log") == "log line\n"
    assert archive.read("20261218T135902-review-pr553-abcdef", "reply.md") is None


@pytest.mark.parametrize(
    ("kind", "raw", "outcome"),
    [
        ("limit", "429", "limit"),
        ("other", "timeout", "timeout"),
        ("other", "boom", "failed"),
        ("interrupted", "", "interrupted"),
    ],
)
def test_the_outcome_names_how_the_run_ended(tmp_path, kind, raw, outcome) -> None:
    run_id = save(RunArchive(tmp_path), result=RunResult("", kind, raw))
    meta = json.loads((tmp_path / "runs" / run_id / "meta.json").read_text(encoding="utf-8"))
    assert (meta["outcome"], meta["error_kind"], meta["raw_error"]) == (outcome, kind, raw)


def test_a_token_is_redacted_in_every_file_and_the_files_stay_valid(tmp_path) -> None:
    event = json.dumps({"text": f'curl -H "Authorization: Bearer {TOKEN}"'})
    result = RunResult(TOKEN, "other", f'key "{TOKEN}"', stdout=event, stderr=f"x {TOKEN}")
    run_id = save(RunArchive(tmp_path), result=result, argv=["opencode", TOKEN, "prompt"])

    texts = {p.name: p.read_text(encoding="utf-8") for p in (tmp_path / "runs" / run_id).iterdir()}
    assert len(texts) == 4
    for name, text in texts.items():
        assert TOKEN not in text, name
        assert "[redacted]" in text, name
    assert json.loads(texts["events.jsonl"]) == {
        "text": 'curl -H "Authorization: Bearer [redacted]"'
    }
    assert json.loads(texts["meta.json"])["raw_error"] == 'key "[redacted]"'


def test_ids_sort_by_time_and_differ_within_one_second(tmp_path) -> None:
    archive = RunArchive(tmp_path)
    india = timezone(timedelta(hours=5, minutes=30))
    later = save(
        archive, kind="build", number=7, at=(START + timedelta(seconds=1)).astimezone(india)
    )
    first, second = save(archive), save(archive)

    assert re.fullmatch(r"20261218T135902-review-pr553-[0-9a-f]{6}", first)
    assert re.fullmatch(r"20261218T135903-build-issue7-[0-9a-f]{6}", later)
    assert first != second
    assert sorted([later, first, second])[-1] == later


def test_old_runs_are_deleted_and_other_folders_are_left_alone(tmp_path) -> None:
    archive = RunArchive(tmp_path, keep_days=14)
    archive.prune(START)  # Nothing saved yet.
    old, kept = save(archive, at=START - timedelta(days=15)), save(archive)
    (tmp_path / "runs" / "my notes").mkdir()

    archive.prune(START)
    assert saved(tmp_path) == [kept, "my notes"]
    assert old != kept


def test_a_save_deletes_the_oldest_runs_until_the_archive_fits(tmp_path) -> None:
    archive = RunArchive(tmp_path, max_mb=1)
    big = RunResult("x" * 400_000, "none", "")
    ids = [save(archive, result=big, at=START + timedelta(minutes=n)) for n in range(4)]
    assert saved(tmp_path) == ids[-2:]


def test_a_disabled_archive_writes_nothing(tmp_path) -> None:
    assert save(RunArchive(tmp_path, enabled=False)) == ""
    assert not (tmp_path / "runs").exists()


def test_a_run_that_cannot_be_saved_is_logged_and_does_not_raise(tmp_path, caplog) -> None:
    (tmp_path / "runs").write_text("not a folder", encoding="utf-8")
    assert save(RunArchive(tmp_path)) == ""
    assert "Could not save a model run" in caplog.text


def test_a_run_keeps_its_id_when_cleaning_up_fails(tmp_path, caplog, monkeypatch) -> None:
    def locked(archive, now) -> None:
        raise PermissionError("the file is in use")

    monkeypatch.setattr(RunArchive, "prune", locked)
    run_id = save(RunArchive(tmp_path))
    assert saved(tmp_path) == [run_id]
    assert "Could not delete old model runs: the file is in use" in caplog.text


def test_the_owners_settings_decide_what_is_kept(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    assert archive_for(store) == RunArchive(tmp_path.resolve(), keep_days=14, enabled=True)
    store.set_setting("diagnostics.keep_runs", "false")
    store.set_setting("diagnostics.keep_days", "3")
    assert archive_for(store) == RunArchive(tmp_path.resolve(), keep_days=3, enabled=False)
    store.set_setting("diagnostics.keep_days", "soon")
    assert archive_for(store).keep_days == 14
    store.close()


@pytest.fixture
def evidence(tmp_path):
    """A store with one solved and one open problem, two log files and three runs."""
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        for number in (1, 2):
            store.record_problem(
                "build", "stopped", "builder.failed", "", "why", number=number, at=START
            )
        store.resolve_problem(1, START)
        logs = tmp_path / "logs"
        logs.mkdir()
        (logs / "gitkeeper.log").write_text(f"now {TOKEN}\n", encoding="utf-8", newline="\n")
        (logs / "gitkeeper.log.1").write_text("before\n", encoding="utf-8")
        (logs / "other.txt").write_text("not GitKeeper's", encoding="utf-8")
        for days in (0, 2, 4):
            save(RunArchive(tmp_path), at=START - timedelta(days=days))
        yield store, logs


@pytest.mark.parametrize("replies", [False, True])
def test_the_export_holds_what_the_owner_chose_and_no_token(tmp_path, evidence, replies) -> None:
    store, logs = evidence
    recent = [name for name in saved(tmp_path) if not name.startswith("20261214")]
    kinds = ["meta.json", "opencode.log"] + ["events.jsonl", "reply.md"] * replies

    target = export_diagnostics(store, logs, tmp_path, START, include_replies=replies)

    assert target == tmp_path / "gitkeeper-diagnostics-2026-12-18.zip"
    with zipfile.ZipFile(target) as bundle:
        texts = {name: bundle.read(name).decode("utf-8") for name in bundle.namelist()}
    assert sorted(texts) == sorted(
        ["logs/gitkeeper.log", "logs/gitkeeper.log.1", "problems.json"]
        + [f"runs/{run}/{kind}" for run in recent for kind in kinds]
    )
    assert texts["logs/gitkeeper.log"] == "now [redacted]\n"
    problems = json.loads(texts["problems.json"])
    assert [(row["number"], row["resolved_at"] is None) for row in problems] == [
        (2, True),
        (1, False),
    ]
    assert not any("A reply" in text for text in texts.values()) or replies


def test_the_export_leaves_out_the_empty_files_that_older_versions_saved(tmp_path, evidence):
    store, logs = evidence
    folder = max((tmp_path / "runs").iterdir())  # The newest, which is always exported.
    (folder / "opencode.log").write_text("")

    target = export_diagnostics(store, logs, tmp_path / "out.zip", START, include_replies=True)

    with zipfile.ZipFile(target) as bundle:
        assert all(info.file_size for info in bundle.infolist())
        assert f"runs/{folder.name}/meta.json" in bundle.namelist()


def test_a_failed_export_leaves_the_old_file_and_no_half_one(tmp_path, evidence, monkeypatch):
    store, logs = evidence
    target = tmp_path / "chosen.zip"
    target.write_text("older", encoding="utf-8")

    def full(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(zipfile.ZipFile, "writestr", full)
    with pytest.raises(OSError, match="disk full"):
        export_diagnostics(store, logs, target, START)
    assert target.read_text(encoding="utf-8") == "older"
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="Windows cannot change its zone in a test")
def test_the_export_is_named_after_the_owners_day(tmp_path, evidence, monkeypatch) -> None:
    store, logs = evidence
    monkeypatch.setenv("TZ", "IST-5:30")
    time.tzset()
    try:
        target = export_diagnostics(store, logs, tmp_path, START.replace(hour=20))
    finally:
        monkeypatch.undo()
        time.tzset()
    assert target.name == "gitkeeper-diagnostics-2026-12-19.zip"


def test_clear_empties_the_log_and_solves_every_problem(tmp_path, evidence) -> None:
    store, logs = evidence
    with (logs / "gitkeeper.log").open("a", encoding="utf-8") as running:
        clear_diagnostics(store, logs, START)
        running.write("goes on\n")

    assert (logs / "gitkeeper.log").read_text(encoding="utf-8") == "goes on\n"
    assert sorted(file.name for file in logs.iterdir()) == ["gitkeeper.log", "other.txt"]
    assert not (tmp_path / "runs").exists()
    assert store.open_problem_count() == 0
    clear_diagnostics(store, logs, START)  # Nothing left is no error.
