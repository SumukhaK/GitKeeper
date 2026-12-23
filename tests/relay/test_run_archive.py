import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay.opencode import RunResult, build_argv
from gitkeeper.relay.run_archive import RunArchive, archive_for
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
