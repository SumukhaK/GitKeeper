"""Small metadata-only SQLite store for the pull-request relay."""

import json
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import astuple, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gitkeeper.queue.errors import SchemaMismatch
from gitkeeper.relay.opencode import RunUsage
from gitkeeper.relay.queue_order import MIXED, QueueState, TaskKey
from gitkeeper.relay.state import Phase, PrRecord

_USAGE_DAYS = 90
_RESOLVED_DAYS = 30
_DETAIL_CHARS = 20_000
_SEVERITIES = ("stopped", "warning", "info")
_STEPS = "kitsune.steps/"  # a settings key: the finished steps of one repository

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pull_requests (
    repository TEXT NOT NULL, number INTEGER NOT NULL,
    head_sha TEXT NOT NULL, phase TEXT NOT NULL,
    review_rounds INTEGER NOT NULL, ci_attempts INTEGER NOT NULL,
    reviewed_sha TEXT, blocked_reason TEXT, worker_prompt TEXT, updated_at TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (repository, number)
);
CREATE TABLE IF NOT EXISTS events (
    repository TEXT NOT NULL, number INTEGER NOT NULL,
    at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TABLE IF NOT EXISTS model_rest (
    model TEXT PRIMARY KEY, until TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_usage (
    at TEXT NOT NULL, repository TEXT NOT NULL, number INTEGER NOT NULL,
    kind TEXT NOT NULL, model TEXT NOT NULL,
    input INTEGER NOT NULL, output INTEGER NOT NULL, reasoning INTEGER NOT NULL,
    cache_read INTEGER NOT NULL, cache_write INTEGER NOT NULL,
    cost REAL, outcome TEXT NOT NULL, run_id TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS problems (
    id INTEGER PRIMARY KEY, first_at TEXT NOT NULL, last_at TEXT NOT NULL,
    count INTEGER NOT NULL, source TEXT NOT NULL, severity TEXT NOT NULL,
    code TEXT NOT NULL, repository TEXT NOT NULL, number INTEGER NOT NULL,
    summary TEXT NOT NULL, detail TEXT NOT NULL, run_id TEXT NOT NULL, resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS task_queue (
    repository TEXT NOT NULL, number INTEGER NOT NULL, rank INTEGER NOT NULL,
    first_seen TEXT NOT NULL, seen INTEGER NOT NULL,
    PRIMARY KEY (repository, number)
);
"""


@dataclass(frozen=True)
class ModelRun:
    """One model call; its run id is empty when nothing was saved."""

    id: int
    at: str
    repository: str
    number: int
    kind: str
    model: str
    tokens: int
    cost: float | None
    outcome: str
    run_id: str


@dataclass(frozen=True)
class ModelTotals:
    """One model's runs and usage over a period; cost is None when never reported."""

    model: str
    runs: int
    limited: int
    input: int
    output: int
    reasoning: int
    cache_read: int
    cache_write: int
    cost: float | None


@dataclass(frozen=True)
class Problem:
    """A failure the owner can look up; its times are UTC in ISO form."""

    id: int
    first_at: str
    last_at: str
    count: int
    source: str
    severity: str
    code: str
    repository: str
    number: int
    summary: str
    detail: str
    run_id: str
    resolved_at: str | None


_RECORD_COLUMNS = (
    "repository, number, head_sha, phase, review_rounds, ci_attempts, reviewed_sha, "
    "blocked_reason, title"
)


def _utc(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat()


class RelayStore:
    def __init__(self, path: Path) -> None:
        resolved = Path(path).expanduser().resolve()
        if any((parent / ".git").exists() for parent in resolved.parents):
            raise ValueError("Relay database must be outside a git checkout.")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        self.path = resolved
        self._db = sqlite3.connect(resolved)
        self._db.row_factory = sqlite3.Row
        try:
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if (
                version == 0
                and self._db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                ).fetchone()
            ):
                raise SchemaMismatch()
            if version not in (0, 1, 2, 3, 4, 5, 6):
                raise SchemaMismatch()
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.executescript(_SCHEMA)
            for table, column in (("pull_requests", "title"), ("run_usage", "run_id")):
                info = self._db.execute(f"PRAGMA table_info({table})")
                if column not in {row["name"] for row in info}:
                    self._db.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )
            cutoff = datetime.now(timezone.utc) - timedelta(days=_USAGE_DAYS)
            self._db.execute("DELETE FROM run_usage WHERE at < ?", (cutoff.isoformat(),))
            cutoff = datetime.now(timezone.utc) - timedelta(days=_RESOLVED_DAYS)
            self._db.execute("DELETE FROM problems WHERE resolved_at < ?", (cutoff.isoformat(),))
            self._db.execute("PRAGMA user_version = 6")
            self._db.commit()
        except Exception:
            self._db.close()
            raise

    @staticmethod
    def _record(row: sqlite3.Row) -> PrRecord:
        return PrRecord(
            repository=row["repository"],
            number=row["number"],
            head_sha=row["head_sha"],
            phase=Phase(row["phase"]),
            review_rounds=row["review_rounds"],
            ci_attempts=row["ci_attempts"],
            reviewed_sha=row["reviewed_sha"],
            blocked_reason=row["blocked_reason"],
            title=row["title"],
        )

    def get(self, repo: str, number: int) -> PrRecord | None:
        row = self._db.execute(
            f"SELECT {_RECORD_COLUMNS} FROM pull_requests WHERE repository = ? AND number = ?",
            (repo, number),
        ).fetchone()
        return self._record(row) if row is not None else None

    def get_prompt(self, repo: str, number: int) -> str | None:
        row = self._db.execute(
            "SELECT worker_prompt FROM pull_requests WHERE repository = ? AND number = ?",
            (repo, number),
        ).fetchone()
        return row["worker_prompt"] if row is not None else None

    def put(self, record: PrRecord, *, worker_prompt: str | None = None) -> None:
        values = (
            record.repository,
            record.number,
            record.head_sha,
            record.phase.value,
            record.review_rounds,
            record.ci_attempts,
            record.reviewed_sha,
            record.blocked_reason,
            worker_prompt,
            datetime.now(timezone.utc).isoformat(),
            record.title,
        )
        with self._db:
            self._db.execute(
                "INSERT INTO pull_requests "
                "(repository, number, head_sha, phase, review_rounds, ci_attempts, "
                "reviewed_sha, blocked_reason, worker_prompt, updated_at, title) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(repository, number) DO UPDATE SET "
                "head_sha = excluded.head_sha, phase = excluded.phase, "
                "review_rounds = excluded.review_rounds, "
                "ci_attempts = excluded.ci_attempts, "
                "reviewed_sha = excluded.reviewed_sha, "
                "blocked_reason = excluded.blocked_reason, "
                "worker_prompt = COALESCE(excluded.worker_prompt, worker_prompt), "
                "updated_at = excluded.updated_at, "
                "title = excluded.title",
                values,
            )
            if record.phase is Phase.done:  # Nothing is left to do about its problems.
                self._db.execute(
                    "UPDATE problems SET resolved_at = ? WHERE repository = ? AND number = ? "
                    "AND resolved_at IS NULL",
                    (_utc(datetime.now(timezone.utc)), record.repository, record.number),
                )

    def record_event(
        self,
        repo: str,
        number: int,
        kind: str,
        detail: str = "",
        *,
        at: datetime | None = None,
    ) -> None:
        at = at or datetime.now(timezone.utc)
        with self._db:
            self._db.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?)",
                (repo, number, at.astimezone(timezone.utc).isoformat(), kind, detail),
            )

    def record_merge(self, repo: str, number: int) -> None:
        """Note that a pull request was merged, here or on GitHub; it counts only once."""
        with self._db:
            added = self._db.execute(
                "INSERT INTO events SELECT ?, ?, ?, 'merged', '' WHERE NOT EXISTS ("
                "SELECT 1 FROM events WHERE repository = ? AND number = ? AND kind = 'merged')",
                (repo, number, _utc(datetime.now(timezone.utc)), repo, number),
            )
            if added.rowcount:
                self._add_step(repo)

    def merge_count(self) -> int:
        row = self._db.execute("SELECT COUNT(*) FROM events WHERE kind = 'merged'").fetchone()
        return int(row[0])

    def finish_step(self, repo: str) -> None:
        """Count a finished step of the repository's work; Kitsune grows her tails from it."""
        with self._db:
            self._add_step(repo)

    def _add_step(self, repo: str) -> None:
        self._db.execute(
            "INSERT INTO settings VALUES (?, '1') "
            "ON CONFLICT(key) DO UPDATE SET value = CAST(value AS INTEGER) + 1",
            (_STEPS + repo,),
        )

    def finished_steps(self) -> dict[str, int]:
        rows = self._db.execute(
            "SELECT key, value FROM settings WHERE substr(key, 1, ?) = ?", (len(_STEPS), _STEPS)
        )
        return {row["key"][len(_STEPS) :]: int(row["value"]) for row in rows}

    def count_events(
        self, repo: str, number: int, kind: str, detail: str, *, after: str = ""
    ) -> int:
        """Count a PR's matching events; with after, only those since its last such event."""
        row = self._db.execute(
            "SELECT COUNT(*) FROM events"
            " WHERE repository = ? AND number = ? AND kind = ? AND detail = ?"
            " AND rowid > (SELECT COALESCE(MAX(rowid), 0) FROM events"
            " WHERE repository = ? AND number = ? AND kind = ?)",
            (repo, number, kind, detail, repo, number, after),
        ).fetchone()
        return int(row[0])

    def build_ended(self, repo: str, number: int) -> bool:
        """Whether the issue's newest build has an outcome in the log."""
        row = self._db.execute(
            "SELECT kind FROM events WHERE repository = ? AND number = ? AND kind IN "
            "('builder_start', 'builder_failed', 'builder_no_commit', 'builder_pr', "
            "'builder_stopped') ORDER BY rowid DESC LIMIT 1",
            (repo, number),
        ).fetchone()
        return row is not None and row["kind"] != "builder_start"

    def last_build_failure(self) -> tuple[str, int, str] | None:
        row = self._db.execute(
            "SELECT repository, number, detail FROM events WHERE rowid = ("
            "SELECT MAX(rowid) FROM events"
            " WHERE kind IN ('builder_start', 'builder_failed', 'builder_no_commit',"
            " 'builder_pr', 'builder_stopped'))"
            " AND kind IN ('builder_failed', 'builder_no_commit')"
        ).fetchone()
        return tuple(row) if row is not None else None

    def list_active(self) -> list[PrRecord]:
        rows = self._db.execute(
            f"SELECT {_RECORD_COLUMNS} FROM pull_requests "
            "WHERE phase != 'done' ORDER BY repository, number"
        ).fetchall()
        return [self._record(row) for row in rows]

    def finished_since(self, at: datetime) -> list[tuple[str, int]]:
        """Pull requests GitKeeper has seen merged or closed since then."""
        rows = self._db.execute(
            "SELECT repository, number FROM pull_requests WHERE phase = 'done' AND updated_at >= ?",
            (_utc(at),),
        ).fetchall()
        return [tuple(row) for row in rows]

    def rest_model(self, model: str, until: datetime) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO model_rest VALUES (?, ?) "
                "ON CONFLICT(model) DO UPDATE SET until = excluded.until",
                (model, until.astimezone(timezone.utc).isoformat()),
            )

    def resting_models(self, now: datetime) -> dict[str, datetime]:
        rows = self._db.execute("SELECT model, until FROM model_rest").fetchall()
        parsed = {row["model"]: datetime.fromisoformat(row["until"]) for row in rows}
        return {model: until for model, until in parsed.items() if until > now}

    def record_run_usage(
        self,
        at: datetime,
        repository: str,
        number: int,
        kind: str,
        model: str,
        usage: RunUsage | None,
        outcome: str,
        run_id: str = "",
    ) -> None:
        """One review, fix or build call; a run that reported nothing counts as zero."""
        counts = usage or RunUsage(0, 0, 0, 0, 0, None)
        with self._db:
            self._db.execute(
                "INSERT INTO run_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (_utc(at), repository, number, kind, model) + astuple(counts) + (outcome, run_id),
            )

    def last_run_id(self, repository: str, number: int, since: datetime) -> str:
        """The saved run of the newest model call for this PR or issue, if there was one."""
        row = self._db.execute(
            "SELECT run_id FROM run_usage WHERE repository = ? AND number = ? AND at >= ? "
            "ORDER BY rowid DESC LIMIT 1",
            (repository, number, _utc(since)),
        ).fetchone()
        return "" if row is None else row["run_id"]

    def models_of(self, problem: Problem) -> list[str]:
        """The models that were tried up to the problem's run, in the order they were tried.

        A try begins at the newest start event before the run. Runs from before v0.1.9 can miss
        that event; for them, a call more than 3 hours old belongs to an earlier try.
        """
        started = self._db.execute(
            "SELECT MAX(event.at) FROM run_usage AS run JOIN events AS event "
            "ON event.repository = run.repository AND event.number = run.number "
            "AND event.kind = iif(run.kind = 'build', 'builder', run.kind) || '_start' "
            "AND event.at <= run.at WHERE run.run_id = ?",
            (problem.run_id,),
        ).fetchone()[0]
        since = started or _utc(datetime.fromisoformat(problem.last_at) - timedelta(hours=3))
        rows = self._db.execute(
            "SELECT tried.model FROM run_usage AS run JOIN run_usage AS tried "
            "ON tried.repository = run.repository AND tried.number = run.number "
            "AND tried.kind = run.kind AND tried.rowid <= run.rowid "
            "WHERE run.run_id = ? AND run.run_id != '' AND tried.at >= ? ORDER BY tried.rowid",
            (problem.run_id, since),
        ).fetchall()
        return list(dict.fromkeys(row["model"] for row in rows))

    def model_runs(self, limit: int = 200) -> list[ModelRun]:
        """The newest model calls first."""
        rows = self._db.execute(
            "SELECT rowid, at, repository, number, kind, model, input + output, cost, outcome, "
            "run_id FROM run_usage ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [ModelRun(*row) for row in rows]

    def usage_since(self, since: datetime) -> list[ModelTotals]:
        rows = self._db.execute(
            "SELECT model, COUNT(*), SUM(outcome = 'limit'), SUM(input), SUM(output), "
            "SUM(reasoning), SUM(cache_read), SUM(cache_write), SUM(cost) "
            "FROM run_usage WHERE at >= ? GROUP BY model ORDER BY model",
            (since.astimezone(timezone.utc).isoformat(),),
        ).fetchall()
        return [ModelTotals(*row) for row in rows]

    def record_problem(
        self,
        source: str,
        severity: str,
        code: str,
        summary: str,
        detail: str,
        *,
        repository: str = "",
        number: int = 0,
        run_id: str = "",
        at: datetime,
    ) -> int:
        """Save a failure, or count it again while the same one is still open."""
        if severity not in _SEVERITIES:
            raise ValueError(f"Unknown problem severity: {severity}")
        when, detail = _utc(at), detail[-_DETAIL_CHARS:]
        same = (code, repository, number)
        where = "code = ? AND repository = ? AND number = ? AND resolved_at IS NULL"
        with self._db:
            updated = self._db.execute(
                "UPDATE problems SET count = count + 1, last_at = ?, severity = ?, summary = ?, "
                f"detail = ?, run_id = ? WHERE {where}",
                (when, severity, summary, detail, run_id, *same),
            )
            if updated.rowcount:
                query = f"SELECT id FROM problems WHERE {where}"
                return int(self._db.execute(query, same).fetchone()[0])
            added = self._db.execute(
                "INSERT INTO problems VALUES (NULL, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                (when, when, source, severity, *same, summary, detail, run_id),
            )
        return int(added.lastrowid)

    def problem(self, problem_id: int) -> Problem | None:
        row = self._db.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()
        return Problem(*row) if row is not None else None

    def problems(
        self,
        *,
        open_only: bool = True,
        repository: str | None = None,
        number: int | None = None,
        limit: int = 200,
    ) -> list[Problem]:
        """The newest failures first; None means any repository or number."""
        rows = self._db.execute(
            "SELECT * FROM problems WHERE (NOT ? OR resolved_at IS NULL) "
            "AND repository = COALESCE(?, repository) AND number = COALESCE(?, number) "
            "ORDER BY last_at DESC, id DESC LIMIT ?",
            (open_only, repository, number, limit),
        ).fetchall()
        return [Problem(*row) for row in rows]

    def open_problem_count(self) -> int:
        query = "SELECT COUNT(*) FROM problems WHERE resolved_at IS NULL"
        return int(self._db.execute(query).fetchone()[0])

    def resolve_problem(self, problem_id: int, at: datetime) -> None:
        with self._db:
            self._db.execute(
                "UPDATE problems SET resolved_at = ? WHERE id = ? AND resolved_at IS NULL",
                (_utc(at), problem_id),
            )

    def resolve_problems(self, code: str, repository: str, number: int, at: datetime) -> None:
        with self._db:
            self._db.execute(
                "UPDATE problems SET resolved_at = ? WHERE code = ? AND repository = ? "
                "AND number = ? AND resolved_at IS NULL",
                (_utc(at), code, repository, number),
            )

    def get_setting(self, key: str, default: str) -> str:
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return default if row is None else row["value"]

    def _write_setting(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO settings VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def set_setting(self, key: str, value: str) -> None:
        with self._db:
            self._write_setting(key, value)

    def load_queue(self) -> QueueState:
        rows = self._db.execute("SELECT repository, number FROM task_queue ORDER BY rank")
        return QueueState(
            tuple((row["repository"], row["number"]) for row in rows),
            self.get_setting("queue.mode", MIXED),
            tuple(json.loads(self.get_setting("queue.group_order", "[]"))),
        )

    def save_queue(self, state: QueueState) -> None:
        """Rewrite every rank at once; a task that left the queue loses its row."""
        now = datetime.now(timezone.utc).isoformat()
        with self._db:
            self._db.execute("UPDATE task_queue SET rank = -1")
            self._db.executemany(
                "INSERT INTO task_queue VALUES (?, ?, ?, ?, 0) "
                "ON CONFLICT(repository, number) DO UPDATE SET rank = excluded.rank",
                [(*key, rank, now) for rank, key in enumerate(state.sequence)],
            )
            self._db.execute("DELETE FROM task_queue WHERE rank = -1")
            self._write_setting("queue.mode", state.mode)
            self._write_setting("queue.group_order", json.dumps(state.group_order))

    def update_queue(self, change: Callable[[QueueState], QueueState]) -> QueueState:
        """Apply a change to the saved queue, with no other writer between read and save."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            saved = self.load_queue()
            state = change(saved)
            if state != saved:
                self.save_queue(state)
        return state

    def unseen_tasks(self) -> set[TaskKey]:
        rows = self._db.execute("SELECT repository, number FROM task_queue WHERE seen = 0")
        return {(row["repository"], row["number"]) for row in rows}

    def mark_seen(self, tasks: Iterable[TaskKey]) -> None:
        with self._db:
            self._db.executemany(
                "UPDATE task_queue SET seen = 1 WHERE repository = ? AND number = ?", tasks
            )

    def forget_setting(self, key: str) -> None:
        """Delete a setting and leave no copy of its value in the file or the WAL."""
        self._db.execute("PRAGMA secure_delete = ON")
        with self._db:
            self._db.execute("DELETE FROM settings WHERE key = ?", (key,))
        self._db.execute("VACUUM")
        self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def set_last_model(self, repo: str, number: int, model: str) -> None:
        self.set_setting(f"last_model/{repo}#{number}", model)

    def last_model(self, repo: str, number: int) -> str:
        return self.get_setting(f"last_model/{repo}#{number}", "")

    def set_asked_by(self, repo: str, number: int, model: str) -> None:
        self.set_setting(f"asked_by/{repo}#{number}", model)

    def asked_by(self, repo: str, number: int) -> str:
        """The review model that last asked for changes; empty when unknown."""
        return self.get_setting(f"asked_by/{repo}#{number}", "")

    def set_last_reviewed(self, repo: str, number: int, head_sha: str) -> None:
        self.set_setting(f"last_reviewed/{repo}#{number}", head_sha)

    def last_reviewed(self, repo: str, number: int) -> str:
        """The commit this PR's newest recorded verdict is about, or "" when it has none."""
        return self.get_setting(f"last_reviewed/{repo}#{number}", "")

    def set_focus_pr(self, repo: str, number: int) -> None:
        self.set_setting("focus_pr", f"{repo}#{number}")

    def focus_pr(self) -> tuple[str, int] | None:
        repo, _, number = self.get_setting("focus_pr", "").rpartition("#")
        return (repo, int(number)) if repo and number.isdigit() else None

    def clear_focus_pr(self) -> None:
        self.set_setting("focus_pr", "")

    def close(self) -> None:
        self._db.close()
