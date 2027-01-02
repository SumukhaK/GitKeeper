"""Compose and run the local GitKeeper review relay."""

from __future__ import annotations

import logging
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing, suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PySide6.QtCore import QMetaObject, Qt

from gitkeeper.queue.errors import QueueError, SchemaMismatch, StorageUnavailable
from gitkeeper.queue.github import GitHubRestClient
from gitkeeper.relay import ladder
from gitkeeper.relay.actions import RelayActions
from gitkeeper.relay.autopilot import Autopilot
from gitkeeper.relay.builder import build_once, end_cut_off_build
from gitkeeper.relay.config import (
    Config,
    ConfigError,
    config_path,
    data_dir,
    load_config,
    store_path,
)
from gitkeeper.relay.diagnostics import ProblemRecorder, logs_dir, redact, setup_logging
from gitkeeper.relay.explain import RELAY_BLOCKS, classify, explain
from gitkeeper.relay.go_key import GoKey
from gitkeeper.relay.opencode import OpenCodeEngine, allow_runs, interrupt_runs, stop_all
from gitkeeper.relay.poller import RelayPoller, ignored_line, merged_line, poll_error_line
from gitkeeper.relay.queue_order import effective_order, merge
from gitkeeper.relay.run_archive import archive_for
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.tasks import TasksUnavailable, all_candidates, pick_next, worker_prompt
from gitkeeper.relay.token import gh_token_provider, status_reader
from gitkeeper.relay.update_check import UpdateChecker
from gitkeeper.relay.usage import UsageProvider
from gitkeeper.relay.workspace import Workspace
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.i18n import ENGLISH, LANGUAGE_SETTING, Translator
from gitkeeper.ui.notifications import Notifier
from gitkeeper.ui.single_instance import SingleInstance, Start, tell_no_answer
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.home_snapshot import read_snapshot
from gitkeeper.ui.viewmodels.problems import ProblemsViewModel
from gitkeeper.ui.viewmodels.queue import QueueViewModel
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel
from gitkeeper.ui.viewmodels.settings import SettingsViewModel, SetupViewModel

_PROMPTS = ("review", "changes", "task")
# Under "python -m gitkeeper" this module is called __main__, outside the logger's tree.
_log = logging.getLogger("gitkeeper.main")

_PHASE_STATUS = {
    Phase.ci_pending: "CI running",
    Phase.review_needed: "CI green",
    Phase.ci_failed: "CI failed",
    Phase.changes_requested: "changes requested",
    Phase.ready_to_merge: "ready to merge",
    Phase.awaiting_verdict: "review in progress",
    Phase.done: "done",
}


def _phase_status(record) -> str:
    if record.phase is Phase.blocked:
        reason = f" ({record.blocked_reason})" if record.blocked_reason else ""
        return f"#{record.number}: blocked{reason}"
    text = _PHASE_STATUS.get(record.phase, record.phase.value)
    return f"#{record.number}: {text}"


def _step_problem(store: RelayStore, started: datetime) -> int:
    """The open problem that the autopilot's step left; 0 when it left none."""
    for problem in store.problems(limit=5):
        # The watching loop saves a relay block, and it can be another PR's.
        if problem.source in ("autopilot", "fix", "review") and problem.code not in RELAY_BLOCKS:
            return problem.id if datetime.fromisoformat(problem.last_at) >= started else 0
    return 0


def _activity_lines(result) -> list[str]:
    merged = set(result.merged)
    return [
        merged_line(record.number)
        if (record.repository, record.number) in merged
        else _phase_status(record)
        for record in result.changed
    ]


def bundled_templates() -> dict[str, str]:
    folder = Path(__file__).parent / "relay" / "default_prompts"
    return {name: (folder / f"{name}.md").read_text(encoding="utf-8") for name in _PROMPTS}


def load_templates(github: Any, repositories: Sequence[str]) -> dict[str, dict[str, str]]:
    if not repositories:
        raise ConfigError("At least one repository is required.")
    bundled = bundled_templates()
    if set(bundled) != set(_PROMPTS) or any(not bundled[name].strip() for name in _PROMPTS):
        raise ConfigError("Every bundled prompt must be non-empty.")
    result: dict[str, dict[str, str]] = {}
    for repository in repositories:
        templates = dict(bundled)
        try:
            remote = github.get_prompt_templates(repository)
        except (QueueError, ValueError, TypeError, KeyError):
            remote = {}
        if isinstance(remote, Mapping):
            for name in _PROMPTS:
                text = remote.get(name)
                if isinstance(text, str) and text.strip():
                    templates[name] = text
        result[repository] = templates
    return result


@dataclass
class Composition:
    github: Any
    store: RelayStore
    poller: RelayPoller
    reviews: ReviewsViewModel
    settings: SettingsViewModel
    home: HomeViewModel
    _config: Config = field(repr=False)
    _database: Path = field(repr=False)
    _clock: Any = field(default=None, repr=False)
    autopilot_factory: Callable[[RelayStore], Any] | None = field(default=None, repr=False)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    runtime: threading.Event = field(default_factory=threading.Event, repr=False)
    wake: threading.Event = field(default_factory=threading.Event, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)
    _posting: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _syncing: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _step_wanted: threading.Event = field(default_factory=threading.Event, repr=False)
    _stepper: threading.Thread | None = field(default=None, repr=False)
    autopilot_status: str = "autopilot off"
    _last_poll_error: str = ""
    _last_ignored: str = ""
    _owner: str = field(default="", repr=False)
    translator: Any = None
    queue: QueueViewModel | None = None
    problems: ProblemsViewModel | None = None
    notifier: Notifier | None = None

    def follow_owner(self, owner: str) -> None:
        """Point the poller at the account that is now signed in."""
        self._owner = owner
        self.poller.set_owner(owner)

    def refresh(self, *_: object) -> None:
        QMetaObject.invokeMethod(self.reviews, "refresh", Qt.ConnectionType.QueuedConnection)

    def start(self) -> None:
        if self._stop.is_set():
            return
        if self._thread is None or not self._thread.is_alive():
            self._thread = self._background("Watching GitHub", self._run, "gitkeeper-relay")
            self._thread.start()
        if self._stepper is None or not self._stepper.is_alive():
            self._stepper = self._background("Autopilot", self._step_loop, "gitkeeper-autopilot")
            self._stepper.start()

    def _background(self, what: str, loop: Callable[[], None], name: str) -> threading.Thread:
        def run() -> None:
            try:
                loop()
            except Exception as error:  # noqa: BLE001 - no console to show why work stopped.
                _log.exception("%s stopped", what)
                self._report_crash(what, error)

        return threading.Thread(target=run, name=name, daemon=True)

    def _text(self, key: str) -> str:
        return (self.translator or Translator()).text(key)

    def _post(self, line: str, problem_id: int = 0) -> None:
        """Show a status line and its problem, with no other loop's line in between."""
        with self._posting:
            self.reviews.autopilot_status_posted.emit(line)
            self.reviews.problem_posted.emit(problem_id)

    def _report_crash(self, what: str, error: Exception) -> None:
        problem_id = 0
        cause = self._text(explain(classify(error)).title_key)
        try:
            # The loop's own store is closed by now.
            with closing(RelayStore(self._database)) as store:
                problem_id = ProblemRecorder(store, self._text).record(
                    what, error, severity="stopped", code="crash.thread"
                )
        except (sqlite3.Error, QueueError, OSError):
            _log.exception("Could not save why %s stopped", what)
        self._post(f"{what} stopped: {cause}.", problem_id)

    def _report_merges(self, result) -> None:
        """Post the merges a poll noticed, leaving the view models to the UI thread."""
        for _, number in result.merged:
            self._post(merged_line(number))
        if result.merged:
            QMetaObject.invokeMethod(
                self.home, "reloadNextTask", Qt.ConnectionType.QueuedConnection
            )

    def _sync_blocks(self, store: RelayStore) -> None:
        """Save why each pull request is blocked; both loops and the owner can block one."""
        with self._syncing:
            ProblemRecorder(store, self._text).sync_blocks()

    def _report_poll(self, recorder: ProblemRecorder, error: QueueError | None) -> None:
        problem_id = 0
        if error is None:
            recorder.resolve("github.unavailable", "github.auth")
        else:
            problem_id = recorder.record("Watching GitHub", error, severity="warning")
        title = recorder.title(error) if error else None
        line, self._last_poll_error = poll_error_line(title, self._last_poll_error)
        if line:
            self._post(line, problem_id)

    def _run(self) -> None:
        # Each poller connection is created and closed by the thread that uses it.
        worker_store = RelayStore(self._database)
        try:
            with suppress(OSError):  # Cleaning up must not keep GitKeeper from watching.
                archive_for(worker_store).prune(datetime.now(timezone.utc))
            self.poller = RelayPoller(
                self.github, worker_store, self._config, self._clock, self.refresh
            )
            if self._owner:
                self.poller.set_owner(self._owner)
            recorder = ProblemRecorder(worker_store, self._text)
            wait = self._clock.wait if self._clock else self.wake.wait
            while True:
                self.wake.clear()  # Before the check: close() stops first, then wakes.
                if self._stop.is_set():
                    break
                result = self.poller.poll_once()
                if result.changed:
                    self._report_merges(result)
                self._report_poll(recorder, result.error)
                self._sync_blocks(worker_store)
                owner = self._owner or self._config.owner
                line, self._last_ignored = ignored_line(result.ignored, owner, self._last_ignored)
                if line:
                    self._post(line)
                if self.runtime.is_set():
                    self._step_wanted.set()
                self.refresh()
                if wait(self.wake, result.delay):
                    self.poller.hurry()
        finally:
            worker_store.close()

    def _step_loop(self) -> None:
        # Model runs take minutes, so they run here, one at a time, never on the poll thread.
        worker_store = RelayStore(self._database)
        try:
            autopilot = None
            while True:
                self._step_wanted.wait()
                self._step_wanted.clear()
                if self._stop.is_set():
                    return
                if not self.runtime.is_set():
                    continue
                if autopilot is None:
                    autopilot = self.autopilot_factory(worker_store)
                started = datetime.now(timezone.utc)
                self.autopilot_status = autopilot.step(started)
                self._post(self.autopilot_status, _step_problem(worker_store, started))
                self._sync_blocks(worker_store)
                self.refresh()
        finally:
            worker_store.close()

    def close(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        self.wake.set()
        self._step_wanted.set()
        reading = self.problems.thread if self.problems else None
        for thread in (self._thread, self._stepper, self.reviews._refresh_thread, reading):
            if thread is not None:
                thread.join()
        self.store.close()


def _next_task_finder(
    config: Config, github: Any, templates: Any, database: Path
) -> Callable[[], Any]:
    def queue_order(candidates, unreadable):
        try:
            # sqlite connections stay on their own thread
            with closing(RelayStore(database)) as store:
                state = store.update_queue(
                    lambda saved: merge(saved, candidates, config.repositories, unreadable)[0]
                )
        except sqlite3.Error:
            raise StorageUnavailable() from None
        return effective_order(state)

    def next_task():
        candidates, errors = all_candidates(config.repositories, github)
        tasks = {(task.repository, task.number): task for task in candidates}
        ordered = [tasks[key] for key in queue_order(candidates, errors) if key in tasks]
        task = pick_next(ordered, github, templates)
        if task is None and errors:
            raise TasksUnavailable(errors)
        return task

    return next_task


def _builder_starter(
    config: Config,
    github: Any,
    store: RelayStore,
    runtime: threading.Event,
    wake: threading.Event,
    text: Callable[[str], str],
) -> Callable[..., str]:
    def start_builder(task, progress):
        worker_store = RelayStore(store.path)  # sqlite connections stay on their own thread
        try:
            return build_once(
                task,
                worker_store,
                Workspace(progress=progress),
                github,
                config=config,
                engine=OpenCodeEngine(),
                now=datetime.now(timezone.utc),
                progress=progress,
                paused=lambda: ladder.is_paused(worker_store) or not runtime.is_set(),
                clock=lambda: datetime.now(timezone.utc),
                problems=ProblemRecorder(worker_store, text),
            )
        finally:
            worker_store.close()
            wake.set()

    return start_builder


def _autopilot_factory(
    config: Config,
    github: Any,
    templates: Any,
    runtime: threading.Event,
    progress: Callable[[str], None],
    wake: threading.Event,
    text: Callable[[str], str],
) -> Callable[[RelayStore], Autopilot]:
    def build(worker_store: RelayStore) -> Autopilot:
        actions = RelayActions(
            github,
            worker_store,
            templates,
            config.required_checks,
            review_status=config.review_status,
        )
        return Autopilot(
            actions,
            worker_store,
            Workspace(progress=progress),
            github,
            config,
            engine=OpenCodeEngine(),
            runtime=runtime,
            progress=progress,
            clock=lambda: datetime.now(timezone.utc),
            wake=wake,
            problems=ProblemRecorder(worker_store, text),
        )

    return build


def _ladders(config: Config, store: RelayStore) -> tuple[tuple[str, ...], tuple[str, ...]]:
    return ladder.review_models(config, store), ladder.worker_models(config, store)


def compose(
    config: Config,
    *,
    github: Any = None,
    store: RelayStore | None = None,
    clock: Any = None,
    database: Path | None = None,
    autopilot_factory: Callable[[RelayStore], Any] | None = None,
    catalog_run: Callable[..., Any] | None = None,
    reviews_async: bool = True,
) -> Composition:
    clock = clock or SimpleNamespace(monotonic=time.monotonic, wait=threading.Event.wait)
    github = github or GitHubRestClient("https://api.github.com", gh_token_provider())
    templates = load_templates(github, config.repositories)
    owns_store = store is None
    store = store or RelayStore(database or store_path())
    database = Path(database or store.path)
    translator = Translator(store=store)
    for repository in config.repositories:
        end_cut_off_build(store, repository, ProblemRecorder(store, translator.text))
    go_key = GoKey()
    go_key.migrate(store)
    autopilot_on = ladder.is_on(config, store)
    ladders = partial(_ladders, config)
    reviews = ReviewsViewModel(
        github,
        store,
        templates,
        config.required_checks,
        autopilot_enabled=autopilot_on,
        review_status=config.review_status,
        refresh_async=reviews_async,
        actions_async=reviews_async,
        translator=translator,
        ladders=ladders,
        # Autopilot's loops, which save why a pull request is blocked, rest while it is off.
        verdict_recorded=lambda store: composition._sync_blocks(store),
    )
    settings = SettingsViewModel(
        store,
        config,
        run=catalog_run,
        updates=UpdateChecker(),
        github=github,
        pause_runtime=lambda: home.stop(),
        resume_runtime=lambda: home.resume(),
        translator=translator,
        follow_account=True,
        connection_check=status_reader(config, database),
        go_key=go_key,
    )
    settings.autopilot_changed.connect(reviews.setAutopilotOn)
    reviews.setAutopilotOn(settings.autopilotEnabled)
    runtime, wake = threading.Event(), threading.Event()
    if autopilot_on:
        runtime.set()

    start_composition: Callable[[], None]

    def start_runtime() -> None:
        allow_runs()
        runtime.set()
        wake.set()
        start_composition()

    def stop_runtime() -> None:
        runtime.clear()
        interrupt_runs()

    home = HomeViewModel(
        store,
        autopilot_on=autopilot_on,
        start_runtime=start_runtime,
        stop_runtime=stop_runtime,
        connection_check=status_reader(config, database),
        quota_provider=UsageProvider(),
        quota_key=go_key.read,
        ladders=ladders,
        templates=templates,
        next_task=_next_task_finder(config, github, templates, database),
        start_builder=_builder_starter(config, github, store, runtime, wake, translator.text),
        connections_async=True,
        translator=translator,
        translate=translator.text,
    )
    reviews.autopilot_status_posted.connect(home.autopilotStatus)
    reviews.problem_posted.connect(home.showProblem)
    reviews.refreshed.connect(home.refreshStore)
    settings.ladders_changed.connect(home.refreshStore)
    settings.ladders_changed.connect(home.refreshConnections)
    settings.ladders_changed.connect(settings.refreshConnections)
    home.snapshot_read.connect(settings.followSnapshot)
    home.nothing_runs.connect(reviews.autopilot_status_posted)
    home.account_seen.connect(settings.followAccount)
    home.autopilot_changed.connect(settings.followAutopilot)

    problems = ProblemsViewModel(
        store,
        translator,
        actions={
            "start": lambda *_: home.start(),
            "sign_in": lambda *_: home.signInToGithub(),
            "reset": reviews.reset,
        },
        reads_async=reviews_async,
    )
    reviews.refreshed.connect(problems.refresh)
    reviews.problem_posted.connect(problems.refresh)  # A crashed loop refreshes nothing.

    def changed(result: Any) -> None:
        for line in _activity_lines(result):
            reviews.autopilot_status_posted.emit(line)
        if any(record.phase is Phase.done for record in result.changed):
            home.reloadNextTask()
        QMetaObject.invokeMethod(reviews, "refresh", Qt.ConnectionType.QueuedConnection)

    poller = RelayPoller(github, store, config, clock, changed)
    try:
        poller.poll_once()
        reviews.refresh()
    except Exception:
        if owns_store:
            store.close()
        raise

    notifier = Notifier(translator.text)
    now = datetime.now(timezone.utc)
    notifier.look(read_snapshot(store, ladders, now, now))  # What is true before the window opens.
    home.snapshot_read.connect(notifier.look)

    factory = autopilot_factory or _autopilot_factory(
        config,
        github,
        templates,
        runtime,
        reviews.autopilot_status_posted.emit,
        wake,
        translator.text,
    )
    composition = Composition(
        github,
        store,
        poller,
        reviews,
        settings,
        home,
        config,
        database,
        clock,
        factory,
        runtime=runtime,
        wake=wake,
        translator=translator,
        queue=QueueViewModel(
            config.repositories,
            github,
            lambda: RelayStore(database),
            translator,
            prompt=lambda task: worker_prompt(task, github, templates),
        ),
        problems=problems,
        notifier=notifier,
    )
    start_composition = composition.start
    settings.owner_changed.connect(composition.follow_owner)
    return composition


def _start_log() -> None:
    try:
        setup_logging(logs_dir(), secrets=(GoKey().read(),))
    except OSError as error:  # GitKeeper is still useful without a log.
        print(f"GitKeeper could not open its log file: {error}", file=sys.stderr)


def _saved_language() -> str:
    """Read only: a second start must not change the running copy's database."""
    try:
        with closing(sqlite3.connect(f"{store_path().as_uri()}?mode=ro", uri=True)) as database:
            row = database.execute(
                "SELECT value FROM settings WHERE key = ?", (LANGUAGE_SETTING,)
            ).fetchone()
    except sqlite3.Error:
        return ENGLISH
    return row[0] if row else ENGLISH


def main(argv: Sequence[str] | None = None) -> int:
    try:
        instance = SingleInstance(data_dir())
    except ConfigError as error:
        print(f"GitKeeper could not start: {error}", file=sys.stderr)
        return 2
    start = instance.claim()
    if start is Start.no_answer:
        translator = Translator()
        translator.set_language(_saved_language())
        tell_no_answer(translator.text("start.noAnswer"))
    if start is not Start.first:
        return 0
    try:
        return _run(argv, instance)
    finally:
        instance.release()


def _cannot_start(error: Exception, config_file: Path | None) -> int:
    if isinstance(error, ConfigError) and config_file is not None:
        about = config_file
    else:
        filename = getattr(error, "filename", None)
        about = Path(filename) if filename else store_path()
    reason = redact(str(error))
    translator = Translator()
    translator.set_language(_saved_language())
    message = translator.message("start.failed", {"reason": reason, "file": about})
    _log.error("GitKeeper could not start: %s (%s)", reason, about)
    tell_no_answer(message)
    return 2


def _run(argv: Sequence[str] | None, instance: SingleInstance) -> int:
    path: Path | None = None
    try:
        _start_log()
        if instance.problem:
            _log.warning("Can't make sure that only one GitKeeper runs: %s", instance.problem)
        path = config_path()
        if not path.exists():
            try:
                store = RelayStore(store_path())
            except (sqlite3.Error, SchemaMismatch):
                store = None
            translator = Translator(store=store)
            setup = SetupViewModel(path, translator=translator)
            try:
                return ui_app.main(
                    argv=argv,
                    setup_view_model=setup,
                    store=store,
                    translator=translator,
                    instance=instance,
                )
            finally:
                if store is not None:
                    store.close()
        composition = compose(load_config(path), database=store_path())
    except (ConfigError, QueueError, sqlite3.Error, OSError, ValueError) as error:
        return _cannot_start(error, path)
    try:
        composition.start()
        composition.settings.refreshCatalog()
        return ui_app.main(
            argv=argv,
            reviews_view_model=composition.reviews,
            settings_view_model=composition.settings,
            home_view_model=composition.home,
            problems_view_model=composition.problems,
            queue_view_model=composition.queue,
            store=composition.store,
            translator=composition.translator,
            instance=instance,
            notifier=composition.notifier,
        )
    finally:
        stop_all()  # Before close(), which waits for the thread that runs the model.
        composition.close()


if __name__ == "__main__":
    raise SystemExit(main())
