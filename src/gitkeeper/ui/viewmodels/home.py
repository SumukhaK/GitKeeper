"""The Home landing view model: auth, start/stop and the activity log."""

from __future__ import annotations

import logging
import re
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from gitkeeper.queue.errors import GitHubUnavailable, QueueError
from gitkeeper.relay import ladder, live_steps, model_catalog, process, state, usage
from gitkeeper.relay.autopilot import off_status
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.token import gh_token_provider
from gitkeeper.ui.i18n import Translator
from gitkeeper.ui.viewmodels import home_snapshot
from gitkeeper.ui.viewmodels.kitsune import HOUSEHOLD, Household, tails_for
from gitkeeper.ui.viewmodels.role_cards import (
    PICK_MODELS,
    as_row,
    builder_card,
    builds_off_line,
    first_waiting,
    fix_row,
    on_its_way,
    pick,
    queued_row,
    reviewer_rows,
    summary,
)

_log = logging.getLogger(__name__)
_LOG_LEVELS = {"WARN": logging.WARNING, "ERROR": logging.ERROR}

_MAX_ENTRIES = 200
# Without a console of its own, PowerShell started by the windowed app has nowhere to show.
_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
_OPENCODE_ONLY = [{"login_hint": OpenCodeEngine.login_hint}]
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
_USAGE_PERIODS = ("today", "week")
_USAGE_REFRESH = timedelta(seconds=30)
_STATE_HEADLINES = {
    "authenticating": "headline.checking",
    "auth_needed": "headline.signIn",
    "error": "headline.error",
    "stopped": "headline.stopped",
}
_STATE_MOODS = {"authenticating": "waiting"}  # Every other such state is a problem.
_NO_BUILD_STATES = ("authenticating", "auth_needed", "paused")
_BUILD_WAITS = {
    "authenticating": "nextTask.signingIn",
    "auth_needed": "nextTask.signIn",
    "paused": "nextTask.paused",
    "idle": "nextTask.paused",
}
_ROLES = ("builder", "reviewer")
_NOTHING_RUNS = "Stopped. Nothing is running."
_STEP_LINE = re.compile(r"#\d+: ")
# What a fix run says: a build model does it, so Activity names the builder.
_FIX_LINE = re.compile(
    r"#\d+: (?:fix(?:ing)? |(?:not )?pushed by |no push by |description updated by "
    r"|blocked: (?:worker_no_progress|size_cap)|waiting: all worker models resting)"
)
_CI_LINE = re.compile(r"(?:#\d+: |idle: )?(?:waiting for )?CI\b")
_REVIEW_PHASES = (state.Phase.review_needed, state.Phase.awaiting_verdict)
_FIX_PHASES = (state.Phase.changes_requested, state.Phase.ci_failed)
_OWNER_TURNS = (
    (state.Phase.ready_to_merge, "reviewer.ready", "ready"),
    (state.Phase.blocked, "reviewer.blocked", "problem"),
)
_OFF_WAITS = ((_REVIEW_PHASES, "reviewer.waitsReview"), (_FIX_PHASES, "reviewer.waitsFix"))
_RUNNING = re.compile(r"#(\d+): (review|fix)(?:ing)?(?: in progress| with (\S+))")
_BUILDING = re.compile(r"#(\d+): building(?: with (\S+))?")


def _in_sentence(text: str) -> str:
    return text[0].lower() + text[1:]


def _action(translate, kind: str, number, model) -> str:
    """What runs now, such as "reviewing #604 with step-5"; a run may not name its model."""
    if model:
        return _in_sentence(translate(f"footer.{kind}").format(n=number, model=model))
    return translate(f"headline.{kind}").format(n=number)


def _running_action(translate, label: str, active) -> str:
    match = _RUNNING.search(label)
    if match is None or int(match.group(1)) not in {record.number for record in active}:
        return ""
    number, kind, model = match.groups()
    return _action(translate, kind, number, model)


def _named(translate, key: str, record) -> str:
    return " · " + translate(key).format(n=record.number)


def _owner_turn(translate, data) -> tuple[str, str]:
    """The pull request that the owner comes to first, as the Reviewer card picks it."""
    for phase, key, mood in _OWNER_TURNS:
        if record := pick(data, phase):
            return _named(translate, key, record), mood
    return "", "none"


def _waiting_pr(translate, data, *situations) -> str:
    """The next pull request of the first situation that has one, as the cards name it."""
    for phases, key in situations:
        if record := first_waiting(data, phases):
            return _named(translate, key, record)
    return ""


def compact(count: int) -> str:
    if count < 1000:
        return str(count)
    if count < 1_000_000:
        return f"{count / 1000:.1f}k"
    return f"{count / 1_000_000:.1f}M"


def dollars(cost: float) -> str:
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
        else f"No models are available. Sign in to a provider with {OpenCodeEngine.login_hint}."
    )


_MODEL_NOTICES = {
    "no_review": ("WARN", "None of your review models are available. Pick models in Settings."),
    "no_worker": ("WARN", "None of your worker models are available. Pick models in Settings."),
    "skipped": ("INFO", "Skipped, not signed in: {models}"),
}


def auth_commands(status: dict, github: bool = False) -> str:
    """What signs in to each used engine, after GitHub when that is asked for or not signed in."""
    commands = [engine["login_hint"] for engine in status.get("engines", _OPENCODE_ONLY)]
    if github or status.get("github") != "signed in":
        commands = ["gh auth login", "gh auth setup-git", *commands]
    return "\n".join(commands)


def default_open_terminal(commands: str) -> str:
    """Open a window that runs the commands; Windows 10 may have PowerShell only."""
    powershell = ["powershell", "-NoExit", "-Command", commands]
    for name, argv, flags in (
        ("Windows Terminal", ["wt.exe", *powershell], 0),
        ("PowerShell", powershell, _NEW_CONSOLE),
    ):
        try:
            subprocess.Popen(argv, creationflags=flags)
        except OSError as error:
            _log.warning("%s did not open: %s", name, error)
        else:
            return f"Opened {name} with the sign-in commands."
    QGuiApplication.clipboard().setText(commands)
    raise OSError("the sign-in commands are copied, paste them into one yourself.")


def default_run_command(command: str, timeout: int):
    return process.run(command, shell=True, capture_output=True, text=True, timeout=timeout)


def actor(message: str) -> str:
    """Whose line this is in Activity; empty for GitKeeper itself."""
    if message.startswith("Builder") or _FIX_LINE.match(message):
        return "builder"
    if _CI_LINE.match(message):
        return "ci"
    return "reviewer" if _STEP_LINE.match(message) else ""


class HomeViewModel(QObject):
    changed = Signal()
    _quota_loaded = Signal(object)
    _store_read = Signal(object)
    _worker_done = Signal()
    _next_task_loaded = Signal(object, str, bool)
    _builder_progress = Signal(str)
    _builder_finished = Signal(str, str)
    _connections_loaded = Signal(object, str)
    _start_checked = Signal(str)
    _auth_checked = Signal(str)
    account_seen = Signal(str)
    autopilot_changed = Signal(bool)
    nothing_runs = Signal(str)
    openReviews = Signal(str, int)
    snapshot_read = Signal(object)
    _retry_done = Signal(object, object)

    def __init__(
        self,
        store=None,
        auth_check=None,
        autopilot_on=None,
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
        templates=None,
        translator=None,
        translate: Callable[[str], str] | None = None,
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
        self._connections_loading = self._connections_due = False
        self._connections_thread = None
        self._auth_thread = None
        self._retry_thread = None
        self._retry_timeout = retry_timeout
        self._auth_failures, self._status_map = 0, {}
        self._state, self._status, self._stage = "idle", "Idle", ""
        self._loop_stopped = self._say_when_stopped = False
        self._ending = ("", 0)  # The review or fix that Stop waits for.
        self._queue = 0
        self._progress_started, self._progress_label = None, ""
        self._auth = "unknown"
        self._entries: list[dict] = []
        # The lines that a problem's id may still be added to.
        self._status_entry: dict | None = None
        self._builder_entry: dict | None = None
        self._builder_asked_at: datetime | None = None
        self._auto_follow = True
        self._quota_provider, self._ladders = quota_provider, ladders
        self._templates = templates
        self._quota_key = quota_key
        self._quota_async, self._quota_thread = quota_async, None
        self._utcnow = utcnow or (lambda: datetime.now(timezone.utc))
        self._translator = translator or Translator()
        self.translate = translate or self._translator.text
        self._quota = usage.UsageSnapshot()
        self._quota_error = self._quota_updated = self._quota_source = ""
        self._quota_loading = False
        self._usage_period, self._usage_rows, self._usage_loaded_at = "today", [], None
        self._data = home_snapshot.HomeSnapshot()
        self._merges_before: int | None = None
        self._household = Household()
        self._kitsunes: list[dict] = []
        self._refresh_running, self._refresh_queue = False, []
        self._next_task = next_task
        self._next_task_async = next_task_async
        self._next_task_interval = next_task_interval
        self._next_task_clock = next_task_clock or time.monotonic
        self._next_task_fetched_at = None
        self._next_task_thread = None
        self._next_task_value = None
        self._queue_answer = None  # the last lookup's task, also one that ended during a build
        self._next_task_loading = self._next_task_again = False
        self._next_task_quiet = False
        self._next_task_error = ""
        self._next_task_offline = False
        self._start_builder = start_builder
        self._builder_async = builder_async
        self._builder_thread = None
        self._builder_state = "idle"
        self._builder_message = ""
        self._builder_started = None
        self._run_followed = False
        self._translator.changed.connect(self.changed.emit)
        self._quota_loaded.connect(self._apply_quota)
        self._store_read.connect(self._apply_snapshot)
        self._worker_done.connect(self._finish_refresh)
        self._next_task_loaded.connect(self._apply_next_task)
        self._builder_progress.connect(self._builder_line)
        self._builder_finished.connect(self._apply_builder)
        self._connections_loaded.connect(self._connections_refreshed)
        self._start_checked.connect(self._finish_start)
        self._auth_checked.connect(self._finish_check_auth)
        self._retry_done.connect(self._finish_retry)
        if autopilot_on is not None:
            if autopilot_on:
                self._state, self._status = "working", "Working"
            else:
                self._state, self._status = "paused", "Autopilot off"
        # The one read on this thread: the window isn't open yet and must not start empty.
        self._usage_loaded_at = self._now()
        self._apply_snapshot(home_snapshot.read_snapshot(self._store, *self._reading()))

    state = Property(str, lambda self: self._state, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    stage = Property(str, lambda self: self._stage, notify=changed)
    headline = Property(str, lambda self: self._headline_text(), notify=changed)
    headlineMood = Property(str, lambda self: self._headline(self.translate)[1], notify=changed)
    onItsWay = Property(
        "QVariantMap",
        lambda self: on_its_way(self.translate, self._utcnow(), live_steps.current("builder")),
        notify=changed,
    )
    footer = Property(str, lambda self: self._footer_text(), notify=changed)
    queue = Property(int, lambda self: self._queue, notify=changed)
    activity = Property("QVariantList", lambda self: self._entries, notify=changed)
    autoFollow = Property(bool, lambda self: self._auto_follow, notify=changed)
    authStatus = Property(str, lambda self: self._auth, notify=changed)
    mainAction = Property(str, lambda self: self._main_action(), notify=changed)
    githubAccount = Property(str, lambda self: self._status_map.get("account", ""), notify=changed)
    authFallback = Property(bool, lambda self: self._auth_failures >= 2, notify=changed)
    githubOffline = Property(
        bool, lambda self: self._status_map.get("github_offline", False), notify=changed
    )
    authCommands = Property(str, lambda self: auth_commands(self._status_map), notify=changed)
    quotaError = Property(str, lambda self: self._quota_error, notify=changed)
    quotaUpdated = Property(str, lambda self: self._quota_updated, notify=changed)
    quotaStale = Property(
        bool, lambda self: bool(self._quota_error and self._quota.meters), notify=changed
    )
    quotaMeters = Property("QVariantList", lambda self: self._meters(), notify=changed)
    quotaSource = Property(str, lambda self: self._source(), notify=changed)
    tracksGo = Property(bool, lambda self: self._tracks_go(), notify=changed)
    usagePeriod = Property(str, lambda self: self._usage_period, notify=changed)
    usageRows = Property("QVariantList", lambda self: self._usage_rows, notify=changed)
    nextTaskRepository = Property(str, lambda self: self._task("repository", ""), notify=changed)
    nextTaskNumber = Property(int, lambda self: self._task("number", 0), notify=changed)
    nextTaskTitle = Property(str, lambda self: self._task("title", ""), notify=changed)
    nextTaskState = Property(
        str,
        lambda self: "error" if self._next_task_error else self._task("state", "none"),
        notify=changed,
    )
    nextTaskBlockedBy = Property(
        "QVariantList", lambda self: list(self._task("blocked_by", ())), notify=changed
    )
    nextTaskBranch = Property(str, lambda self: self._task("branch", ""), notify=changed)
    nextTaskModels = Property(str, lambda self: self._next_task_models(), notify=changed)
    nextTaskLoading = Property(
        bool, lambda self: self._next_task_loading and not self._next_task_quiet, notify=changed
    )
    nextTaskError = Property(str, lambda self: self._next_task_error, notify=changed)
    builderState = Property(str, lambda self: self._builder_state, notify=changed)
    builderMessage = Property(str, lambda self: self._builder_message, notify=changed)
    builderCard = Property("QVariantMap", lambda self: self._builder_card, notify=changed)
    buildersRows = Property("QVariantList", lambda self: self._builders_rows, notify=changed)
    reviewerRows = Property("QVariantList", lambda self: self._reviewer_rows, notify=changed)
    buildersSummary = Property(
        str, lambda self: summary(self.translate, self._builders_rows), notify=changed
    )
    reviewerSummary = Property(
        str,
        lambda self: summary(self.translate, self._reviewer_rows, self._data.active),
        notify=changed,
    )

    # Merges seen since GitKeeper opened: each one is a small celebration for Kitsune.
    merges = Property(
        int, lambda self: self._data.merges - (self._merges_before or 0), notify=changed
    )

    kitsuneRepository = Property(str, lambda self: self._household.shown, notify=changed)
    kitsunes = Property("QVariantList", lambda self: self._kitsunes, notify=changed)
    kitsuneTails = Property(
        "QVariantMap",
        lambda self: {repo: tails_for(steps) for repo, steps in self._data.steps.items()},
        notify=changed,
    )

    def _choose_kitsune(self) -> None:
        """Show the Kitsunes of the active repositories, and remember them."""
        saved = self._household
        runs = [run for role in _ROLES if (run := live_steps.current(role))]
        working = [run.repository for run in runs]
        followed = [record.repository for record in self._data.active]
        active = list(dict.fromkeys((*working, *followed, *self._data.queued)))
        self._household = saved.look(runs, active)
        self._kitsunes = self._household.at_home(active)
        # Before the first good read, what is saved is unknown and must stay as it is.
        if self._household != saved and self._store and self._merges_before is not None:
            with suppress(sqlite3.Error):  # They only forget it at the next start.
                self._store.set_setting(HOUSEHOLD, self._household.dump())

    def _task(self, name: str, default):
        return getattr(self._next_task_value, name, default) if self._next_task_value else default

    def _next_task_models(self) -> str:
        """The first two models a build would use, in order."""
        models = self._data.worker
        names = [ladder.name_in(model, models) for model in models[:2]]
        first, second = (*names, "", "")[:2]
        text = self._translator.message("build.then", {"first": first, "second": second})
        return text if second else first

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

    def _tracks_go(self) -> bool:
        key = self._quota_key() if self._quota_key is not None else ""
        return usage.tracks_go((self._data.review, self._data.worker), bool(key))

    @Slot(str)
    def setUsagePeriod(self, period: str) -> None:
        if period in _USAGE_PERIODS and period != self._usage_period:
            self._usage_period = period
            self.changed.emit()
            self.refreshStore()

    def _reading(self) -> tuple:
        """What a read needs besides the store."""
        now = self._utcnow()
        if self._usage_period == "week":
            since = now - timedelta(days=7)
        else:
            since = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        return self._ladders, since, now, self._templates

    @Slot()
    def refreshStore(self) -> None:
        """Read the store again now, off the UI thread, for example after a new status."""
        self._refresh()

    def _refresh(self, load_quota=None) -> None:
        """One worker reads the store, then the Go plan when asked to."""
        if self._refresh_running:
            self._refresh_queue.append(load_quota)
            return
        self._usage_loaded_at, reading = self._now(), self._reading()
        if not self._quota_async:
            self._apply_snapshot(home_snapshot.read_snapshot(self._store, *reading))
            if load_quota is not None:
                self._apply_quota(load_quota())
            return
        path = getattr(self._store, "path", None)
        self._refresh_running = True

        def work() -> None:
            try:
                if path is not None:
                    self._store_read.emit(home_snapshot.read_snapshot_from(path, *reading))
                if load_quota is not None:
                    self._quota_loaded.emit(load_quota())
            finally:
                self._worker_done.emit()

        self._quota_thread = threading.Thread(target=work, name="gitkeeper-quota", daemon=True)
        self._quota_thread.start()

    def _finish_refresh(self) -> None:
        self._refresh_running = False
        if queue := self._refresh_queue:
            self._refresh_queue = []
            self._refresh(next(filter(None, queue), None))

    def _apply_snapshot(self, data: home_snapshot.HomeSnapshot | None) -> None:
        """Show what a read found; a failed read keeps the last answer."""
        self.snapshot_read.emit(data)
        if data is not None:
            self._data = data
            if self._merges_before is None:
                self._merges_before = data.merges
                self._household = Household.load(data.household)
            self._link_builder_line(data.failure_problem)
            self._usage_rows = [
                self._usage_row(model, data.usage[model], data.resting.get(model))
                for model in dict.fromkeys((*data.review, *data.worker, *data.usage))
                if model in data.usage
            ]
        self.tick()

    def _link_builder_line(self, problem) -> None:
        """Link a failed build's line to its problem; an older build's problem is not its own."""
        if self._builder_entry is None or problem is None:
            return
        if datetime.fromisoformat(problem.last_at) >= self._builder_asked_at:
            self._builder_entry["problem"] = problem.id
            self._builder_entry = None

    def _usage_row(self, model: str, totals, resting_until) -> dict:
        t = self._translator.text
        resting = ""
        if resting_until is not None:
            time_text = resting_until.astimezone().strftime("%H:%M")
            resting = t("usage.resting").replace("{time}", time_text)
        return {
            "model": model,
            "runs": t("usage.runsOne")
            if totals.runs == 1
            else t("usage.runs").replace("{runs}", str(totals.runs)),
            "limited": t("usage.limited").replace("{limited}", str(totals.limited))
            if totals.limited
            else "",
            "tokens": t("usage.tokens").replace("{tokens}", compact(totals.input + totals.output)),
            "cached": t("usage.cached")
            .replace("{read}", compact(totals.cache_read))
            .replace("{write}", compact(totals.cache_write)),
            "cost": t("usage.costUnknown") if totals.cost is None else dollars(totals.cost),
            "resting": resting,
        }

    def _snapshot(self, refresh: bool, key: str | None = None):
        try:
            return self._quota_provider.snapshot(refresh=refresh, key=key)
        except (OSError, ValueError, sqlite3.Error):
            return usage.UsageSnapshot(error="unreachable")

    def _fetch_quota(self, refresh: bool) -> None:
        if self._quota_provider is None or self._quota_loading or not self._tracks_go():
            return self._refresh()
        key = self._quota_key() if self._quota_key is not None else None
        self._quota_loading = True
        self.changed.emit()
        self._refresh(lambda: self._snapshot(refresh, key))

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
        self.changed.emit()

    @Slot()
    def refreshQuota(self) -> None:
        self._fetch_quota(True)

    @Slot()
    def pollQuota(self) -> None:
        self._fetch_quota(False)

    def _load_next_task(self, load):
        try:
            return load(), "", False
        except QueueError as error:
            offline = isinstance(error, GitHubUnavailable) or getattr(error, "offline", False)
            return None, str(error), offline
        except (OSError, ValueError):
            return None, "The next task could not be loaded.", False

    def _fetch_next_task(self, *, force: bool = False) -> None:
        if self._next_task is None:
            return
        if self._next_task_loading:
            self._next_task_again |= force  # the running lookup may have read the old order
            return
        now = self._next_task_clock()
        if (
            not force
            and self._next_task_fetched_at is not None
            and now - self._next_task_fetched_at < self._next_task_interval
        ):
            return
        # The card hides while it loads, so a repeat lookup keeps showing the last answer.
        self._next_task_quiet = not force and self._next_task_fetched_at is not None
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

    def _main_action(self) -> str:
        """The slot behind Home's one button: what the owner most likely wants now."""
        live = self._building() or self._progress_started is not None
        if live and self._state != "paused":
            return "stop"
        if self._auth == "signed_out":
            return "checkAuth"
        return "stop" if self._state == "working" else "start"

    def _building(self) -> bool:
        return self._builder_state in ("starting", "running")

    def _apply_next_task(self, task, error: str, offline: bool = False) -> None:
        self._next_task_loading = False
        self._next_task_thread = None
        again, self._next_task_again = self._next_task_again, False
        if not error:
            self._queue_answer = task
        if self._building():
            self._next_task_fetched_at = None  # look again as soon as the build ends
            return  # the card and headline name the task being built
        self._next_task_offline = offline
        if error:
            self._next_task_error = error
        else:
            self._next_task_value, self._next_task_error = task, ""
        self.changed.emit()
        if again:
            self.reloadNextTask()

    @Slot()
    def refreshNextTask(self) -> None:
        """Poll-tick refresh: at most one lookup per configured interval, none during a build."""
        if not self._building():
            self._fetch_next_task()

    @Slot()
    def reloadNextTask(self) -> None:
        """Owner refresh: ignore the interval and look up the task now."""
        self._fetch_next_task(force=True)

    @Slot(str, int)
    def startBuilder(self, repository: str, number: int) -> None:
        if self._start_builder is None or self._builder_thread is not None:
            return
        if self._state in _NO_BUILD_STATES:
            return  # The card already says what it waits for.
        task = self._next_task_value
        if task is None or task.repository != repository or task.number != number:
            self._builder_state, self._builder_message = (
                "failed",
                ("The task is no longer available."),
            )
            self.changed.emit()
            return
        self._builder_state, self._builder_message = "starting", ""
        self._builder_entry, self._builder_asked_at = None, self._utcnow()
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
        if self._builder_state != "running":
            self._builder_started = self._now()
        self._builder_state = "running"
        self._builder_message = message
        self.append("INFO", message, "builder")
        self.changed.emit()

    def _apply_builder(self, status: str, error: str) -> None:
        self._builder_thread = None
        self._builder_started = None
        if error:
            self._builder_state, self._builder_message = "failed", error
            self.append("ERROR", f"Builder failed: {error}")
            self._builder_entry = self._entries[-1]
        elif status.startswith("stopped"):
            reason = status.removeprefix("stopped").removeprefix(": ")
            message = self.translate("nextTask.stopped") + (f" · {reason}" if reason else "")
            self._builder_state, self._builder_message = "stopped", message
            self.append("INFO", f"Builder: {message}")
        else:
            if status == "paused":
                status = self.translate("nextTask.paused")
            done = status.startswith("opened")
            self._builder_state = "done" if done else "failed"
            self._builder_message = status
            level = "OK" if done else "WARN"
            # After "no commit" come the reply's last words: for this list, not for the log.
            logged = "no commit" if status.startswith("no commit") else status
            _log.log(_LOG_LEVELS.get(level, logging.INFO), "Builder: %s", logged)
            entry = self._add_entry(level, f"Builder: {status}")
            if status.startswith(("failed", "no commit")):
                self._builder_entry = entry
            if done:
                self.reloadNextTask()
        self._refresh()
        self.tick()

    @Slot(str, str)
    def append(self, level: str, message: str, who: str = "") -> None:
        _log.log(_LOG_LEVELS.get(level, logging.INFO), "%s", message)
        self._add_entry(level, message, who)

    def _add_entry(self, level: str, message: str, who: str = "") -> dict:
        entry = dict(time=self._now().strftime("%H:%M:%S"), level=level, who=who or actor(message))
        entry |= {"message": message.removeprefix("Builder: "), "problem": 0}
        self._entries = (self._entries + [entry])[-_MAX_ENTRIES:]
        self.changed.emit()
        return entry

    @Slot(int)
    def showProblem(self, problem_id: int) -> None:
        """Link the newest status line to the problem that it is about."""
        if problem_id and self._status_entry is not None:
            self._status_entry["problem"] = problem_id
            self.changed.emit()

    @Slot(bool)
    def setAutoFollow(self, follow: bool) -> None:
        self._auto_follow = follow
        self.changed.emit()

    def _timer(self, started) -> str:
        seconds = max(0, int((self._now() - started).total_seconds()))
        return f" · {seconds // 60}:{seconds % 60:02d}"

    def _build_number(self) -> int:
        match = re.match(r"#(\d+): ", self._builder_message)
        return int(match[1]) if match else self._task("number", 0)

    def _builder_action(self, translate) -> str:
        match = _BUILDING.search(self._builder_message)
        number, model = match.groups() if match else (self._build_number(), None)
        text = _action(translate, "build", number, model)
        return text + (self._timer(self._builder_started) if self._builder_started else "")

    def _resting_until(self, active):
        needed = []
        if any(record.phase in _REVIEW_PHASES for record in active):
            needed.append(self._data.review)
        if any(record.phase in _FIX_PHASES for record in active):
            needed.append(self._data.worker)
        resting = self._data.resting
        for models in needed:
            if models and all(model in resting for model in models):
                return min(resting[model] for model in models)
        return None

    def _offline(self) -> bool:
        return self._data.offline or self._next_task_offline

    def _quiet_headline(self, translate, active) -> tuple[str, str]:
        """The headline and its mood while nothing runs and no pull request needs the owner."""
        if self._data.no_models:
            text = f"{translate('headline.turn')} · {translate('headline.pickModels')}"
            return text, "needsYou"
        waiting = translate("headline.waiting")
        if pending := pick(self._data, state.Phase.ci_pending):
            return waiting + _named(translate, "headline.ci", pending), "waiting"
        if self._data.builds_off:
            if fix := _waiting_pr(translate, self._data, (_FIX_PHASES, "reviewer.waitsFix")):
                return waiting + fix, "waiting"
        elif self._data.failure:
            return translate("headline.buildFailed").format(n=self._data.failure[1]), "problem"
        if self._offline():
            return f"{waiting} · {translate('headline.offline')}", "waiting"
        until = self._resting_until(active)
        if until is not None:
            back = translate("builder.resting").format(time=f"{until.astimezone():%H:%M}")
            return f"{waiting} · {_in_sentence(back)}", "waiting"
        if self._builder_card.get("state") == "unknown":
            return f"{translate('headline.error')} · {self._builder_card['headline']}", "problem"
        return translate("headline.idle"), "none"

    def _stopping_headline(self, translate) -> str:
        """What Stop is still ending; empty while Home is on or once the run has gone."""
        if self._state != "paused":
            return ""
        if run := live_steps.current("reviewer") or live_steps.current("builder"):
            text = translate(f"home.stopping.{run.kind.removesuffix('_ci')}")
            return text.format(model=ladder.short_name(run.model), n=run.number)
        kind, number = self._ending  # Before its model starts, for example during a clone.
        if not kind and self._building():
            kind, number = "build", self._build_number()
        return translate(f"home.ending.{kind}").format(n=number) if kind else ""

    def _report_stopped(self) -> None:
        """Once per Stop, when the last run has gone: say that nothing runs any more."""
        if (
            not self._say_when_stopped
            or self._building()
            or self._stopping_headline(self.translate)
        ):
            return
        self._say_when_stopped = False
        if self._state == "paused":
            self.nothing_runs.emit(_NOTHING_RUNS)

    def _headline_text(self) -> str:
        return self._headline(self.translate)[0]

    def _headline(self, translate) -> tuple[str, str]:
        """The headline and the mood of what it names, for the mark beside it."""
        active = self._data.active
        if self._state in _STATE_HEADLINES:
            text = translate(_STATE_HEADLINES[self._state])
            why = self._stage if self._state in ("error", "stopped") else ""
            return f"{text} · {why}" if why else text, _STATE_MOODS.get(self._state, "problem")
        if stopping := self._stopping_headline(translate):
            return stopping, "working"
        working = translate("headline.working")
        if self._progress_started and (
            action := _running_action(translate, self._progress_label, active)
        ):
            return f"{working} · {action}{self._timer(self._progress_started)}", "working"
        if self._building():
            return f"{working} · {self._builder_action(translate)}", "working"
        owner, mood = _owner_turn(translate, self._data)
        if self._state == "paused":
            waits = owner or _waiting_pr(translate, self._data, *_OFF_WAITS)
            return translate("headline.off") + waits, mood
        if owner:
            return translate("headline.turn") + owner, mood
        return self._quiet_headline(translate, active)

    @Slot(str, int)
    def openReviewsFor(self, repository: str, number: int) -> None:
        """Ask the window to show one pull request in Reviews."""
        self.openReviews.emit(repository, number)

    def _build_wait(self) -> str:
        """Why no build can start now; signing in comes first, as it can bring models back."""
        if self._building():
            return "nextTask.busy"
        if self._data.no_build_models and self._state not in ("authenticating", "auth_needed"):
            return PICK_MODELS
        return _BUILD_WAITS.get(self._state, "")

    def _footer_text(self) -> str:
        """What runs now, for the row under every tab; Home's headline when nothing does."""
        runs = [run for role in _ROLES if (run := live_steps.current(role))]
        if not runs or self._state == "paused":
            return self._headline_text()
        first, *rest = (
            self.translate(f"footer.{run.kind}").format(
                n=run.number, model=ladder.short_name(run.model)
            )
            for run in runs
        )
        return " · ".join([first, *map(_in_sentence, rest)])

    @Slot()
    def followRun(self) -> None:
        """Keep the footer true where Home's own clock is off, until the run has ended."""
        running = any(map(live_steps.current, _ROLES))
        if running or self._run_followed:
            self.tick()
        self._run_followed = running

    @Slot()
    def tick(self) -> None:
        if self._now() - self._usage_loaded_at >= _USAGE_REFRESH:
            self._refresh()
        active = self._data.active
        if self._store is not None:
            self._queue = len(active)
        if self._state == "paused":
            self._stage = off_status(active)
        if self._progress_started is not None and self._state != "paused":
            seconds = max(0, int((self._now() - self._progress_started).total_seconds()))
            self._stage = f"{self._progress_label} · {seconds // 60}:{seconds % 60:02d}"
        self._builder_card = builder_card(
            self.translate,
            self._utcnow(),
            live_steps.current("builder"),
            build_models=self._data.worker,
            resting=self._data.resting,
            next_task=self._next_task_value,
            failure=self._data.failure,
            problem=self._data.failure_problem.id if self._data.failure_problem else 0,
            wait_key=self._build_wait(),
            error=self._next_task_error,
            offline=self._offline(),
            builds_off=self._data.builds_off,
        )
        relay = (
            self.translate,
            self._utcnow(),
            live_steps.current("reviewer"),
            self._data,
            self._state,
        )
        second = fix_row(*relay)
        if second["state"] == "idle":
            queue = (self._next_task_value, self._queue_answer)
            second = queued_row(self.translate, self._builder_card, *queue) or second
        self._builders_rows = [as_row(self._builder_card), second]
        self._reviewer_rows = reviewer_rows(*relay)
        self._choose_kitsune()
        self.changed.emit()
        self._report_stopped()

    def _set_autopilot(self, enabled: bool) -> bool:
        if self._store is not None:
            try:
                ladder.set_on(self._store, enabled)
            except (sqlite3.Error, QueueError) as error:
                self._state, self._status, self._stage = "error", "Error", str(error)
                self.append("ERROR", f"Could not update autopilot: {error}")
                return False
        self._ending = ("", 0)
        if not enabled:
            if self._progress_started and (run := _RUNNING.search(self._progress_label)):
                self._ending = (run[2], run[1])
            self._progress_started, self._progress_label = None, ""
        self.autopilot_changed.emit(enabled)
        self._refresh()
        return True

    def _check_connection(self) -> tuple[dict, str]:
        try:
            if self._connection_check is None:
                return {}, self._auth_check()
            return dict(self._connection_check()), ""
        except (OSError, QueueError, ValueError, sqlite3.Error) as error:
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
        if self._connections_due:
            self.refreshConnections()

    @Slot()
    def refreshConnections(self) -> None:
        """Check the connections now, or once more after the check that is running."""
        self._connections_due = self._connections_loading or self._auth == "checking"
        if self._connections_due:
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
        if self._connections_due:
            self.refreshConnections()
        return error

    def _sign_in_check(self) -> str:
        status, error = self._check_connection()
        return self._apply_connection(status, error) or self._not_ready(status)

    def _not_ready(self, status: dict) -> str:
        """Why GitHub or an engine that reviews cannot run; a status without engines says nothing.

        An engine that only builds stops nothing: the Builder card says that builds are off.
        """
        if "engines" not in status:
            return ""
        if status["github"] != "signed in":
            return status.get("github_error") or status["github"]
        return " · ".join(
            f"{engine['label']}: {problem}"
            for engine in status["engines"]
            if engine["name"] in status.get("reviewing", (engine["name"],))
            and (problem := self._engine_problem(engine, status))
        )

    def _engine_problem(self, engine: dict, status: dict) -> str:
        if not engine["installed"]:
            return self.translate("settings.engineMissing")
        if engine["name"] == "opencode" and status["opencode"] != "signed in":
            hint = self.translate("home.engineNoModels").format(command=engine["login_hint"])
            return status.get("opencode_error") or hint
        return ""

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
            message = "GitHub and OpenCode are signed in."
            if engines := self._status_map.get("engines"):
                status = self._status_map
                ready = (e["label"] for e in engines if not self._engine_problem(e, status))
                names = ", ".join(ready)
                message = self.translate("home.enginesReady").format(engines=names)
            self.append("OK", message)
            self._append_model_notices()
        self.changed.emit()

    def _append_model_notices(self) -> None:
        if self._store is None or self._ladders is None:
            return
        try:
            catalog = ladder.saved_catalog(self._store)
            review, worker = self._ladders(self._store)
            builds_off = ladder.builds_off(worker, self._store)
        except sqlite3.Error:
            return
        if builds_off:
            line = builds_off_line(self.translate, builds_off)
            self.append("INFO", f"{self.translate('builder.off')} · {line}")
            worker = ()
        engines = self._status_map.get("engines", [])
        blocked = {engine["name"] for engine in engines if engine["state"] != "ready"}
        catalog = catalog or model_catalog.Catalog((), "not read yet")
        for code, models in ladder.model_notices(review, worker, catalog, blocked):
            level, text = _MODEL_NOTICES[code]
            if engines and code == "skipped":
                text = self.translate("settings.skippedModels")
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
            if self._set_autopilot(False):
                self._state, self._status, self._stage = "auth_needed", "Auth needed", "Sign in"
            return self.tick()
        if not self._set_autopilot(True):
            return self.tick()
        if self._start_runtime is not None:
            self._start_runtime()
        self._state, self._status, self._stage = "working", "Working", "Autopilot resumed"
        self._loop_stopped = False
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
        self.append("OK", "Autopilot resumed.")
        self.tick()

    @Slot()
    def stop(self) -> None:
        if self._stop_runtime is not None:
            self._stop_runtime()
        if self._set_autopilot(False):
            self._state, self._status, self._stage = "paused", "Autopilot off", ""
            self._say_when_stopped = True
            self.append("INFO", "Autopilot off.")
        self.tick()

    @Slot()
    def openTerminal(self) -> None:
        self._open_sign_in(self.authCommands)

    @Slot()
    def signInToGithub(self) -> None:
        """Sign in to GitHub again, or with another account, also when it is signed in."""
        self._open_sign_in(auth_commands(self._status_map, github=True))

    def _open_sign_in(self, commands: str) -> None:
        opener = self._open_terminal or default_open_terminal
        try:
            self.append("INFO", opener(commands))
        except OSError as error:
            self.append("ERROR", f"Could not open a terminal: {error}")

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
        self._status_entry = None
        lowered = status.lower()
        stopped = lowered.startswith(("autopilot stopped:", "watching github stopped:"))
        level = (
            "ERROR"
            if stopped or "error" in lowered
            else "OK"
            if any(word in lowered for word in ("merged", "approved", "cleared", "done"))
            else "INFO"
        )
        # Logged here, not with the entry: Home leaves some lines out of its list.
        _log.log(_LOG_LEVELS.get(level, logging.INFO), "%s", status)
        if status == _NOTHING_RUNS:
            return
        running = (
            " in progress" in lowered or "reviewing with" in lowered or "fixing with" in lowered
        )
        if not running and (stopped or "error" in lowered or _STEP_LINE.search(status)):
            self._ending = ("", 0)
        if self._state == "paused" and _STEP_LINE.match(status):
            self._say_when_stopped = True  # The step that Stop ended has the status line again.
        self._refresh()  # A status line follows a change in the store.
        if status == self._stage or status == self._progress_label:
            return
        if running:
            self._progress_label = status
            self._progress_started = self._now()
        else:
            self._progress_label = ""
            self._progress_started = None
        self._stage = status.split(": ", 1)[-1] if stopped else status
        if stopped:
            self._loop_stopped = True
            self._state, self._status = "stopped", "Autopilot stopped"
        elif (
            not self._loop_stopped
            and self._state in ("idle", "stopped")
            and not lowered.startswith(("idle", "autopilot"))
        ):
            self._state, self._status = "working", "Working"
        if lowered != "idle: nothing to do" or self._headline_text() == self.translate(
            "headline.idle"
        ):
            self._status_entry = self._add_entry(level, status)
        self.tick()
