import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.queue.errors import ErrorCategory, SchemaMismatch
from gitkeeper.relay.opencode import RunUsage
from gitkeeper.relay.queue_order import GROUPED, MIXED, QueueState
from gitkeeper.relay.state import Phase, PrRecord
from gitkeeper.relay.store import ModelTotals, Problem, RelayStore

REPO = "SumukhaK/GitKeeper"

_V1_SCHEMA = """
CREATE TABLE IF NOT EXISTS pull_requests (
    repository TEXT NOT NULL, number INTEGER NOT NULL,
    head_sha TEXT NOT NULL, phase TEXT NOT NULL,
    review_rounds INTEGER NOT NULL, ci_attempts INTEGER NOT NULL,
    reviewed_sha TEXT, blocked_reason TEXT, worker_prompt TEXT, updated_at TEXT NOT NULL,
    PRIMARY KEY (repository, number)
);
CREATE TABLE IF NOT EXISTS events (
    repository TEXT NOT NULL, number INTEGER NOT NULL,
    at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
);
"""


def record(
    number: int = 56,
    phase: Phase = Phase.ci_pending,
    *,
    repository: str = REPO,
    review_rounds: int = 0,
    ci_attempts: int = 0,
    title: str = "",
) -> PrRecord:
    return PrRecord(
        repository=repository,
        number=number,
        head_sha="abc123",
        phase=phase,
        review_rounds=review_rounds,
        ci_attempts=ci_attempts,
        reviewed_sha="reviewed" if phase is Phase.ready_to_merge else None,
        blocked_reason="ci_infrastructure" if phase is Phase.blocked else None,
        title=title,
    )


def test_creates_one_wal_database_with_version_six_and_the_required_schema(
    tmp_path,
) -> None:
    path = tmp_path / "state" / "relay.sqlite3"
    store = RelayStore(path)
    try:
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            assert db.execute("PRAGMA user_version").fetchone()[0] == 6
            columns = {row[1] for row in db.execute("PRAGMA table_info(pull_requests)").fetchall()}
            assert columns == {
                "repository",
                "number",
                "head_sha",
                "phase",
                "review_rounds",
                "ci_attempts",
                "reviewed_sha",
                "blocked_reason",
                "worker_prompt",
                "updated_at",
                "title",
            }
            primary_key = [
                row[1]
                for row in sorted(
                    db.execute("PRAGMA table_info(pull_requests)").fetchall(),
                    key=lambda row: row[5],
                )
                if row[5]
            ]
            assert primary_key == ["repository", "number"]
            assert [row[1] for row in db.execute("PRAGMA table_info(events)").fetchall()] == [
                "repository",
                "number",
                "at",
                "kind",
                "detail",
            ]
            rest_info = db.execute("PRAGMA table_info(model_rest)").fetchall()
            assert [row[1] for row in rest_info] == ["model", "until"]
            assert [row[1] for row in rest_info if row[5]] == ["model"]
            settings_info = db.execute("PRAGMA table_info(settings)").fetchall()
            assert [row[1] for row in settings_info] == ["key", "value"]
            assert [row[1] for row in settings_info if row[5]] == ["key"]
            usage_info = db.execute("PRAGMA table_info(run_usage)").fetchall()
            columns = "at repository number kind model input output reasoning cache_read"
            assert [row[1] for row in usage_info] == [
                *columns.split(),
                "cache_write",
                "cost",
                "outcome",
                "run_id",
            ]
    finally:
        store.close()


@pytest.mark.parametrize("git_entry", ["directory", "file"])
@pytest.mark.parametrize("relative_path", ["relay.sqlite3", "state/relay.sqlite3"])
def test_refuses_a_database_inside_a_git_checkout_without_creating_it(
    tmp_path, git_entry: str, relative_path: str
) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    if git_entry == "directory":
        (checkout / ".git").mkdir()
    else:
        (checkout / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    path = checkout / relative_path

    with pytest.raises(ValueError, match="outside a git checkout"):
        RelayStore(path)

    assert not path.exists()
    assert not path.parent.exists() or path.parent == checkout


@pytest.mark.parametrize("phase", [Phase.ready_to_merge, Phase.blocked])
def test_round_trips_every_record_field_and_a_worker_prompt(tmp_path, phase: Phase) -> None:
    path = tmp_path / "relay.sqlite3"
    expected = record(phase=phase, review_rounds=2, ci_attempts=3, title="Fix the fox")
    store = RelayStore(path)
    try:
        assert store.get(REPO, 56) is None
        assert store.get_prompt(REPO, 56) is None
        store.put(expected, worker_prompt="Implement the requested changes.")
        assert store.get(REPO, 56) == expected
        assert store.get_prompt(REPO, 56) == "Implement the requested changes."
        with closing(sqlite3.connect(path)) as db:
            updated_at = db.execute(
                "SELECT updated_at FROM pull_requests WHERE repository = ? AND number = ?",
                (REPO, 56),
            ).fetchone()[0]
        assert datetime.fromisoformat(updated_at).utcoffset() == timedelta(0)
    finally:
        store.close()


def test_put_upserts_and_preserves_an_existing_prompt_when_omitted(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        store.put(record(), worker_prompt="first prompt")
        updated = record(phase=Phase.changes_requested, review_rounds=1, ci_attempts=1)
        store.put(updated)
        assert store.get(REPO, 56) == updated
        assert store.get_prompt(REPO, 56) == "first prompt"
        store.put(updated, worker_prompt="replacement prompt")
        assert store.get_prompt(REPO, 56) == "replacement prompt"
    finally:
        store.close()


def test_list_active_excludes_only_done_records(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        active = [record(58, Phase.blocked), record(57, repository="owner/other")]
        for item in [*active, record(56, Phase.done)]:
            store.put(item)
        assert set(store.list_active()) == set(active)
    finally:
        store.close()


def test_events_use_utc_iso_timestamps_and_cannot_be_updated_or_deleted(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    explicit = datetime(2026, 11, 20, 12, 30, tzinfo=timezone(timedelta(hours=2)))
    try:
        store.record_event(REPO, 56, "review", "round", at=explicit)
        store.record_event(REPO, 56, "ci", "attempt")
        with closing(sqlite3.connect(path)) as db:
            events = db.execute("SELECT at, kind, detail FROM events ORDER BY rowid").fetchall()
        assert events[0] == ("2026-11-20T10:30:00+00:00", "review", "round")
        assert datetime.fromisoformat(events[1][0]).utcoffset() == timedelta(0)
        assert events[1][1:] == ("ci", "attempt")
        with closing(sqlite3.connect(path)) as db:
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.execute("UPDATE events SET detail = 'changed'")
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.execute("DELETE FROM events")
    finally:
        store.close()


def test_reopening_retains_records_prompts_and_events(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    store.put(record(phase=Phase.changes_requested, review_rounds=1), worker_prompt="prompt")
    store.record_event(REPO, 56, "verdict", "changes_requested")
    store.close()

    reopened = RelayStore(path)
    try:
        assert reopened.get(REPO, 56) == record(phase=Phase.changes_requested, review_rounds=1)
        assert reopened.get_prompt(REPO, 56) == "prompt"
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    finally:
        reopened.close()


def test_migrates_a_version_one_database_and_keeps_its_data(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(_V1_SCHEMA)
        db.execute(
            "INSERT INTO pull_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (REPO, 56, "abc123", "ci_pending", 0, 0, None, None, "stored prompt", "2026-12-01"),
        )
        db.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?)",
            (REPO, 56, "2026-12-01T00:00:00+00:00", "review", "round"),
        )
        db.execute("PRAGMA user_version = 1")
        db.commit()

    store = RelayStore(path)
    try:
        assert store.get(REPO, 56) == record()
        assert store.get_prompt(REPO, 56) == "stored prompt"
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 6
            assert db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        store.rest_model("a/model", now + timedelta(minutes=30))
        store.set_setting("autopilot_paused", "true")
        assert store.resting_models(now) == {"a/model": now + timedelta(minutes=30)}
        assert store.get_setting("autopilot_paused", "false") == "true"
    finally:
        store.close()


def test_rest_model_upserts_and_resting_models_drop_a_model_after_its_until(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    try:
        assert store.resting_models(now) == {}
        store.rest_model("a/model", now + timedelta(minutes=60))
        store.rest_model("b/model", now + timedelta(minutes=30))
        assert store.resting_models(now) == {
            "a/model": now + timedelta(minutes=60),
            "b/model": now + timedelta(minutes=30),
        }
        later = now + timedelta(minutes=45)
        assert store.resting_models(later) == {"a/model": now + timedelta(minutes=60)}
        assert store.resting_models(now + timedelta(minutes=61)) == {}
        store.rest_model("a/model", now + timedelta(minutes=90))
        assert store.resting_models(later) == {"a/model": now + timedelta(minutes=90)}
    finally:
        store.close()


def test_rest_model_stores_the_until_as_utc(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    until = datetime(2026, 12, 2, 16, 0, tzinfo=timezone(timedelta(hours=2)))
    store = RelayStore(path)
    try:
        store.rest_model("a/model", until)
        with closing(sqlite3.connect(path)) as db:
            stored = db.execute("SELECT until FROM model_rest").fetchone()[0]
        assert datetime.fromisoformat(stored).utcoffset() == timedelta(0)
        assert store.resting_models(now) == {"a/model": until}
    finally:
        store.close()


def test_settings_round_trip_and_default_for_a_missing_key(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert store.get_setting("missing", "fallback") == "fallback"
        store.set_setting("autopilot_paused", "true")
        assert store.get_setting("autopilot_paused", "false") == "true"
        store.set_setting("autopilot_paused", "false")
        assert store.get_setting("autopilot_paused", "false") == "false"
    finally:
        store.close()


def test_last_model_round_trips_per_repository_and_number_and_survives_reopen(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    try:
        assert store.last_model(REPO, 56) == ""
        store.set_last_model(REPO, 56, "opencode-go/kimi-k3.1-pro")
        store.set_last_model("owner/other", 56, "opencode/claude-opus-5-5")
        assert store.last_model(REPO, 56) == "opencode-go/kimi-k3.1-pro"
        assert store.last_model("owner/other", 56) == "opencode/claude-opus-5-5"
    finally:
        store.close()

    reopened = RelayStore(path)
    try:
        assert reopened.last_model(REPO, 56) == "opencode-go/kimi-k3.1-pro"
        assert reopened.last_model("owner/other", 56) == "opencode/claude-opus-5-5"
        assert reopened.last_model(REPO, 57) == ""
    finally:
        reopened.close()


def test_count_events_matches_repository_number_kind_and_detail(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert store.count_events("o/r", 1, "fix_no_push", "abc changes_requested") == 0
        store.record_event("o/r", 1, "fix_no_push", "abc changes_requested")
        store.record_event("o/r", 1, "fix_no_push", "abc changes_requested")
        store.record_event("o/r", 1, "fix_no_push", "def changes_requested")
        store.record_event("o/r", 1, "other_kind", "abc changes_requested")
        store.record_event("o/r", 2, "fix_no_push", "abc changes_requested")
        store.record_event("o/x", 1, "fix_no_push", "abc changes_requested")
        assert store.count_events("o/r", 1, "fix_no_push", "abc changes_requested") == 2
        assert store.count_events("o/r", 1, "fix_no_push", "def changes_requested") == 1
    finally:
        store.close()


def test_reopening_retains_resting_models_and_settings(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    store = RelayStore(path)
    store.rest_model("a/model", now + timedelta(minutes=60))
    store.set_setting("autopilot_paused", "true")
    store.close()

    reopened = RelayStore(path)
    try:
        assert reopened.resting_models(now) == {"a/model": now + timedelta(minutes=60)}
        assert reopened.get_setting("autopilot_paused", "false") == "true"
    finally:
        reopened.close()


def test_focus_pr_round_trips_clears_and_rejects_garbage(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        assert store.focus_pr() is None
        store.set_focus_pr(REPO, 12)
        assert store.focus_pr() == (REPO, 12)
        store.clear_focus_pr()
        assert store.focus_pr() is None
        store.set_setting("focus_pr", "not-a-focus")
        assert store.focus_pr() is None
    finally:
        store.close()


@pytest.mark.parametrize("version", [0, 7])
def test_a_different_schema_version_raises_without_deleting_or_changing_the_file(
    tmp_path, version: int
) -> None:
    path = tmp_path / "relay.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE sentinel (value TEXT)")
        db.execute("INSERT INTO sentinel VALUES ('keep me')")
        db.execute(f"PRAGMA user_version = {version}")
        db.commit()
    before = path.read_bytes()

    with pytest.raises(SchemaMismatch, match="incompatible") as caught:
        RelayStore(path)

    assert caught.value.category is ErrorCategory.schema_mismatch
    assert path.read_bytes() == before
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT value FROM sentinel").fetchone()[0] == "keep me"


USAGE = RunUsage(input=100, output=20, reasoning=5, cache_read=300, cache_write=7, cost=0.5)
ZERO = RunUsage(input=0, output=0, reasoning=0, cache_read=0, cache_write=0, cost=None)


def usage_rows(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT at, repository, number, kind, model, input, output, reasoning, "
            "cache_read, cache_write, cost, outcome, run_id FROM run_usage ORDER BY rowid"
        ).fetchall()


def test_record_run_usage_stores_one_row_with_utc_time(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        at = datetime.now(timezone(timedelta(hours=5, minutes=30)))
        store.record_run_usage(at, REPO, 7, "review", "anthropic/claude-x", USAGE, "none")
        store.record_run_usage(at, REPO, 7, "fix", "ollama/qwen", None, "limit", run_id="r1")
        utc = at.astimezone(timezone.utc).isoformat()
        assert usage_rows(store.path) == [
            (utc, REPO, 7, "review", "anthropic/claude-x", 100, 20, 5, 300, 7, 0.5, "none", ""),
            (utc, REPO, 7, "fix", "ollama/qwen", 0, 0, 0, 0, 0, None, "limit", "r1"),
        ]
    finally:
        store.close()


def test_usage_since_groups_by_model_and_keeps_unknown_cost_unknown(tmp_path) -> None:
    store = RelayStore(tmp_path / "relay.sqlite3")
    try:
        now = datetime.now(timezone.utc)
        old, recent = now - timedelta(days=2), now - timedelta(hours=1)
        store.record_run_usage(old, REPO, 1, "review", "a/x", USAGE, "none")
        store.record_run_usage(recent, REPO, 1, "review", "a/x", USAGE, "none")
        store.record_run_usage(recent, REPO, 2, "build", "a/x", None, "limit")
        store.record_run_usage(recent, REPO, 2, "fix", "b/y/z", ZERO, "other")

        assert store.usage_since(now - timedelta(days=1)) == [
            ModelTotals("a/x", 2, 1, 100, 20, 5, 300, 7, 0.5),
            ModelTotals("b/y/z", 1, 0, 0, 0, 0, 0, 0, None),
        ]
        assert store.usage_since(now - timedelta(days=3))[0] == ModelTotals(
            "a/x", 3, 1, 200, 40, 10, 600, 14, 1.0
        )
        assert store.usage_since(now) == []
    finally:
        store.close()


def test_opening_the_store_deletes_usage_older_than_90_days(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    now = datetime.now(timezone.utc)
    store.record_run_usage(now - timedelta(days=91), REPO, 1, "review", "a/x", USAGE, "none")
    store.record_run_usage(now - timedelta(days=89), REPO, 1, "review", "a/x", USAGE, "none")
    store.close()

    reopened = RelayStore(path)
    try:
        assert [row[0] for row in usage_rows(path)] == [(now - timedelta(days=89)).isoformat()]
    finally:
        reopened.close()


def test_upgrades_a_version_three_database_and_keeps_its_data(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    store = RelayStore(path)
    store.put(record())
    store.set_setting("autopilot_paused", "true")
    store.close()
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP TABLE run_usage")
        db.execute("PRAGMA user_version = 3")
        db.commit()

    upgraded = RelayStore(path)
    try:
        assert upgraded.get(REPO, 56) == record()
        assert upgraded.get_setting("autopilot_paused", "false") == "true"
        upgraded.record_run_usage(
            datetime.now(timezone.utc), REPO, 56, "review", "a/x", USAGE, "none"
        )
        assert len(usage_rows(path)) == 1
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 6
    finally:
        upgraded.close()


QUEUE = QueueState(((REPO, 7), ("o/r", 1), (REPO, 3)), GROUPED, ("o/r", REPO))


def queue_rows(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT repository, number, rank, first_seen, seen FROM task_queue ORDER BY rank"
        ).fetchall()


def test_the_queue_survives_a_restart(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    with closing(RelayStore(path)) as store:
        assert store.load_queue() == QueueState((), MIXED, ())
        store.save_queue(QUEUE)
    with closing(RelayStore(path)) as store:
        assert store.load_queue() == QUEUE


def test_saving_the_queue_rewrites_ranks_deletes_closed_tasks_and_keeps_first_seen(
    tmp_path,
) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.save_queue(QUEUE)
        first_seen = {row[:2]: row[3] for row in queue_rows(store.path)}
        with closing(sqlite3.connect(store.path)) as db:
            db.execute("UPDATE task_queue SET seen = 1")
            db.commit()

        store.save_queue(QueueState(((REPO, 9), (REPO, 3), (REPO, 7)), MIXED, (REPO,)))

        rows = queue_rows(store.path)
        assert [row[:3] for row in rows] == [(REPO, 9, 0), (REPO, 3, 1), (REPO, 7, 2)]
        assert [row[4] for row in rows] == [0, 1, 1]
        assert [row[3] for row in rows[1:]] == [first_seen[(REPO, 3)], first_seen[(REPO, 7)]]


def test_a_failed_save_leaves_the_queue_as_it_was(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.save_queue(QUEUE)
        with pytest.raises(sqlite3.Error):
            store.save_queue(QueueState(((REPO, 3), (REPO, None)), MIXED, ()))
        assert store.load_queue() == QUEUE


def test_no_one_else_can_write_the_queue_while_it_is_being_changed(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.save_queue(QUEUE)

        def change(saved):
            with (
                closing(sqlite3.connect(store.path, timeout=0)) as other,
                pytest.raises(sqlite3.OperationalError, match="locked"),
            ):
                other.execute("UPDATE task_queue SET rank = 0")
            return replace(saved, mode=MIXED)

        assert store.update_queue(change) == replace(QUEUE, mode=MIXED)
        assert store.load_queue() == replace(QUEUE, mode=MIXED)


def test_a_task_stays_unseen_until_it_is_marked(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.save_queue(QUEUE)
        assert store.unseen_tasks() == set(QUEUE.sequence)
        store.mark_seen([(REPO, 7), ("o/r", 1)])
        store.save_queue(replace(QUEUE, mode=MIXED))
        assert store.unseen_tasks() == {(REPO, 3)}


def test_a_version_four_database_gains_the_queue_and_keeps_its_data(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    with closing(RelayStore(path)) as store:
        store.put(record(title="Kept"))
        store.set_setting("autopilot_paused", "true")
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP TABLE task_queue")
        db.execute("PRAGMA user_version = 4")
        db.commit()

    with closing(RelayStore(path)) as store:
        store.save_queue(QUEUE)
        assert store.load_queue() == QUEUE
        assert store.get(REPO, 56) == record(title="Kept")
        assert store.get_setting("autopilot_paused", "false") == "true"
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 6


NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def later(minutes: int) -> datetime:
    return NOW + timedelta(minutes=minutes)


def fail(store, code="worker.failed", number=56, minutes=0, *, repository=REPO, **changes) -> int:
    values = {"source": "fix", "severity": "warning", "summary": "It failed", "detail": "log"}
    values |= {"repository": repository, "number": number, "at": later(minutes)} | changes
    return store.record_problem(code=code, **values)


def test_a_repeated_failure_counts_up_and_keeps_the_newest_details(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        first = fail(store, run_id="r1")
        saved = store.problem(first)
        new = (later(0).isoformat(),) * 2 + (1, "fix", "warning", "worker.failed", REPO, 56)
        assert saved == Problem(first, *new, "It failed", "log", "r1", None)

        changes = {"summary": "Again", "detail": "new log", "run_id": "r2"}
        assert fail(store, minutes=5, **changes) == first
        again = replace(saved, last_at=later(5).isoformat(), count=2, **changes)
        assert store.problem(first) == again
        others = {fail(store, "ci.infra"), fail(store, number=57), fail(store, repository="o/r")}
        assert len(others | {first}) == 4
        assert store.problem(999) is None


def test_the_same_failure_after_it_was_resolved_is_a_new_problem(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        first = fail(store)
        store.resolve_problem(first, later(1))
        store.resolve_problem(first, later(9))
        second = fail(store, minutes=2)

        assert second != first
        assert store.problem(first).resolved_at == later(1).isoformat()
        assert (store.problem(first).count, store.problem(second).count) == (1, 1)
        assert store.open_problem_count() == 1


def test_resolving_by_code_leaves_other_problems_open(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        solved = fail(store, "github.unavailable")
        kept = {
            fail(store, "github.auth"),
            fail(store, "github.unavailable", 57),
            fail(store, "github.unavailable", repository="o/r"),
        }
        store.resolve_problems("github.unavailable", REPO, 56, later(3))

        assert {problem.id for problem in store.problems()} == kept
        assert store.problem(solved).resolved_at == later(3).isoformat()


def test_a_finished_pull_request_has_no_open_problems(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        solved = {fail(store), fail(store, "ci.infra")}
        kept = {fail(store, number=57), fail(store, repository="o/r")}
        record = PrRecord(REPO, 56, "a" * 40, Phase.blocked, 3, 0, None, "review_failing")
        store.put(record)
        assert {problem.id for problem in store.problems()} == solved | kept

        store.put(replace(record, phase=Phase.done))
        assert {problem.id for problem in store.problems()} == kept
        assert all(store.problem(problem).resolved_at for problem in solved)


def test_problems_are_listed_newest_first_and_filtered(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        one, two = fail(store, number=1), fail(store, number=2, minutes=1)
        three = fail(store, repository="o/r", number=1, minutes=2)
        fail(store, number=1, minutes=3)
        store.resolve_problem(two, later(4))

        def ids(**filters):
            return [problem.id for problem in store.problems(**filters)]

        assert ids() == [one, three]
        assert ids(open_only=False) == [one, three, two]
        assert ids(open_only=False, repository=REPO) == [one, two]
        assert ids(number=1) == [one, three]
        assert ids(repository="o/r", number=1) == [three]
        assert ids(limit=1) == [one]


def test_a_problem_needs_a_known_severity_and_keeps_the_end_of_a_long_detail(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        with pytest.raises(ValueError, match="severity"):
            fail(store, severity="fatal")
        assert store.open_problem_count() == 0

        new = fail(store, detail="start" + "x" * 20_000)
        assert store.problem(new).detail == "x" * 20_000
        fail(store, detail="y" * 20_000 + "end")
        assert store.problem(new).detail == "y" * 19_997 + "end"


def test_opening_the_store_deletes_problems_resolved_over_30_days_ago(tmp_path) -> None:
    path = tmp_path / "relay.sqlite3"
    now = datetime.now(timezone.utc)
    with closing(RelayStore(path)) as store:
        old, recent, still_open = (
            fail(store, number=number, at=now - timedelta(days=99)) for number in (1, 2, 3)
        )
        store.resolve_problem(old, now - timedelta(days=31))
        store.resolve_problem(recent, now - timedelta(days=29))
    with closing(RelayStore(path)) as store:
        assert {p.id for p in store.problems(open_only=False)} == {recent, still_open}


@pytest.mark.parametrize("ending", ["builder_pr", "builder_stopped"])
@pytest.mark.parametrize("failure", ["builder_failed", "builder_no_commit"])
def test_a_later_build_end_clears_an_older_failure(tmp_path, failure, ending) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.record_event(REPO, 308, "builder_start", "bugfix/x")
        store.record_event(REPO, 308, failure, "timeout")
        store.record_event(REPO, 308, ending, "https://github.com/SumukhaK/GitKeeper/pull/1")
        assert store.last_build_failure() is None


def test_a_failure_without_a_later_build_end_is_still_reported(tmp_path) -> None:
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.record_event(REPO, 308, "builder_start", "bugfix/x")
        store.record_event(REPO, 308, "builder_failed", "timeout")
        store.record_event(REPO, 308, "phase", "ci_pending")
        assert store.last_build_failure() == (REPO, 308, "timeout")


_V4_SCHEMA = f"""{_V1_SCHEMA}
ALTER TABLE pull_requests ADD COLUMN title TEXT NOT NULL DEFAULT '';
CREATE TABLE model_rest (model TEXT PRIMARY KEY, until TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE run_usage (
    at TEXT NOT NULL, repository TEXT NOT NULL, number INTEGER NOT NULL,
    kind TEXT NOT NULL, model TEXT NOT NULL,
    input INTEGER NOT NULL, output INTEGER NOT NULL, reasoning INTEGER NOT NULL,
    cache_read INTEGER NOT NULL, cache_write INTEGER NOT NULL,
    cost REAL, outcome TEXT NOT NULL
);
"""
_V5_TABLE = """
CREATE TABLE task_queue (
    repository TEXT NOT NULL, number INTEGER NOT NULL, rank INTEGER NOT NULL,
    first_seen TEXT NOT NULL, seen INTEGER NOT NULL, PRIMARY KEY (repository, number)
);
"""


@pytest.mark.parametrize("version", [4, 5])
def test_an_older_database_gains_problems_and_keeps_every_row(tmp_path, version: int) -> None:
    path = tmp_path / "relay.sqlite3"
    at = datetime.now(timezone.utc).isoformat()
    rows = {
        "pull_requests": (REPO, 56, "abc", "blocked", 2, 1, "abc", "why", "prompt", at, "Title"),
        "events": (REPO, 56, at, "phase", "blocked"),
        "model_rest": ("a/x", at),
        "settings": ("autopilot_paused", "true"),
        "run_usage": (at, REPO, 56, "review", "a/x", 1, 2, 3, 4, 5, 0.5, "none"),
    }
    if version == 5:
        rows["task_queue"] = (REPO, 7, 0, at, 1)
    with closing(sqlite3.connect(path)) as db:
        db.executescript(_V4_SCHEMA + (_V5_TABLE if version == 5 else ""))
        for table, row in rows.items():
            db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(row))})", row)
        db.execute(f"PRAGMA user_version = {version}")
        db.commit()

    with closing(RelayStore(path)) as store:
        fail(store)
        assert store.open_problem_count() == 1
        store.record_run_usage(NOW, REPO, 56, "fix", "a/x", USAGE, "none", run_id="r1")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 6
        for table, row in rows.items():
            kept = row + ("",) if table == "run_usage" else row
            assert db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchone() == kept


def test_a_merge_counts_once_per_pull_request_and_survives_a_restart(tmp_path):
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        assert store.merge_count() == 0
        for key in ((REPO, 56), (REPO, 56), (REPO, 57), ("another/repository", 56)):
            store.record_merge(*key)
        assert store.merge_count() == 3
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        store.record_merge(REPO, 56)
        assert store.merge_count() == 3


def test_finished_steps_count_per_repository_and_survive_a_restart(tmp_path):
    other = "another/repository"
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        assert store.finished_steps() == {}
        for repo in (REPO, REPO, other):
            store.finish_step(repo)
        store.set_setting("titleBar", "forge")
        assert store.finished_steps() == {REPO: 2, other: 1}
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        store.finish_step(REPO)
        assert store.finished_steps() == {REPO: 3, other: 1}


def test_a_merge_is_one_finished_step_however_often_it_is_seen(tmp_path):
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        for number in (56, 56, 57):
            store.record_merge(REPO, number)
        assert store.finished_steps() == {REPO: 2}
