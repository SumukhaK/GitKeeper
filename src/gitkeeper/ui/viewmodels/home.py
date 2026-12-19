"""The Home landing view model: auth, start/stop and the activity log."""

from __future__ import annotations

import re
import sqlite3
import subprocess
import threading
import time
from contextlib import suppress
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import ladder, model_catalog, process, state, usage
from gitkeeper.relay.autopilot import off_status
from gitkeeper.relay.store import ModelTotals
from gitkeeper.relay.token import gh_token_provider
from gitkeeper.ui.i18n import Translator

_MAX_ENTRIES = 200
AUTH_COMMANDS = "gh auth login\ngh auth setup-git\nopencode auth login"
_METER_KEYS = {
    "rolling": "quota.plan5h",
    "weekly": "quota.planWeek",
    "monthly": "quota.planMonth",
}
_ERROR_KEYS = {
    "missing key": "quota.error.missingKey",
    "unauthorized": "quota.error.unauthorized",
    "unreachable": "quota.error.unreachable",
    "malformed response": "quota.error.unreachable",
}
_GO_PREFIX = "opencode-go/"
_USAGE_PERIODS = ("today", "week")
_USAGE_REFRESH = timedelta(seconds=30)


def _compact(count: int) -> str:
    if count < 1000:
        return str(count)
    if count < 1_000_000:
        return f"{count / 1000:.1f}k"
    return f"{count / 1_000_000:.1f}M"


def _dollars(cost: float) -> str:
    return f"${cost:.2f}" if cost == 0 or cost >= 0.01 else f"${cost:.4f}"


def default_auth_check() -> str:
    try:
        gh_token_provider()()
        catalog = model_catalog.list_models()
    except (OSError, QueueError) as error:
        return str(error)
    if catalog.error:
        return catalog.error
    return (
        ""
        if catalog.models
        else "No models are available. Sign in to a provider with opencode auth login."
    )


_MODEL_NOTICES = {
    "no_review": ("WARN", "None of your review models are available. Pick models in Settings."),
    "no_worker": ("WARN", "None of your worker models are available. Pick models in Settings."),
    "skipped": ("INFO", "Skipped, not signed in: {models}"),
}


def default_open_terminal(commands: str) -> str:
    try:
        subprocess.Popen(["wt.exe", "powershell", "-NoExit", "-Command", commands])
    except OSError:
        QGuiApplication.clipboard().setText(commands)
        return "Windows Terminal not found; the commands are copied to the clipboard."
    return "Opened Windows Terminal with the sign-in commands."


def default_run_command(command: str, timeout: int):
    return process.run(command, shell=True, capture_output=True, text=True, timeout=timeout)


def mascot_pose(state: str, stage: str, queue: int) -> str:
    """Map the Home state and autopilot stage to one kitsune pose."""
    text = stage.lower()
    if "blocked" in text or "error" in text or state == "error":
        return "droop"
    if state in ("authenticating", "auth_needed") or "auth" in text:
        return "tilt"
    if state in ("paused", "stopped"):
        return "sleepy"
    for words, pose in (
        (("merged",), "leap"),
        (("done",), "sleep"),
        (("rest", "waiting"), "clock"),
        (("review",), "scroll"),
        (("fix", "changes requested"), "wrench"),
        (("ci", "check", "build"), "gear"),
    ):
        if any(word in text for word in words):
            return pose
    if "resumed" in text or "starting" in text:
        return "stretch"
    return "sleep" if state == "idle" and queue == 0 else "sit"


class HomeViewModel(QObject):
    changed = Signal()
    _quota_loaded = Signal(object)
    _next_task_loaded = Signal(object, str)
    _builder_progress = Signal(str)
    _builder_finished = Signal(str, str)
    _connections_loaded = Signal(object, str)
    _start_checked = Signal(str)
    _auth_checked = Signal(str)
    account_seen = Signal(str)
    autopilot_changed = Signal(bool)
    _retry_done = Signal(object, object)

    def __init__(
        self,
        store=None,
        auth_check=None,
        now=None,
        start_runtime=None,
        stop_runtime=None,
        open_terminal=None,
        run_command=None,
        connection_check=None,
        retry_timeout=120,
        connections_async=False,
        quota_provider=None,
        quota_key=None,
        ladders=None,
        translator=None,
        quota_async=True,
        next_task=None,
        next_task_async=True,
        next_task_interval=60.0,
        next_task_clock=None,
        start_builder=None,
        builder_async=True,
        utcnow=None,
    ) -> None:
        super().__init__()
        self._store = store
        self._auth_check = auth_check or default_auth_check
        self._now = now or datetime.now
        self._start_runtime = start_runtime
        self._stop_runtime = stop_runtime
        self._open_terminal = open_terminal
        self._run_command = run_command
        self._connection_check = connection_check
        self._connections_async = connections_async
        self._connections_loading = False
        self._connections_thread = None
        self._auth_thread = None
        self._retry_thread = None
        self._retry_timeout = retry_timeout
        self._auth_failures, self._status_map = 0, {}
        self._state, self._status, self._stage = "idle", "Idle", ""
        self._loop_stopped = False
        self._current_pr, self._queue = "", 0
        self._current_pr_number, self._current_review_rounds = 0, 0
        self._current_phase = ""
        self._started_at, self._elapsed = None, "00:00"
        self._progress_started, self._progress_label = None, ""
        self._autopilot_on = False
        self._applying_autopilot = False
        self._auth = "unknown"
        self._entries: list[dict[str, str]] = []
        self._auto_follow = True
        self._quota_provider, self._ladders = quota_provider, ladders
        self._quota_key = quota_key
        self._quota_async, self._quota_thread = quota_async, None
        self._utcnow = utcnow or (lambda: datetime.now(timezone.utc))
        self._translator = translator or Translator()
        self._quota = usage.UsageSnapshot()
        self._quota_rows: list[dict] = []
        self._quota_error = self._quota_updated = self._quota_source = ""
        self._quota_loading = False
        self._usage_period, self._usage_rows, self._usage_loaded_at = "today", [], None
        self._next_task = next_task
        self._next_task_async = next_task_async
        self._next_task_interval = next_task_interval
        self._next_task_clock = next_task_clock or time.monotonic
        self._next_task_fetched_at = None
        self._next_task_thread = None
        self._next_task_value = None
        self._next_task_loading = False
        self._next_task_error = ""
        self._start_builder = start_builder
        self._builder_async = builder_async
        self._builder_thread = None
        self._builder_state = "idle"
        self._builder_message = ""
        if translator is not None:
            translator.changed.connect(self.changed.emit)
        self._quota_loaded.connect(self._apply_quota)
        self._next_task_loaded.connect(self._apply_next_task)
        self._builder_progress.connect(self._builder_line)
        self._builder_finished.connect(self._apply_builder)
        self._connections_loaded.connect(self._connections_refreshed)
        self._start_checked.connect(self._finish_start)
        self._auth_checked.connect(self._finish_check_auth)
        self._retry_done.connect(self._finish_retry)
        if self._store is not None:
            with suppress(sqlite3.Error, QueueError):
                if ladder.is_paused(self._store):
                    self._state, self._status = "paused", "Autopilot off"
        self.tick()

    state = Property(str, lambda self: self._state, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    stage = Property(str, lambda self: self._stage, notify=changed)
    currentPr = Property(str, lambda self: self._current_pr, notify=changed)
    currentPrNumber = Property(int, lambda self: self._current_pr_number, notify=changed)
    currentReviewRounds = Property(int, lambda self: self._current_review_rounds, notify=changed)
    currentPhase = Property(str, lambda self: self._current_phase, notify=changed)
    maxReviewRounds = Property(int, lambda self: state.MAX_REVIEW_ROUNDS, notify=changed)
    hasCurrentReview = Property(bool, lambda self: self._current_pr_number > 0, notify=changed)
    queue = Property(int, lambda self: self._queue, notify=changed)
    elapsed = Property(str, lambda self: self._elapsed, notify=changed)
    activity = Property("QVariantList", lambda self: self._entries, notify=changed)
    autoFollow = Property(bool, lambda self: self._auto_follow, notify=changed)
    authStatus = Property(str, lambda self: self._auth, notify=changed)
    githubAccount = Property(str, lambda self: self._status_map.get("account", ""), notify=changed)
    authFallback = Property(bool, lambda self: self._auth_failures >= 2, notify=changed)
    authCommands = Property(str, lambda self: AUTH_COMMANDS, notify=changed)
    mascotPose = Property(
        str, lambda self: mascot_pose(self._state, self._stage, self._queue), notify=changed
    )
    quotaError = Property(str, lambda self: self._quota_error, notify=changed)
    quotaUpdated = Property(str, lambda self: self._quota_updated, notify=changed)
    quotaStale = Property(
        bool, lambda self: bool(self._quota_error and self._quota.meters), notify=changed
    )
    quotaMeters = Property("QVariantList", lambda self: self._meters(), notify=changed)
    quotaReviewRows = Property("QVariantList", lambda self: self._rows("review"), notify=changed)
    quotaWorkerRows = Property("QVariantList", lambda self: self._rows("worker"), notify=changed)
    quotaSource = Property(str, lambda self: self._source(), notify=changed)
    tracksGo = Property(bool, lambda self: self._tracks_go(), notify=changed)
    usagePeriod = Property(str, lambda self: self._usage_period, notify=changed)
    usageRows = Property("QVariantList", lambda self: self._usage_rows, notify=changed)
    nextTaskRepository = Property(str, lambda self: self._task("repository", ""), notify=changed)
    nextTaskNumber = Property(int, lambda self: self._task("number", 0), notify=changed)
    nextTaskTitle = Property(str, lambda self: self._task("title", ""), notify=changed)
    nextTaskUrl = Property(str, lambda self: self._task("url", ""), notify=changed)
    nextTaskState = Property(
        str,
        lambda self: "error" if self._next_task_error else self._task("state", "none"),
        notify=changed,
    )
    nextTaskBlockedBy = Property(
        "QVariantList", lambda self: list(self._task("blocked_by", ())), notify=changed
    )
    nextTaskBranch = Property(str, lambda self: self._task("branch", ""), notify=changed)
    nextTaskPrompt = Property(str, lambda self: self._task("prompt", ""), notify=changed)
    nextTaskModel = Property(str, lambda self: self._next_task_model(), notify=changed)
    nextTaskPromptAvailable = Property(
        bool, lambda self: self._task("prompt_available", False), notify=changed
    )
    nextTaskLoading = Property(bool, lambda self: self._next_task_loading, notify=changed)
    nextTaskError = Property(str, lambda self: self._next_task_error, notify=changed)
    hasNextTask = Property(bool, lambda self: self._next_task_value is not None, notify=changed)
    builderState = Property(str, lambda self: self._builder_state, notify=changed)
    builderMessage = Property(str, lambda self: self._builder_message, notify=changed)

    def _task(self, name: str, default):
        return getattr(self._next_task_value, name, default) if self._next_task_value else default

    def _next_task_model(self) -> str:
        ladders = self._ladders() if self._ladders else ((), ())
        return ladders[1][0] if len(ladders) > 1 and ladders[1] else ""

    def _source(self) -> str:
        source = self._quota_source
        return (
            self._translator.text(f"quota.source.{source}")
            if source in ("official", "server")
            else ""
        )

    def _meters(self) -> list[dict]:
        t = self._translator.text
        rows = []
        for meter in self._quota.meters:
            percent = t("quota.limitUnknown")
            if meter.percent is not None:
                percent = t("quota.percent").replace("{percent}", f"{meter.percent:.0f}")
            rows.append(
                {
                    "id": meter.name,
                    "label": t(_METER_KEYS[meter.name]),
                    "percent": percent,
                    "reset": self._reset(meter),
                    "bar": min(100.0, max(0.0, meter.percent or 0.0)),
                }
            )
        return rows

    def _reset(self, meter) -> str:
        t = self._translator.text
        if not meter.resets_at:
            return t("quota.resetUnknown")
        try:
            when = datetime.fromisoformat(meter.resets_at.replace("Z", "+00:00"))
        except ValueError:
            return t("quota.reset").replace("{time}", meter.resets_at)
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        if meter.name == "rolling":
            minutes = max(0, int((when - self._utcnow()).total_seconds() // 60))
            value = f"{minutes // 60}h{minutes % 60:02d}m"
        elif meter.name == "weekly":
            value = when.strftime("%a %H:%M UTC")
        else:
            value = when.strftime("%d %b").lstrip("0")
        return t("quota.reset").replace("{time}", value)

    def _rows(self, role: str) -> list[dict]:
        t, rows = self._translator.text, []
        for row in self._quota_rows:
            if row["role"] != role:
                continue
            spent, limit = row["spent"], row["limit"]
            if not row["known"] or limit in (None, 0):
                value, bar = t("quota.limitUnknown"), 0.0
            elif spent is None:
                value, bar = t("quota.usageUnknown"), 0.0
            else:
                used = min(100, round(spent / limit * 100))
                value = (
                    t("quota.usedLeft")
                    .replace("{used}", str(used))
                    .replace("{left}", str(100 - used))
                )
                bar = float(used)
            rows.append(
                {
                    "role": role,
                    "model": row["model"].removeprefix(_GO_PREFIX),
                    "value": value,
                    "bar": bar,
                }
            )
        return rows

    def _ladder_pair(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """The review and worker ladders; a missing one is empty."""
        ladders = tuple(self._ladders()) if self._ladders else ()
        return (*ladders, (), ())[:2]

    def _tracks_go(self) -> bool:
        key = self._quota_key() if self._quota_key is not None else ""
        return usage.tracks_go(self._ladder_pair(), bool(key))

    @Slot(str)
    def setUsagePeriod(self, period: str) -> None:
        if period in _USAGE_PERIODS and period != self._usage_period:
            self._usage_period = period
            self._load_usage()

    def _load_usage(self) -> None:
        """GitKeeper's own runs per ladder model, for any provider."""
        now = self._utcnow()
        if self._usage_period == "week":
            since = now - timedelta(days=7)
        else:
            since = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        totals, resting = {}, {}
        if self._store is not None:
            with suppress(sqlite3.Error):
                totals = {row.model: row for row in self._store.usage_since(since)}
                resting = self._store.resting_models(now)
        review, worker = self._ladder_pair()
        self._usage_rows = [
            self._usage_row(model, totals.get(model), resting.get(model))
            for model in dict.fromkeys((*review, *worker))
        ]
        self._usage_loaded_at = self._now()
        self.changed.emit()

    def _usage_row(self, model: str, totals, resting_until) -> dict:
        t = self._translator.text
        totals = totals or ModelTotals(model, 0, 0, 0, 0, 0, 0, 0, None)
        resting = ""
        if resting_until is not None:
            time_text = resting_until.astimezone().strftime("%H:%M")
            resting = t("usage.resting").replace("{time}", time_text)
        return {
            "model": model,
            "runs": t("usage.runs")
            .replace("{runs}", str(totals.runs))
            .replace("{limited}", str(totals.limited)),
            "tokens": t("usage.tokens").replace("{tokens}", _compact(totals.input + totals.output)),
            "cached": t("usage.cached")
            .replace("{read}", _compact(totals.cache_read))
            .replace("{write}", _compact(totals.cache_write)),
            "cost": t("usage.costUnknown") if totals.cost is None else _dollars(totals.cost),
            "resting": resting,
        }

    def _snapshot(self, refresh: bool, key: str | None = None):
        try:
            return self._quota_provider.snapshot(refresh=refresh, key=key)
        except (OSError, ValueError, sqlite3.Error):
            return usage.UsageSnapshot(error="unreachable")

    def _fetch_quota(self, refresh: bool) -> None:
        self._load_usage()
        if self._quota_provider is None or self._quota_loading or not self._tracks_go():
            return
        key = self._quota_key() if self._quota_key is not None else None
        self._quota_loading = True
        self.changed.emit()
        if not self._quota_async:
            return self._apply_quota(self._snapshot(refresh, key))
        self._quota_thread = threading.Thread(
            target=lambda: self._quota_loaded.emit(self._snapshot(refresh, key)),
            name="gitkeeper-quota",
            daemon=True,
        )
        self._quota_thread.start()

    def _apply_quota(self, snapshot) -> None:
        self._quota_loading = False
        if snapshot.error:
            self._quota_error = self._translator.text(
                _ERROR_KEYS.get(snapshot.error, "quota.error.unreachable")
            )
        else:
            self._quota, self._quota_error = snapshot, ""
            self._quota_source = snapshot.source
            self._quota_updated = self._now().strftime("%H:%M:%S")
            self._quota_rows = usage.ladder_rows(snapshot, *self._ladder_pair())
        self.changed.emit()

    @Slot()
    def refreshQuota(self) -> None:
        self._fetch_quota(True)

    @Slot()
    def pollQuota(self) -> None:
        self._fetch_quota(False)

    def _load_next_task(self, load):
        try:
            return load(), ""
        except QueueError as error:
            return None, str(error)
        except (OSError, ValueError):
            return None, "The next task could not be loaded."

    def _fetch_next_task(self, *, force: bool = False) -> None:
        if self._next_task is None or self._next_task_loading:
            return
        now = self._next_task_clock()
        if (
            not force
            and self._next_task_fetched_at is not None
            and now - self._next_task_fetched_at < self._next_task_interval
        ):
            return
        self._next_task_fetched_at = now
        self._next_task_loading = True
        self.changed.emit()
        load = self._next_task
        if not self._next_task_async:
            return self._apply_next_task(*self._load_next_task(load))
        self._next_task_thread = threading.Thread(
            target=lambda: self._next_task_loaded.emit(*self._load_next_task(load)),
            name="gitkeeper-next-task",
            daemon=True,
        )
        self._next_task_thread.start()

    def _apply_next_task(self, task, error: str) -> None:
        self._next_task_loading = False
        self._next_task_thread = None
        if error:
            self._next_task_error = error
        else:
            self._next_task_value, self._next_task_error = task, ""
        self.changed.emit()

    @Slot()
    def refreshNextTask(self) -> None:
        """Poll-tick refresh: at most one lookup per configured interval."""
        self._fetch_next_task()

    @Slot()
    def reloadNextTask(self) -> None:
        """Owner refresh: ignore the interval and look up the task now."""
        self._fetch_next_task(force=True)

    @Slot(str, int)
    def startBuilder(self, repository: str, number: int) -> None:
        if self._start_builder is None or self._builder_thread is not None:
            return
        task = self._next_task_value
        if task is None or task.repository != repository or task.number != number:
            self._builder_state, self._builder_message = (
                "failed",
                ("The task is no longer available."),
            )
            self.changed.emit()
            return
        self._builder_state, self._builder_message = "starting", ""
        self.changed.emit()
        if not self._builder_async:
            self._apply_builder(*self._run_builder(task))
            return
        self._builder_thread = threading.Thread(
            target=lambda: self._builder_finished.emit(*self._run_builder(task)),
            name="gitkeeper-builder",
            daemon=True,
        )
        self._builder_thread.start()

    def _run_builder(self, task) -> tuple[str, str]:
        try:
            return self._start_builder(task, self._builder_progress.emit), ""
        except (QueueError, OSError, ValueError, sqlite3.Error) as error:
            return "", str(error)

    @Slot(str)
    def _builder_line(self, message: str) -> None:
        self._builder_state = "running"
        self._builder_message = message
        self.append("INFO", message)
        self.changed.emit()

    def _apply_builder(self, status: str, error: str) -> None:
        self._builder_thread = None
        if error:
            self._builder_state, self._builder_message = "failed", error
            self.append("ERROR", f"Builder failed: {error}")
        else:
            done = status.startswith("opened")
            self._builder_state = "done" if done else "failed"
            self._builder_message = status
            self.append("OK" if done else "WARN", f"Builder: {status}")
            if done:
                self.reloadNextTask()
        self.changed.emit()

    @Slot(str, str)
    def append(self, level: str, message: str) -> None:
        entry = {"time": self._now().strftime("%H:%M:%S"), "level": level, "message": message}
        self._entries = (self._entries + [entry])[-_MAX_ENTRIES:]
        self.changed.emit()

    @Slot(bool)
    def setAutoFollow(self, follow: bool) -> None:
        self._auto_follow = follow
        self.changed.emit()

    def _current_record(self, active):
        if not active:
            return None
        number = self._current_pr.lstrip("#")
        if number.isdigit():
            for record in active:
                if record.number == int(number):
                    return record
        with suppress(sqlite3.Error):
            focus = self._store.focus_pr()
        if focus is not None:
            for record in active:
                if (record.repository, record.number) == focus:
                    return record
        return active[0]

    def _apply_current_record(self, record) -> None:
        if record is None:
            self._current_pr_number, self._current_review_rounds = 0, 0
            self._current_phase = ""
            return
        self._current_pr_number = record.number
        self._current_review_rounds = record.review_rounds
        self._current_phase = record.phase.value

    @Slot()
    def tick(self) -> None:
        active = []
        if self._store is not None:
            with suppress(sqlite3.Error, QueueError):
                active = self._store.list_active()
                self._queue = len(active)
                self._apply_current_record(self._current_record(active))
        if self._state == "paused":
            self._stage = off_status(active)
        if self._started_at is not None:
            seconds = max(0, int((self._now() - self._started_at).total_seconds()))
            self._elapsed = f"{seconds // 60:02d}:{seconds % 60:02d}"
        loaded = self._usage_loaded_at
        if loaded is None or self._now() - loaded >= _USAGE_REFRESH:
            self._load_usage()
        if self._progress_started is not None and self._state != "paused":
            seconds = max(0, int((self._now() - self._progress_started).total_seconds()))
            self._stage = f"{self._progress_label} · {seconds // 60}:{seconds % 60:02d}"
        self.changed.emit()

    def _set_autopilot(self, enabled: bool) -> bool:
        if self._store is not None:
            try:
                ladder.set_on(self._store, enabled)
            except (sqlite3.Error, QueueError) as error:
                self._state, self._status, self._stage = "error", "Error", str(error)
                self.append("ERROR", f"Could not update autopilot: {error}")
                return False
        if not enabled:
            self._progress_started, self._progress_label = None, ""
        self._autopilot_on = enabled
        self._applying_autopilot = True
        try:
            self.autopilot_changed.emit(enabled)
        finally:
            self._applying_autopilot = False
        return True

    @Slot(bool)
    def followAutopilot(self, enabled: bool) -> None:
        """Apply the header switch's on/off choice to runtime and Home state."""
        if self._applying_autopilot:
            return
        if enabled:
            if self._autopilot_on and self._state == "working":
                return
            self.resume()
        else:
            if not self._autopilot_on and self._state in ("paused", "auth_needed"):
                return
            self.stop()

    def _check_connection(self) -> tuple[dict, str]:
        try:
            if self._connection_check is None:
                return {}, self._auth_check()
            return dict(self._connection_check()), ""
        except (OSError, QueueError, ValueError) as error:
            return {}, str(error)

    def _apply_connection(self, status: dict, error: str) -> str:
        if status:
            self._status_map = status
        if status.get("account"):
            self.account_seen.emit(status["account"])
        return error

    def _connections_refreshed(self, status: dict, error: str) -> None:
        self._connections_loading = False
        self._apply_connection(status, error)
        self.changed.emit()

    @Slot()
    def refreshConnections(self) -> None:
        if self._connections_loading:
            return
        self._connections_loading = True
        if not self._connections_async:
            self._connections_refreshed(*self._check_connection())
            return
        self._connections_thread = threading.Thread(
            target=lambda: self._connections_loaded.emit(*self._check_connection()),
            name="gitkeeper-connections",
            daemon=True,
        )
        self._connections_thread.start()

    def _begin_sign_in(self) -> None:
        self._auth = "checking"
        self.changed.emit()

    def _apply_sign_in(self, error: str) -> str:
        self._auth = "signed_out" if error else "signed_in"
        self._auth_failures = 0 if not error else self._auth_failures + 1
        if error:
            self.append("ERROR", f"Auth failed: {error}")
        return error

    def _sign_in_check(self) -> str:
        return self._apply_connection(*self._check_connection())

    @Slot()
    def checkAuth(self) -> None:
        self._begin_sign_in()
        if not self._connections_async:
            self._finish_check_auth(self._sign_in_check())
            return
        self._auth_thread = threading.Thread(
            target=lambda: self._auth_checked.emit(self._sign_in_check()),
            name="gitkeeper-auth-check",
            daemon=True,
        )
        self._auth_thread.start()

    def _finish_check_auth(self, error: str) -> None:
        if not self._apply_sign_in(error):
            self.append("OK", "GitHub and OpenCode are signed in.")
            self._append_model_notices()
        self.changed.emit()

    def _append_model_notices(self) -> None:
        if self._store is None or self._ladders is None:
            return
        try:
            catalog = ladder.saved_catalog(self._store)
            review, worker = self._ladders()
        except sqlite3.Error:
            return
        if catalog is None:
            return
        for code, models in ladder.model_notices(review, worker, catalog):
            level, text = _MODEL_NOTICES[code]
            self.append(level, text.format(models=", ".join(models)))

    @Slot()
    def start(self) -> None:
        self._state, self._status, self._stage = "authenticating", "Authenticating", "Checking"
        self.append("INFO", "Checking authentication…")
        self._begin_sign_in()
        if not self._connections_async:
            self._finish_start(self._sign_in_check())
            return
        self._auth_thread = threading.Thread(
            target=lambda: self._start_checked.emit(self._sign_in_check()),
            name="gitkeeper-start-auth",
            daemon=True,
        )
        self._auth_thread.start()

    def _finish_start(self, error: str) -> None:
        if self._apply_sign_in(error):
            if self._stop_runtime is not None:
                self._stop_runtime()
            self._started_at = None
            if self._set_autopilot(False):
                self._state, self._status, self._stage = "auth_needed", "Auth needed", "Sign in"
            return self.tick()
        if not self._set_autopilot(True):
            return self.tick()
        if self._start_runtime is not None:
            self._start_runtime()
        self._state, self._status, self._stage = "working", "Working", "Autopilot resumed"
        self._loop_stopped = False
        self._started_at, self._elapsed = self._now(), "00:00"
        self.append("OK", "Signed in; autopilot resumed.")
        self._append_model_notices()
        self.tick()

    @Slot()
    def resume(self) -> None:
        if not self._set_autopilot(True):
            return self.tick()
        if self._start_runtime is not None:
            self._start_runtime()
        self._state, self._status, self._stage = "working", "Working", "Autopilot resumed"
        self._started_at, self._elapsed = self._now(), "00:00"
        self.append("OK", "Autopilot resumed.")
        self.tick()

    @Slot()
    def stop(self) -> None:
        if self._stop_runtime is not None:
            self._stop_runtime()
        self._started_at = None
        if self._set_autopilot(False):
            self._state, self._status, self._stage = "paused", "Autopilot off", ""
            self.append("INFO", "Autopilot off.")
        self.tick()

    @Slot()
    def openTerminal(self) -> None:
        opener = self._open_terminal or default_open_terminal
        try:
            notice = opener(AUTH_COMMANDS)
        except OSError as error:
            notice = f"Could not open a terminal: {error}"
        self.append("INFO", notice)

    @Slot(str)
    def retryAuth(self, command: str) -> None:
        command = command.strip()
        if not command:
            return self.append("ERROR", "Enter a command to run.")
        self.append("WARN", "This command runs locally on your machine.")
        if not self._connections_async:
            self._finish_retry(*self._run_retry(command))
            return
        self._retry_thread = threading.Thread(
            target=lambda: self._retry_done.emit(*self._run_retry(command)),
            name="gitkeeper-auth-retry",
            daemon=True,
        )
        self._retry_thread.start()

    def _run_retry(self, command: str) -> tuple[object, object]:
        try:
            return (self._run_command or default_run_command)(command, self._retry_timeout), None
        except (subprocess.TimeoutExpired, OSError) as error:
            return None, error

    def _finish_retry(self, result, error) -> None:
        if isinstance(error, subprocess.TimeoutExpired):
            self.append("ERROR", f"Command timed out after {self._retry_timeout} seconds.")
        elif error is not None:
            self.append("ERROR", f"Command could not run: {error}")
        else:
            output = ((result.stdout or "") + (result.stderr or "")).strip()
            self.append(
                "INFO" if result.returncode == 0 else "WARN",
                output or f"Exit code {result.returncode}.",
            )
        self.checkAuth()

    @Slot(str)
    def autopilotStatus(self, status: str) -> None:
        if not status:
            return
        lowered = status.lower()
        running = (
            " in progress" in lowered or "reviewing with" in lowered or "fixing with" in lowered
        )
        if status == self._stage or status == self._progress_label:
            return
        if running:
            self._progress_label = status
            self._progress_started = self._now()
        else:
            self._progress_label = ""
            self._progress_started = None
        level = (
            "ERROR"
            if "error" in lowered
            else "OK"
            if any(word in lowered for word in ("merged", "approved", "cleared", "done"))
            else "INFO"
        )
        stopped = lowered.startswith(("autopilot stopped:", "watching github stopped:"))
        self._stage = status.split(": ", 1)[-1] if stopped else status
        found = re.search(r"#(\d+)", status)
        self._current_pr = f"#{found.group(1)}" if found else self._current_pr
        if stopped:
            self._loop_stopped = True
            self._state, self._status = "stopped", "Autopilot stopped"
        elif (
            not self._loop_stopped
            and self._state in ("idle", "stopped")
            and not lowered.startswith(("idle", "autopilot"))
        ):
            self._state, self._status = "working", "Working"
        self.append(level, status)
        self.tick()
