"""Settings and first-run setup state: repositories, connections, models, updates."""

import re
import sqlite3
import threading
from collections import Counter
from contextlib import closing, suppress
from dataclasses import replace
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from gitkeeper.queue.errors import QueueError
from gitkeeper.relay import engines, ladder, model_catalog, run_archive
from gitkeeper.relay.config import (
    ConfigError,
    create_config,
    parse_repository_input,
    save_repositories,
    set_owner,
)
from gitkeeper.relay.config import (
    config_path as default_config_path,
)
from gitkeeper.relay.diagnostics import logs_dir
from gitkeeper.relay.engine import EngineStatus
from gitkeeper.relay.go_key import GoKey
from gitkeeper.relay.opencode import INTERRUPTED
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.token import GitHubCliMissing, connection_status, gh_sign_out
from gitkeeper.relay.update_check import UpdateResult, UpdateStatus
from gitkeeper.relay.usage import tracks_go
from gitkeeper.ui.viewmodels.home import auth_commands, default_open_terminal
from gitkeeper.ui.viewmodels.review_points import seal

KEEP_DAYS = (3, 7, 14, 30)
# The pictures behind the title bar, by their file in qml/titlebar, in the order they take turns.
TITLE_STYLES = ("Breath", "Katana", "Water", "Kintsugi", "Eclipse")
_NOTICE_KEYS = {
    "no_review": "settings.noReviewModels",
    "no_worker": "settings.noWorkerModels",
    "skipped": "settings.skippedModels",
}
_STATE_KEYS = {
    "signed in": "state.signedIn",
    "not signed in": "state.signedOut",
    "unknown": "state.unknown",
}


def _no_test() -> dict[str, str]:
    """The state of the model test before one has run."""
    return {"state": "idle"} | dict.fromkeys(("entry", "role", "version", "kind", "error"), "")


def _checks_required() -> ConfigError:
    return ConfigError(
        "Enter at least one required check, or tick “No required checks”.",
        key="setup.checksRequired",
    )


def _checks_unclosed_quote() -> ConfigError:
    return ConfigError(
        "A required check starts with a quote that is not closed.",
        key="setup.checksUnclosedQuote",
    )


def translated_error(error: BaseException, translator) -> str:
    """The error's catalogue text when there is one, else its English message."""
    key = getattr(error, "key", "")
    if translator is None or not key:
        return str(error)
    return translator.message(key, getattr(error, "values", {}))


# A name in quotes, where "" stands for a quote, or one that ends at a comma outside brackets.
_CHECK_NAME = re.compile(
    r'[,\s]*(?:"((?:[^"]|"")*)"\s*(?=[,\n]|$)|((?:\((?:[^()]|\([^()]*\))*\)|[^,\n])+))'
)


def _closes_quote(name: str) -> bool:
    index = 1
    while index < len(name):
        if name[index] != '"':
            index += 1
        elif index + 1 < len(name) and name[index + 1] == '"':
            index += 2
        else:
            return True
    return False


def _check_names(text: str) -> tuple[str, ...]:
    """The checks named in a form, such as: "Lint, test", Tests (ubuntu, 3.10), build."""
    names = []
    for match in _CHECK_NAME.finditer(text):
        quoted, plain = match.group(1, 2)
        if quoted is not None:
            names.append(quoted.replace('""', '"'))
        else:
            if plain.startswith('"') and not _closes_quote(plain):
                raise _checks_unclosed_quote()
            names.append(plain)
    return tuple(name.strip() for name in names if name.strip())


def _checks_text(names: tuple[str, ...]) -> str:
    """The names as a form shows them, with quotes only where one would be read differently."""

    def shown(name: str) -> str:
        if name[0] != '"':
            try:
                if _check_names(f"{name}, x)") == (name, "x)"):
                    return name
            except ConfigError:
                pass
        return '"' + name.replace('"', '""') + '"'

    return ", ".join(map(shown, names))


def _changes(saved: list[str], models: list[str]) -> int:
    """How many models were added, removed or moved."""
    kept: Counter = Counter()
    for block in SequenceMatcher(None, saved, models).get_matching_blocks():
        kept.update(saved[block.a : block.a + block.size])
    # A moved model is gone from one place and new in another, and counts once.
    return sum(((Counter(saved) - kept) | (Counter(models) - kept)).values())


class SettingsViewModel(QObject):
    """Local-only settings state for the v1 desktop companion."""

    changed = Signal()
    autopilot_changed = Signal(bool)
    owner_changed = Signal(str)
    ladders_changed = Signal()
    repositories_saved = Signal()
    _catalog_loaded = Signal(object, str)
    _connections_loaded = Signal(object, str)
    _sign_out_done = Signal(str, str)
    _repository_focused = Signal(object, object, str, object)
    _update_checked = Signal(object)
    _update_applied = Signal(object)
    _diagnostics_done = Signal(str, str, int)
    _engines_detected = Signal(object)
    _test_done = Signal(object, object)

    def __init__(
        self,
        store=None,
        config=None,
        run=None,
        updates=None,
        config_path=None,
        github=None,
        connection_check=None,
        connections_async=True,
        repository_async=True,
        open_terminal=None,
        translator=None,
        sign_out=None,
        pause_runtime=None,
        resume_runtime=None,
        follow_account=False,
        go_key=None,
        logs=None,
    ) -> None:
        super().__init__()
        if (store is None) != (config is None):
            raise TypeError("SettingsViewModel takes store and config together, or neither")
        self._store = store
        self._config = config
        self._run = run
        self._github = github
        self._config_path = (
            None
            if config is None
            else Path(config_path)
            if config_path is not None
            else default_config_path()
        )
        running = config.autopilot.enabled if config is not None else False
        if config is not None:
            with suppress(sqlite3.Error, QueueError):
                running = ladder.is_on(config, store)
        self._autopilot_enabled = running
        self._repositories = list(config.repositories) if config is not None else []
        checks = config.required_checks if config is not None else {}
        self._checks = {repo: list(names) for repo, names in checks.items()}
        self._repository_error = self._repository_notice = ""
        self._repositories_pending = False
        self._no_checks = False
        self._connection_check = connection_check or connection_status
        self._open_terminal = open_terminal
        self._translator = translator
        if translator is not None:
            translator.changed.connect(self.changed.emit)
        self._sign_out = sign_out
        self._pause_runtime = pause_runtime
        self._resume_runtime = resume_runtime
        self._follow_account = follow_account
        self._owner_notice = ""
        self._connections = {"github": "unknown", "account": "", "opencode": "unknown", "error": ""}
        self._connections_async = connections_async
        self._repository_async = repository_async
        self._repository_thread = None
        self._connections_loading = self._connections_due = False
        self._connections_error = self._sign_in_notice = self._sign_in_engine = ""
        self._sign_in_failed = False
        self._sign_out_notice = self._sign_out_error = ""
        self._go_key = go_key if go_key is not None else GoKey()
        self._go_key_notice = ""
        self._autopilot_error = ""
        self._updates = updates
        self._version = getattr(updates, "version", "") if updates else ""
        self._update_state = "unavailable" if updates is None else "idle"
        self._update_message = (
            "Update check unavailable in this build." if updates is None else "Not checked yet."
        )
        self._update_key = "update.unavailable" if updates is None else "update.notChecked"
        self._update_values: dict = {}
        self._update_detail = ""
        self._update_busy = False
        self._update_available = False
        self._update_mode = getattr(updates, "mode", "source") if updates else "unavailable"
        self._update_url = ""
        self._motion_preference = "" if store is None else store.get_setting("motion", "")
        if config is None:
            self._review = []
            self._worker = []
            self._ladder_source = ""
        else:
            self._review = list(ladder.review_models(config, store))
            self._worker = list(ladder.worker_models(config, store))
            self._ladder_source = (
                "set in the app" if ladder.has_saved_ladders(store) else "config.toml"
            )
        self._keep_ladders()
        self._resting: dict[str, datetime] = {}
        self._catalog: list[str] = []
        self._catalog_error = ""
        self._catalog_read = False
        self._catalog_loading = False
        self._validation_error = ""
        self._catalog_loaded.connect(self._apply_catalog)
        self._connections_loaded.connect(self._apply_connections)
        self._sign_out_done.connect(self._finish_sign_out)
        self._repository_focused.connect(self._finish_repository_focus)
        self._update_checked.connect(self._apply_update_status)
        self._update_applied.connect(self._apply_update_result)
        self._logs = logs
        self._keep = (True, 14) if store is None else run_archive.keep_choices(store)
        self._notify = {
            key: (start if store is None else store.get_setting(key, start)) == "true"
            for key, start in (("notify.windows", "true"), ("notify.limits", "false"))
        }
        self._title_motion = store is None or store.get_setting("titleBar.motion", "true") == "true"
        self._title_bar = "turns" if store is None else store.get_setting("titleBar", "turns")
        self._diagnostics_used = 0
        self._diagnostics_state = self._diagnostics_error = ""
        self.diagnostics_thread: threading.Thread | None = None
        self._diagnostics_done.connect(self._finish_diagnostics)
        self._engine_statuses: dict[str, EngineStatus] = {}
        self.engines_thread: threading.Thread | None = None
        self._engines_detected.connect(self._apply_engines)
        self.test_thread: threading.Thread | None = None
        self._test_state = _no_test()
        self._test_done.connect(self._finish_test)

    @Property(str, notify=changed)
    def motion_preference(self) -> str:
        return self._motion_preference

    reviewModels = Property("QVariantList", lambda self: self._rows(self._review), notify=changed)
    workerModels = Property("QVariantList", lambda self: self._rows(self._worker), notify=changed)
    catalogModels = Property("QVariantList", lambda self: list(self._catalog), notify=changed)
    engines = Property("QVariantList", lambda self: self._engine_rows(), notify=changed)
    testState = Property("QVariantMap", lambda self: dict(self._test_state), notify=changed)
    catalogError = Property(str, lambda self: self._catalog_error, notify=changed)
    modelNotices = Property("QVariantList", lambda self: self._model_notices(), notify=changed)
    unsavedChanges = Property(
        int,
        lambda self: (
            _changes(self._saved_review, self._review) + _changes(self._saved_worker, self._worker)
        ),
        notify=changed,
    )
    ladderSource = Property(str, lambda self: self._ladder_source, notify=changed)
    validationError = Property(str, lambda self: self._validation_error, notify=changed)
    updateState = Property(str, lambda self: self._update_state, notify=changed)
    version = Property(str, lambda self: self._version, notify=changed)

    @Property(str, notify=changed)
    def updateMessage(self) -> str:
        if self._translator is not None and self._update_key:
            return self._translator.message(self._update_key, self._update_values)
        return self._update_message

    updateDetail = Property(str, lambda self: self._update_detail, notify=changed)
    updateBusy = Property(bool, lambda self: self._update_busy, notify=changed)
    updateAvailable = Property(bool, lambda self: self._update_available, notify=changed)
    updateMode = Property(str, lambda self: self._update_mode, notify=changed)
    updateUrl = Property(str, lambda self: self._update_url, notify=changed)

    @Property(bool, notify=changed)
    def autopilotEnabled(self) -> bool:
        return self._autopilot_enabled

    autopilotError = Property(str, lambda self: self._autopilot_error, notify=changed)
    repositories = Property(
        "QVariantList",
        lambda self: [
            {
                "name": repo,
                "seal": seal(repo),
                "checks": _checks_text(self._checks[repo]),
                "required": len(self._checks[repo]),
                "postsReview": repo in self._config.review_status,
            }
            for repo in self._repositories
        ],
        notify=changed,
    )
    repositoryError = Property(str, lambda self: self._repository_error, notify=changed)
    repositoryNotice = Property(str, lambda self: self._repository_notice, notify=changed)
    # A change that GitKeeper follows only after its next start.
    repositoriesPending = Property(bool, lambda self: self._repositories_pending, notify=changed)

    @Property("QVariantMap", notify=changed)
    def connections(self) -> dict:
        return {
            "github": self._state_text(self._connections["github"]),
            "account": self._connections["account"],
            "opencode": self._state_text(self._connections["opencode"]),
            "github_out": self._connections["github"] == "not signed in",
            "opencode_out": self._connections["opencode"] == "not signed in",
            "error": self._connections.get("error", ""),
            "github_error": self._connections.get("github_error", ""),
            "opencode_error": self._connections.get("opencode_error", ""),
        }

    def _state_text(self, value: str) -> str:
        key = _STATE_KEYS.get(value)
        if key is None or self._translator is None:
            return value
        return self._translator.text(key)

    connectionsError = Property(str, lambda self: self._connections_error, notify=changed)
    goKeySet = Property(bool, lambda self: self._go_key_set(), notify=changed)
    showsGoKey = Property(
        bool,
        lambda self: tracks_go((self._review, self._worker), self._go_key_set()),
        notify=changed,
    )
    providers = Property(
        str,
        lambda self: ", ".join(model_catalog.Catalog(tuple(self._catalog)).providers()),
        notify=changed,
    )
    goKeyNoticeKey = Property(str, lambda self: self._go_key_notice, notify=changed)
    signInNotice = Property(str, lambda self: self._sign_in_notice, notify=changed)
    signInEngineName = Property(str, lambda self: self._sign_in_engine, notify=changed)
    signInFailed = Property(bool, lambda self: self._sign_in_failed, notify=changed)
    configOwner = Property(str, lambda self: getattr(self._config, "owner", ""), notify=changed)

    @Property(str, notify=changed)
    def ownerNotice(self) -> str:
        if not self._owner_notice:
            return ""
        if self._translator is not None:
            return self._translator.message(
                "settings.ownerFollowed", {"account": self._owner_notice}
            )
        return f"Watching PRs by @{self._owner_notice}, the signed-in GitHub account."

    signOutNotice = Property(str, lambda self: self._sign_out_notice, notify=changed)
    signOutError = Property(str, lambda self: self._sign_out_error, notify=changed)

    @Slot(bool)
    def setAutopilotEnabled(self, enabled: bool) -> None:
        if self._config is None or self._store is None:
            return
        try:
            ladder.set_on(self._store, enabled)
        except (sqlite3.Error, QueueError, OSError) as error:
            self._autopilot_error = translated_error(error, self._translator)
            self.changed.emit()
            return
        self._autopilot_error = ""
        if enabled:
            if self._resume_runtime is not None:
                self._resume_runtime()
        elif self._pause_runtime is not None:
            self._pause_runtime()
        self._autopilot_enabled = self._running(enabled)
        self.autopilot_changed.emit(self._autopilot_enabled)
        self.changed.emit()

    @Slot(bool)
    def followAutopilot(self, enabled: bool) -> None:
        """Follow the on/off state Home's Start or Stop just saved."""
        if self._autopilot_enabled == enabled:
            return
        self._autopilot_enabled = enabled
        self._autopilot_error = ""
        self.autopilot_changed.emit(enabled)
        self.changed.emit()

    def _running(self, enabled: bool) -> bool:
        if self._store is None:
            return enabled
        try:
            return enabled and not ladder.is_paused(self._store)
        except (sqlite3.Error, QueueError):
            return enabled

    def _repository_message(self, error="", notice=""):
        self._repository_error, self._repository_notice = error, notice
        self.changed.emit()

    @Slot()
    def forgetRepositoryError(self) -> None:
        self._repository_message(notice=self._repository_notice)

    def _write_repositories(self, repositories, checks) -> bool:
        try:
            save_repositories(self._config_path, repositories, checks)
        except (OSError, ConfigError) as error:
            self._repository_error = translated_error(error, self._translator)
            self.changed.emit()
            return False
        self._repositories_pending = True
        return True

    def _pr_focus(self, repository: str, pr: int, names):
        if self._github is None:
            raise ConfigError("Pull request details are unavailable.")
        details = self._github.get_pr_details(repository, pr)
        if details.is_open and not names:
            names = tuple(self._github.get_check_names(repository, details.head_sha))
        notice = (
            f"Focused PR #{pr}."
            if details.is_open
            else f"PR #{pr} is closed or merged; the repository is added without focus."
        )
        return names, notice

    @Slot(bool)
    def setNoChecks(self, value: bool) -> None:
        self._no_checks = bool(value)

    @Slot(str, str)
    def addRepository(self, text: str, checks: str) -> None:
        if self._config is None or self._config_path is None:
            return
        try:
            parsed = parse_repository_input(text)
            names = () if self._no_checks else _check_names(checks)
        except ConfigError as error:
            self._repository_message(error=translated_error(error, self._translator))
            return
        if parsed.pr_number is None:
            self._apply_repository(parsed, names, "")
            return
        if not self._repository_async:
            try:
                names, notice = self._pr_focus(parsed.repository, parsed.pr_number, names)
            except (ConfigError, QueueError) as error:
                self._repository_message(error=translated_error(error, self._translator))
                return
            self._apply_repository(parsed, names, notice)
            return
        self._repository_thread = threading.Thread(
            target=self._repository_worker,
            args=(parsed, names),
            name="gitkeeper-add-repository",
            daemon=True,
        )
        self._repository_thread.start()

    def _repository_worker(self, parsed, names) -> None:
        try:
            names, notice = self._pr_focus(parsed.repository, parsed.pr_number, names)
        except (ConfigError, QueueError) as error:
            self._repository_focused.emit(parsed, None, "", error)
            return
        self._repository_focused.emit(parsed, names, notice, None)

    def _finish_repository_focus(self, parsed, names, notice, error) -> None:
        self._repository_thread = None
        if error is not None:
            self._repository_message(error=translated_error(error, self._translator))
            return
        self._apply_repository(parsed, names, notice)

    def _apply_repository(self, parsed, names, notice) -> None:
        if self._no_checks:
            names = ()
        elif parsed.repository not in self._repositories and not names:
            self._repository_message(error=translated_error(_checks_required(), self._translator))
            return
        repositories = list(self._repositories)
        if parsed.repository not in repositories:
            repositories.append(parsed.repository)
        checks_by_repo = {repo: tuple(names) for repo, names in self._checks.items()}
        if names or self._no_checks:
            checks_by_repo[parsed.repository] = names
        if not self._write_repositories(repositories, checks_by_repo):
            return
        self._repositories, self._checks = (
            repositories,
            {r: list(n) for r, n in checks_by_repo.items()},
        )
        if notice.startswith("Focused"):
            self._store.set_focus_pr(parsed.repository, parsed.pr_number)
        said = (f"Saved {parsed.repository}.", notice, "Restart GitKeeper to apply.")
        self._repository_message(notice=" ".join(filter(None, said)))
        self.repositories_saved.emit()

    @Slot(str)
    def removeRepository(self, name: str) -> None:
        if self._config is None or name not in self._repositories:
            return
        if len(self._repositories) == 1:
            self._repository_message(error="At least one repository is required.")
            return
        repositories = [repo for repo in self._repositories if repo != name]
        checks = {repo: tuple(names) for repo, names in self._checks.items() if repo != name}
        if not self._write_repositories(repositories, checks):
            return
        self._repositories, self._checks = repositories, {r: list(n) for r, n in checks.items()}
        self._repository_message(notice=f"Removed {name}. Restart GitKeeper to apply.")
        self.repositories_saved.emit()

    def _model_notices(self) -> list[dict]:
        unread = "" if self._catalog_read else "not read yet"
        catalog = model_catalog.Catalog(tuple(self._catalog), self._catalog_error or unread)
        blocked = {n for n, status in self._engine_statuses.items() if status.state != "ready"}
        return [
            {"key": _NOTICE_KEYS[code], "models": ", ".join(models)}
            for code, models in ladder.model_notices(self._review, self._worker, catalog, blocked)
        ]

    def _rows(self, models):
        """Each model with its engine and state, and the time when a resting one is back."""
        now = datetime.now(timezone.utc)
        rows = []
        for model in models:
            engine, name = engines.split(model)
            until = self._resting.get(model, now)
            state = "resting" if until > now else "ready"
            if engine == "opencode":
                name = ladder.name_in(model, models)
                if model not in self._catalog:
                    state = "missing"
            status = self._engine_statuses.get(engine)
            if status is not None and status.state != "ready":
                state = "engine_" + status.state
            back = f"{until.astimezone():%H:%M}" if state == "resting" else ""
            label = engines.label(model) if engine in engines.REGISTRY else engine
            row = {"id": model, "model": name, "engine": label, "state": state, "back": back}
            rows.append(row)
        return rows

    @Slot(object)
    def followSnapshot(self, data) -> None:
        """Take the resting models from what Home has read; None is a failed read."""
        if data is not None and data.resting != self._resting:
            self._resting = data.resting
            self.changed.emit()

    def _ladder(self, name):
        if name == "review":
            return self._review
        if name == "worker":
            return self._worker
        return None

    @Slot(str)
    def set_motion_preference(self, preference: str) -> None:
        preference = preference or ""
        with suppress(sqlite3.Error, QueueError):  # Not saved: the box goes back.
            if self._store is not None:
                self._store.set_setting("motion", preference)
            self._motion_preference = preference
        self.changed.emit()

    @Slot(str, str)
    def addModel(self, ladder_name: str, model: str) -> None:
        if engines.split(model)[0] != "opencode":
            return
        self._append_model(ladder_name, model)

    def _append_model(self, ladder_name: str, model: str) -> None:
        target = self._ladder(ladder_name)
        if target is None:
            return
        target.append(model)
        self.changed.emit()

    @Slot(str, int)
    def removeModel(self, ladder_name: str, index: int) -> None:
        target = self._ladder(ladder_name)
        if target is None or not 0 <= index < len(target):
            return
        target.pop(index)
        self.changed.emit()

    @Slot()
    def refreshConnections(self) -> None:
        """Check the connections now, or once more after the check that is running."""
        self._connections_due = self._connections_loading
        if self._connections_loading:
            return
        self._connections_loading = True
        if not self._connections_async:
            self._apply_connections(*self._check_connections())
            return
        threading.Thread(
            target=self._work_connections, name="gitkeeper-connections", daemon=True
        ).start()

    def _work_connections(self) -> None:
        checked = self._check_connections()
        with suppress(RuntimeError):  # GitKeeper was closed meanwhile, and this model with it.
            self._connections_loaded.emit(*checked)

    def _check_connections(self) -> tuple[dict, str]:
        try:
            return dict(self._connection_check()), ""
        except (OSError, QueueError, ValueError, sqlite3.Error) as error:
            return {}, str(error)

    def _apply_connections(self, status, error: str) -> None:
        self._connections_loading = False
        if error:
            self._connections_error = error
        else:
            self._connections, self._connections_error = status, ""
            self._follow_signed_in_account(status.get("account", ""))
        self.changed.emit()
        if self._connections_due:
            self.refreshConnections()

    @Slot(str)
    def followAccount(self, account: str) -> None:
        """Follow the account Home's Start or sign-in check saw."""
        if self._follow_signed_in_account(account):
            self.changed.emit()

    def _follow_signed_in_account(self, account: str) -> bool:
        if (
            not self._follow_account
            or not account
            or self._config is None
            or self._config_path is None
            or account == self._config.owner
        ):
            return False
        try:
            set_owner(self._config_path, account)
        except (OSError, ConfigError):
            return False
        self._config = replace(self._config, owner=account)
        self._owner_notice = account
        self.owner_changed.emit(account)
        return True

    def _go_key_set(self) -> bool:
        return bool(self._go_key.read())

    @Slot(str)
    def saveGoKey(self, text: str) -> None:
        if text.strip():
            saved = self._go_key.save(text.strip())
            self._go_key_notice = "settings.goKeySaved" if saved else "settings.goKeySaveFailed"
            self.changed.emit()

    @Slot()
    def clearGoKey(self) -> None:
        cleared = self._go_key.clear()
        self._go_key_notice = "settings.goKeyCleared" if cleared else "settings.goKeyClearFailed"
        self.changed.emit()

    @Slot()
    def signIn(self) -> None:
        self._open_sign_in(auth_commands(self._connections))

    @Slot(str)
    def signInEngine(self, name: str) -> None:
        self._open_sign_in(engines.REGISTRY[name]().login_hint, engine=name)

    def _open_sign_in(self, commands: str, engine: str = "") -> None:
        self._sign_in_engine = engine
        try:
            opener = self._open_terminal or default_open_terminal
            self._sign_in_notice = opener(commands)
            self._sign_in_failed = False
        except OSError as error:
            self._sign_in_failed = True
            self._sign_in_notice = f"Could not open a terminal: {error}"
        self.changed.emit()

    @Slot()
    def signOut(self) -> None:
        self._sign_out_notice = self._sign_out_error = ""
        if self._pause_runtime is not None:
            self._pause_runtime()
        self._autopilot_enabled = self._running(self._autopilot_enabled)
        if not self._connections_async:
            self._finish_sign_out(*self._run_sign_out())
            return
        threading.Thread(
            target=lambda: self._sign_out_done.emit(*self._run_sign_out()),
            name="gitkeeper-gh-sign-out",
            daemon=True,
        ).start()

    def _run_sign_out(self) -> tuple[str, str]:
        try:
            (self._sign_out or gh_sign_out)()
        except GitHubCliMissing as error:
            return "", str(error)
        except (QueueError, OSError):
            return "", "GitHub sign-out failed; check gh auth status."
        return "Signed out of the GitHub CLI.", ""

    def _finish_sign_out(self, notice: str, error: str) -> None:
        self._sign_out_notice, self._sign_out_error = notice, error
        self.refreshConnections()
        self.changed.emit()

    @Slot(str, int, int)
    def moveModel(self, ladder_name: str, index: int, delta: int) -> None:
        target = self._ladder(ladder_name)
        if target is None:
            return
        to = index + delta
        if 0 <= index < len(target) and 0 <= to < len(target):
            target.insert(to, target.pop(index))
            self.changed.emit()

    @Slot()
    def refreshCatalog(self) -> None:
        if self._catalog_loading:
            return
        self._catalog_loading = True
        threading.Thread(target=self._load_catalog, name="gitkeeper-catalog", daemon=True).start()

    def _load_catalog(self) -> None:
        try:
            catalog = model_catalog.list_models(run=self._run)
        except FileNotFoundError:
            self._catalog_loaded.emit([], "OpenCode is not installed.")
            return
        except (OSError, ValueError) as error:
            self._catalog_loaded.emit([], str(error))
            return
        self._catalog_loaded.emit(list(catalog.models), catalog.error)

    def _apply_catalog(self, models, error) -> None:
        self._catalog_loading = False
        self._catalog_read = True
        self._catalog = list(models)
        self._catalog_error = error
        if self._store is not None:
            ladder.save_catalog(self._store, model_catalog.Catalog(tuple(models), error))
        self.changed.emit()

    def _engine_rows(self) -> list[dict]:
        rows = []
        for name, status in self._engine_statuses.items():
            engine = engines.REGISTRY[name]()
            tested = ladder.tested_entries(self._store, status.version) if self._store else set()
            count = (
                len(self._catalog)
                if name == "opencode"
                else sum(engines.split(entry)[0] == name for entry in tested)
            )
            rows.append(
                {
                    "name": name,
                    "label": engine.label,
                    "installed": status.installed,
                    "version": status.version,
                    "state": status.state,
                    "error": status.error,
                    "installUrl": engine.install_url,
                    # OpenCode's sign-in is with GitHub's: a check can tell when it is needed.
                    "canSignIn": name != "opencode"
                    and status.state == "ready"
                    and bool(engine.login_hint),
                    "models": count,
                    "reviewOnly": engine.review_only,
                }
            )
        return rows

    @Slot()
    def refreshEngines(self) -> None:
        if self.engines_thread is not None:
            return

        def work():
            try:
                self._engines_detected.emit(engines.detect_all())
            except (OSError, ConfigError):
                self._engines_detected.emit({})

        self.engines_thread = threading.Thread(target=work, name="gitkeeper-engines", daemon=True)
        self.engines_thread.start()

    @Slot(object)
    def _apply_engines(self, statuses) -> None:
        self.engines_thread = None
        self._engine_statuses = dict(statuses)
        self.changed.emit()

    @Slot(str, str, str)
    def testModel(self, engine: str, model: str, role: str) -> None:
        if self.test_thread is not None:
            return
        entry = f"{engine}:{model}"
        self._test_state = _no_test()
        self._test_state.update(state="testing", entry=entry, role=role)
        self.test_thread = threading.Thread(
            target=self._work_test, args=(entry, role), name="gitkeeper-model-test", daemon=True
        )
        self.test_thread.start()
        self.changed.emit()

    def _work_test(self, entry: str, role: str) -> None:
        status = None
        try:
            status = engines.engine_for(entry)[0].detect()
            result = (
                engines.TestResult(False, "other", status.error)
                if status.error
                else engines.test_model(entry, role)
            )
        except (OSError, ConfigError) as error:
            result = engines.TestResult(False, "other", str(error))
        self._test_done.emit(status, result)

    @Slot(object, object)
    def _finish_test(self, status, result) -> None:
        self.test_thread = None
        state = self._test_state
        version = status.version if status is not None else ""
        state["state"] = "passed" if result.passed else "failed"
        state["version"], state["kind"], state["error"] = version, result.error_kind, result.error
        name, _ = engines.split(state["entry"])
        if status is not None and name in self._engine_statuses:
            self._engine_statuses[name] = status
        if result.error_kind == INTERRUPTED:  # Stop says nothing about the model.
            self._test_state = _no_test()
        elif self._store is not None:
            store = self._store
            ladder.save_tested_model(store, state["entry"], state["role"], version, result.passed)
        self.changed.emit()

    @Slot(str)
    def addTestedModel(self, role: str) -> None:
        entry = self._test_state["entry"]
        if not entry or self._store is None:
            return
        if role == "worker" and engines.engine_for(entry)[0].review_only:
            return
        status = self._engine_statuses.get(engines.split(entry)[0])
        if status is None or entry not in ladder.tested_entries(self._store, status.version, role):
            return
        self._append_model(role, entry)

    @Slot()
    def checkForUpdates(self) -> None:
        if self._updates is None or self._update_busy:
            return
        self._update_busy = True
        self._update_available = False
        self._update_state = "checking"
        self._update_message = "Checking for updates…"
        self._update_key = "update.checking"
        self._update_values = {}
        self.changed.emit()
        threading.Thread(
            target=self._check_updates, name="gitkeeper-update-check", daemon=True
        ).start()

    def _check_updates(self) -> None:
        try:
            status = self._updates.check()
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            status = UpdateStatus("error", f"Could not check for updates: {error}")
        self._update_checked.emit(status)

    def _apply_update_status(self, status: UpdateStatus) -> None:
        self._update_busy = False
        self._update_state = status.state
        self._update_message = status.message
        self._update_key = status.key
        self._update_values = dict(status.values)
        self._update_detail = status.detail
        self._update_url = status.url
        self._update_available = status.state == "behind"
        self.changed.emit()

    @Slot()
    def applyUpdate(self) -> None:
        if self._updates is None or not self._update_available or self._update_busy:
            return
        self._update_busy = True
        self._update_state = "updating"
        self._update_message = "Updating…"
        self._update_key = "update.updating"
        self._update_values = {}
        self.changed.emit()
        threading.Thread(target=self._apply_update, name="gitkeeper-update", daemon=True).start()

    def _apply_update(self) -> None:
        try:
            result = self._updates.update()
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            result = UpdateResult("error", f"Could not update: {error}")
        self._update_applied.emit(result)

    def _apply_update_result(self, result: UpdateResult) -> None:
        self._update_busy = False
        self._update_state = result.state
        self._update_message = result.message
        self._update_key = result.key
        self._update_values = dict(result.values)
        self._update_detail = result.detail or self._update_detail
        self._update_available = False
        self.changed.emit()

    # Which Windows notifications the owner wants, by the setting's key.
    notify = Property("QVariantMap", lambda self: dict(self._notify), notify=changed)

    @Slot(str, bool)
    def setNotify(self, key: str, wanted: bool) -> None:
        if self._store is None or key not in self._notify:
            return
        with suppress(sqlite3.Error, QueueError):  # Not saved: the switch goes back.
            self._store.set_setting(key, "true" if wanted else "false")
            self._notify[key] = wanted
        self.changed.emit()

    titleStyles = Property("QVariantList", lambda self: list(TITLE_STYLES), constant=True)

    @Property(str, notify=changed)
    def titleBar(self) -> str:
        """One of the styles, or "turns", also when a newer version saved a name of its own."""
        return self._title_bar if self._title_bar in TITLE_STYLES else "turns"

    @Slot(str)
    def setTitleBar(self, name: str) -> None:
        if self._store is not None:
            with suppress(sqlite3.Error, QueueError):  # Not saved: the row goes back.
                self._store.set_setting("titleBar", name)
                self._title_bar = name
        self.changed.emit()

    titleBarMotion = Property(bool, lambda self: self._title_motion, notify=changed)

    @Slot(bool)
    def setTitleBarMotion(self, wanted: bool) -> None:
        if self._store is not None:
            with suppress(sqlite3.Error, QueueError):  # Not saved: the switch goes back.
                self._store.set_setting("titleBar.motion", "true" if wanted else "false")
                self._title_motion = wanted
        self.changed.emit()

    keepRuns = Property(bool, lambda self: self._keep[0], notify=changed)
    keepDays = Property(int, lambda self: self._keep[1], notify=changed)
    # The saved runs, in MB.
    diagnosticsUsed = Property(int, lambda self: self._diagnostics_used, notify=changed)
    diagnosticsBusy = Property(bool, lambda self: bool(self.diagnostics_thread), notify=changed)
    # How the last job ended: exported, cleared or failed; empty before the first one.
    diagnosticsState = Property(str, lambda self: self._diagnostics_state, notify=changed)
    diagnosticsError = Property(str, lambda self: self._diagnostics_error, notify=changed)

    @Slot(bool)
    def setKeepRuns(self, keep: bool) -> None:
        self._save_keep(keep, self._keep[1])

    @Slot(int)
    def setKeepDays(self, days: int) -> None:
        if days in KEEP_DAYS:
            self._save_keep(self._keep[0], days)

    def _save_keep(self, keep: bool, days: int) -> None:
        if self._store is None:
            return
        try:
            self._store.set_setting("diagnostics.keep_runs", "true" if keep else "false")
            self._store.set_setting("diagnostics.keep_days", str(days))
        except (sqlite3.Error, QueueError) as error:
            self._diagnostics_state, self._diagnostics_error = "failed", str(error)
        else:
            self._keep = (keep, days)
        self.changed.emit()

    @Slot()
    def refreshDiagnostics(self) -> None:
        """Read how much the saved runs use."""
        self._start_diagnostics("", lambda store, logs, now: None)

    @Slot(str, bool)
    def exportDiagnostics(self, path: str, include_replies: bool) -> None:
        """Write the zip to a path or to the file link that a save dialog gives."""
        target = Path(QUrl(path).toLocalFile() if path.startswith("file:") else path)

        def export(store, logs, now) -> None:
            run_archive.export_diagnostics(
                store, logs, target, now, include_replies=include_replies
            )

        self._start_diagnostics("exported", export)

    @Slot()
    def clearDiagnostics(self) -> None:
        self._start_diagnostics("cleared", run_archive.clear_diagnostics)

    def _start_diagnostics(self, state: str, job) -> None:
        if self._store is None or self.diagnostics_thread is not None:
            return
        self.diagnostics_thread = threading.Thread(
            target=self._work_diagnostics,
            args=(state, job),
            name="gitkeeper-diagnostics",
            daemon=True,
        )
        self.diagnostics_thread.start()
        self.changed.emit()

    def _work_diagnostics(self, state: str, job) -> None:
        error, used = "", self._diagnostics_used
        try:
            with closing(RelayStore(self._store.path)) as store:
                job(store, self._logs or logs_dir(), datetime.now(timezone.utc))
                used = run_archive.used_mb(store)
        except (sqlite3.Error, QueueError, OSError, ConfigError) as problem:
            state, error = "failed", str(problem)
        self._diagnostics_done.emit(state, error, used)

    def _finish_diagnostics(self, state: str, error: str, used: int) -> None:
        self.diagnostics_thread = None
        if state:  # A read of the size alone leaves the last job's result as it is.
            self._diagnostics_state, self._diagnostics_error = state, error
        self._diagnostics_used = used
        self.changed.emit()

    def _keep_ladders(self) -> None:
        """Take both lists as they are now for the saved ones."""
        self._saved_review, self._saved_worker = list(self._review), list(self._worker)

    @Slot()
    def undoLadders(self) -> None:
        self._review, self._worker = list(self._saved_review), list(self._saved_worker)
        self._validation_error = ""
        self.changed.emit()

    @Slot()
    def save(self) -> None:
        if self._config is None:
            return
        self._validation_error = ""
        try:
            known = self._catalog
            if (opencode := self._engine_statuses.get("opencode")) and not opencode.installed:
                known = [*known, *self._saved_worker]  # only OpenCode could say what is in its list
            catalog = model_catalog.Catalog(tuple(known))
            ladder.save_ladders(self._store, self._review, self._worker, catalog)
        except ConfigError as error:
            self._validation_error = translated_error(error, self._translator)
        else:
            self._keep_ladders()
            self._ladder_source = "set in the app"
            self.ladders_changed.emit()
        self.changed.emit()

    @Slot()
    def resetToConfig(self) -> None:
        if self._config is None:
            return
        ladder.reset_ladders(self._store)
        self._review = list(self._config.autopilot.review_models)
        self._worker = list(self._config.autopilot.worker_models)
        self._keep_ladders()
        self._ladder_source = "config.toml"
        self._validation_error = ""
        self.ladders_changed.emit()
        self.changed.emit()


class SetupViewModel(QObject):
    """First-run setup: write the first config from three fields."""

    changed = Signal()

    def __init__(self, config_path, translator=None) -> None:
        super().__init__()
        self._path = Path(config_path)
        self._translator = translator
        if translator is not None:
            translator.changed.connect(self.changed.emit)
        self._owner = self._repository = self._checks = ""
        self._no_checks = False
        self._error = ""
        self._saved = False

    owner = Property(str, lambda self: self._owner, notify=changed)
    repository = Property(str, lambda self: self._repository, notify=changed)
    checks = Property(str, lambda self: self._checks, notify=changed)
    error = Property(str, lambda self: self._error, notify=changed)
    saved = Property(bool, lambda self: self._saved, notify=changed)

    @Slot(str, str)
    def setField(self, name: str, value: str) -> None:
        if name in ("owner", "repository", "checks"):
            setattr(self, "_" + name, value)
            self.changed.emit()

    @Slot(bool)
    def setNoChecks(self, value: bool) -> None:
        self._no_checks = bool(value)

    @Slot()
    def save(self) -> None:
        try:
            parsed = parse_repository_input(self._repository)
            if self._no_checks:
                names = ()
            else:
                names = _check_names(self._checks)
                if not names:
                    raise _checks_required()
            create_config(self._path, self._owner, [parsed.repository], {parsed.repository: names})
        except (ConfigError, OSError) as error:
            self._error = translated_error(error, self._translator)
        else:
            self._error = ""
            self._saved = True
        self.changed.emit()
