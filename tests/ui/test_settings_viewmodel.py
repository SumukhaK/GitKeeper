import inspect
import json
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gitkeeper.queue.errors import GitHubAuthorizationError
from gitkeeper.relay import engines, ladder
from gitkeeper.relay.config import EXAMPLE, ConfigError, load_config
from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.engine import EngineStatus
from gitkeeper.relay.go_key import GO_KEY_TARGET
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.run_archive import archive_for
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app
from gitkeeper.ui.viewmodels.home import HomeViewModel
from gitkeeper.ui.viewmodels.settings import SettingsViewModel, SetupViewModel

GO_KIMI = "opencode-go/kimi-k3.1-pro"
GO_DEEP = "opencode-go/deepseek-v4-pro"
GO_GLM = "opencode-go/glm-5.3"


class FakeStore:
    def __init__(self):
        self.settings = {}

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value

    def set_focus_pr(self, repo, number):
        self.settings["focus_pr"] = f"{repo}#{number}"


def make_config(enabled=True, review=(GO_KIMI, GO_DEEP), worker=(GO_GLM,)):
    return SimpleNamespace(
        autopilot=SimpleNamespace(enabled=enabled, review_models=review, worker_models=worker),
        repositories=("SumukhaK/Setu-mobile",),
        required_checks={"SumukhaK/Setu-mobile": ("build", "test")},
        review_status=frozenset(),
    )


def states(rows):
    return [(row["id"], row["state"]) for row in rows]


def fake_run(calls=None, threads=None):
    stdout = GO_KIMI + "\n" + GO_GLM + "\n" + GO_DEEP + "\n"

    def run(argv, **kwargs):
        if calls is not None:
            calls.append(list(argv))
        if threads is not None:
            threads.append(threading.current_thread().name)
        if argv[-1] == "--version":
            return subprocess.CompletedProcess(argv, 0, "1.19.6", "")
        return subprocess.CompletedProcess(argv, 0, stdout, "")

    return run


def failing_run(stderr, calls=None):
    def run(argv, **kwargs):
        if calls is not None:
            calls.append(list(argv))
        if argv[-1] == "--version":
            return subprocess.CompletedProcess(argv, 0, "1.19.6", "")
        return subprocess.CompletedProcess(argv, 1, "", stderr)

    return run


def wait_catalog(view_model):
    deadline = time.monotonic() + 5
    while not (view_model.catalogModels or view_model.catalogError):
        assert time.monotonic() < deadline, "catalog did not load"
        QTest.qWait(10)


def load_catalog(view_model):
    if QApplication.instance() is None:
        QApplication([])
    view_model.refreshCatalog()
    wait_catalog(view_model)


def test_config_publication_modules_are_removed():
    root = Path(__file__).parents[2]

    assert not (root / "src" / "gitkeeper" / "ui" / "services" / "config_publisher.py").exists()
    assert not (root / "tests" / "ui" / "test_config_publisher.py").exists()
    assert not (root / "tests" / "fakes" / "fake_config_publisher.py").exists()


def test_app_main_does_not_accept_a_config_publisher():
    assert "config_publisher" not in inspect.signature(app.main).parameters


def test_settings_viewmodel_does_not_accept_a_config_publisher():
    with pytest.raises(TypeError):
        SettingsViewModel(object())


def test_settings_viewmodel_exposes_no_remote_publication_api():
    view_model = SettingsViewModel()

    for name in (
        "publish_settings",
        "refresh_config_pr",
        "worker_enabled",
        "worker_enable_status",
        "config_pr_url",
        "config_pr_state",
        "config_pr_validation",
        "config_pr_merge_status",
        "publication_error",
        "merged_settings",
        "validation_message",
        "opencode_model_id",
        "available_models",
        "next_model_suggestion",
        "set_opencode_model_id",
        "use_model",
    ):
        assert not hasattr(view_model, name), name


def test_motion_preference_starts_empty():
    view_model = SettingsViewModel()

    assert view_model.motion_preference == ""


def test_motion_preference_can_be_updated_locally():
    view_model = SettingsViewModel()
    changes = []
    view_model.changed.connect(lambda: changes.append(True))

    view_model.set_motion_preference("reduced")

    assert view_model.motion_preference == "reduced"
    assert len(changes) == 1


def test_motion_preference_can_be_disabled_locally():
    view_model = SettingsViewModel()

    view_model.set_motion_preference("disabled")

    assert view_model.motion_preference == "disabled"


def test_ladders_start_from_the_config_and_autopilot_follows_it():
    view_model = SettingsViewModel(FakeStore(), make_config())

    assert view_model.ladderSource == "config.toml"
    assert view_model.autopilotEnabled is True
    assert SettingsViewModel(FakeStore(), make_config(enabled=False)).autopilotEnabled is False
    assert states(view_model.reviewModels) == [
        (GO_KIMI, "missing"),
        (GO_DEEP, "missing"),
    ]
    assert states(view_model.workerModels) == [(GO_GLM, "missing")]


def test_saved_ladders_win_over_the_config_and_report_set_in_the_app():
    store = FakeStore()
    store.set_setting("autopilot_ladders", json.dumps({"review": [GO_GLM], "worker": [GO_KIMI]}))
    view_model = SettingsViewModel(store, make_config())

    assert view_model.ladderSource == "set in the app"
    assert states(view_model.reviewModels) == [(GO_GLM, "missing")]
    assert states(view_model.workerModels) == [(GO_KIMI, "missing")]


def test_edits_stay_local_until_save():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config())

    view_model.addModel("review", GO_GLM)
    view_model.moveModel("review", 2, -1)
    view_model.moveModel("review", 0, 1)
    assert [row["id"] for row in view_model.reviewModels] == [GO_GLM, GO_KIMI, GO_DEEP]

    view_model.moveModel("review", 0, -1)
    view_model.moveModel("review", 2, 1)
    view_model.removeModel("review", 9)
    view_model.addModel("fixes", GO_KIMI)
    assert [row["id"] for row in view_model.reviewModels] == [GO_GLM, GO_KIMI, GO_DEEP]

    view_model.removeModel("worker", 0)
    assert view_model.workerModels == []
    assert "autopilot_ladders" not in store.settings


def test_save_persists_both_ladders_and_marks_them_set_in_the_app():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)

    assert view_model.catalogModels == [GO_KIMI, GO_GLM, GO_DEEP]
    assert view_model.reviewModels[0]["state"] == "ready"

    view_model.addModel("worker", GO_KIMI)
    view_model.save()

    assert store.get_setting("autopilot_ladders", "") == json.dumps(
        {"review": [GO_KIMI, GO_DEEP], "worker": [GO_GLM, GO_KIMI]}
    )
    assert view_model.ladderSource == "set in the app"
    assert view_model.validationError == ""


def test_save_shows_the_not_in_plan_error_and_saves_nothing():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)

    view_model.addModel("review", "opencode-go/rogue")
    view_model.save()

    assert view_model.validationError == (
        "review_models has opencode-go/rogue, which is not in your model list. Sign in to its "
        "provider with `cmd /c opencode auth login`, then Refresh models."
    )
    assert "autopilot_ladders" not in store.settings


def test_a_sarvam_code_reviewer_is_saved_without_opencode():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config())
    view_model._engine_statuses = {"opencode": EngineStatus(False, "", "")}
    while view_model.reviewModels:
        view_model.removeModel("review", 0)
    view_model._review.append("sarvam-code:glm-5.3")
    view_model.save()
    assert view_model.validationError == ""
    assert json.loads(store.settings["autopilot_ladders"])["review"] == ["sarvam-code:glm-5.3"]

    view_model._worker.append("opencode-go/new")
    view_model.save()
    assert "opencode-go/new, which is not in your model list" in view_model.validationError


def test_save_fails_closed_until_the_catalog_loads():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config())

    view_model.save()

    assert view_model.validationError == (
        "review_models has opencode-go/kimi-k3.1-pro, which is not in your model list. Sign in "
        "to its provider with `cmd /c opencode auth login`, then Refresh models."
    )
    assert "autopilot_ladders" not in store.settings


def test_save_rejects_duplicates_and_empty_ladders_with_text():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)

    view_model.addModel("review", GO_KIMI)
    view_model.save()
    assert view_model.validationError == (
        "review_models must be non-empty unique provider/model strings."
    )
    assert "autopilot_ladders" not in store.settings

    view_model.removeModel("review", 2)
    view_model.removeModel("worker", 0)
    view_model.save()
    assert view_model.validationError == (
        "worker_models must be non-empty unique provider/model strings."
    )
    assert "autopilot_ladders" not in store.settings


def test_unsaved_changes_are_counted_and_undo_brings_the_saved_lists_back():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)
    assert view_model.unsavedChanges == 0

    view_model.moveModel("review", 0, 1)
    assert view_model.unsavedChanges == 1
    view_model.addModel("worker", GO_KIMI)
    assert view_model.unsavedChanges == 2
    view_model.moveModel("review", 1, -1)
    assert view_model.unsavedChanges == 1
    view_model.save()
    assert view_model.unsavedChanges == 0

    view_model.removeModel("review", 0)
    view_model.addModel("review", "opencode-go/rogue")
    view_model.removeModel("worker", 0)
    view_model.save()
    assert (view_model.unsavedChanges, view_model.validationError != "") == (3, True)
    view_model.undoLadders()
    assert (view_model.unsavedChanges, view_model.validationError) == (0, "")
    assert {
        "review": [row["id"] for row in view_model.reviewModels],
        "worker": [row["id"] for row in view_model.workerModels],
    } == json.loads(store.get_setting("autopilot_ladders", ""))

    view_model.addModel("review", GO_GLM)
    view_model.resetToConfig()
    assert view_model.unsavedChanges == 0


def test_reset_to_config_undoes_saved_and_unsaved_ladders():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)
    view_model.save()
    view_model.addModel("review", "opencode-go/rogue")
    view_model.save()

    assert view_model.validationError != ""

    view_model.resetToConfig()

    assert store.get_setting("autopilot_ladders", "") == ""
    assert view_model.ladderSource == "config.toml"
    assert view_model.validationError == ""
    assert [row["id"] for row in view_model.reviewModels] == [GO_KIMI, GO_DEEP]
    assert [row["id"] for row in view_model.workerModels] == [GO_GLM]


def test_refresh_loads_once_and_runs_off_the_ui_thread():
    calls = []
    threads = []
    view_model = SettingsViewModel(FakeStore(), make_config(), run=fake_run(calls, threads))

    assert calls == []

    view_model.refreshCatalog()
    view_model.refreshCatalog()
    wait_catalog(view_model)

    assert calls == [["opencode", "--version"], ["opencode", "models"]]
    assert all(name != threading.current_thread().name for name in threads)
    assert view_model.catalogError == ""


def test_catalog_failure_keeps_the_ladders_editable():
    store = FakeStore()
    store.set_setting("autopilot_ladders", json.dumps({"review": [GO_KIMI], "worker": [GO_GLM]}))
    view_model = SettingsViewModel(store, make_config(), run=failing_run("opencode: not logged in"))
    load_catalog(view_model)

    assert view_model.catalogModels == []
    assert view_model.catalogError == "opencode: not logged in"
    assert view_model.ladderSource == "set in the app"
    assert states(view_model.reviewModels) == [(GO_KIMI, "missing")]
    assert "model_catalog" not in store.settings


def test_a_loaded_catalog_is_saved_for_the_relay():
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config(), run=fake_run())
    load_catalog(view_model)

    assert json.loads(store.settings["model_catalog"]) == [GO_KIMI, GO_GLM, GO_DEEP]


def test_catalog_loader_reports_a_missing_opencode_binary():
    calls = []

    def run(argv, **kwargs):
        calls.append(list(argv))
        if len(calls) == 1:  # the words that Windows uses
            raise FileNotFoundError(2, "The system cannot find the file specified")
        raise OSError("opencode reload")

    view_model = SettingsViewModel(FakeStore(), make_config(), run=run)

    view_model.refreshCatalog()
    wait_catalog(view_model)

    assert view_model.catalogError == "OpenCode is not installed."
    assert view_model.catalogModels == []

    view_model.refreshCatalog()
    deadline = time.monotonic() + 5
    while view_model.catalogError != "opencode reload":
        assert time.monotonic() < deadline, "catalog did not load again"
        QTest.qWait(10)

    assert len(calls) == 2
    assert view_model.catalogModels == []


class FakeUpdates:
    def __init__(self, status, result=None):
        self.status = status
        self.result = result

    def check(self):
        return self.status

    def update(self):
        return self.result


def wait_updates(view_model):
    deadline = time.monotonic() + 5
    while view_model.updateBusy:
        assert time.monotonic() < deadline, "update check did not finish"
        QTest.qWait(10)


def test_check_and_apply_updates():
    from gitkeeper.relay.update_check import UpdateResult, UpdateStatus

    status = UpdateStatus(
        "behind", "3 commits behind origin/main.", "main @ a -> origin/main @ b", 3
    )
    result = UpdateResult("updated", "Updated to b - restart GitKeeper.", "main @ b")
    view_model = SettingsViewModel(
        FakeStore(),
        make_config(),
        run=fake_run(),
        updates=FakeUpdates(status, result),
    )
    view_model.checkForUpdates()
    wait_updates(view_model)
    assert view_model.updateState == "behind"
    assert view_model.updateAvailable is True
    assert "3 commits" in view_model.updateMessage
    view_model.applyUpdate()
    wait_updates(view_model)
    assert view_model.updateState == "updated"
    assert "restart" in view_model.updateMessage


def test_packaged_updates_expose_the_release_url():
    from gitkeeper.relay.update_check import UpdateStatus

    class PackagedUpdates:
        mode = "packaged"

        def check(self):
            return UpdateStatus(
                "behind",
                "v0.2.0 is available.",
                "v0.1.0 -> v0.2.0",
                1,
                "https://github.com/SumukhaK/GitKeeper/releases/tag/v0.2.0",
            )

    view_model = SettingsViewModel(
        FakeStore(), make_config(), run=fake_run(), updates=PackagedUpdates()
    )
    view_model.checkForUpdates()
    wait_updates(view_model)
    assert view_model.updateMode == "packaged"
    assert view_model.updateAvailable is True
    assert view_model.updateUrl.endswith("v0.2.0")


def test_autopilot_switch_persists_and_resumes(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE.replace("enabled = true", "enabled = false"), encoding="utf-8")
    calls = []
    store = FakeStore()

    def resume():
        calls.append("resume")

    view_model = SettingsViewModel(
        store,
        make_config(enabled=False),
        run=fake_run(),
        config_path=path,
        resume_runtime=resume,
        pause_runtime=lambda: calls.append("pause"),
    )

    view_model.setAutopilotEnabled(True)
    assert view_model.autopilotEnabled is True
    assert view_model.autopilotError == ""
    assert calls == ["resume"]
    assert store.settings["autopilot_paused"] == "false"
    assert load_config(path).autopilot.enabled is False

    view_model.setAutopilotEnabled(False)
    assert view_model.autopilotEnabled is False
    assert calls == ["resume", "pause"]
    assert store.settings["autopilot_paused"] == "true"
    assert load_config(path).autopilot.enabled is False


def test_home_autopilot_changes_reach_the_header_switch():
    view_model = SettingsViewModel(FakeStore(), make_config(enabled=False), run=fake_run())
    seen = []
    view_model.autopilot_changed.connect(seen.append)

    view_model.followAutopilot(True)
    assert view_model.autopilotEnabled is True
    assert seen == [True]
    view_model.followAutopilot(False)
    assert view_model.autopilotEnabled is False
    assert seen == [True, False]


def test_a_persisted_pause_shows_off_and_the_switch_resumes_it(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    store = FakeStore()
    store.settings["autopilot_paused"] = "true"
    view_model = SettingsViewModel(
        store,
        make_config(enabled=True),
        run=fake_run(),
        config_path=path,
        resume_runtime=lambda: store.settings.__setitem__("autopilot_paused", "false"),
    )

    assert view_model.autopilotEnabled is False
    view_model.setAutopilotEnabled(True)
    assert view_model.autopilotEnabled is True


def test_autopilot_switch_reports_write_errors(tmp_path):
    class FailingStore(FakeStore):
        def set_setting(self, key, value):
            raise sqlite3.OperationalError("read only")

    view_model = SettingsViewModel(
        FailingStore(),
        make_config(enabled=False),
        run=fake_run(),
        config_path=tmp_path / "config.toml",
    )

    view_model.setAutopilotEnabled(True)
    assert view_model.autopilotEnabled is False
    assert view_model.autopilotError


def test_motion_only_instance_is_inert():
    view_model = SettingsViewModel()
    assert view_model.autopilotEnabled is False

    view_model.save()
    view_model.resetToConfig()
    assert view_model.validationError == ""


class FakeGithub:
    def __init__(self, open_=True, checks=("build", "test")):
        self.open, self.checks = open_, checks

    def get_pr_details(self, repository, number):
        return SimpleNamespace(is_open=self.open, head_sha="a" * 40)

    def get_check_names(self, repository, head_sha):
        return self.checks


def test_repositories_edit_the_config_and_focus_prs(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    store = FakeStore()
    view_model = SettingsViewModel(
        store,
        load_config(path),
        config_path=path,
        github=FakeGithub(),
        repository_async=False,
    )
    view_model.addRepository("https://github.com/other/repo/pull/9", "")
    assert store.settings["focus_pr"] == "other/repo#9"
    assert [(r["name"], r["checks"]) for r in view_model.repositories] == [
        ("SumukhaK/Setu-mobile", "build, test"),
        ("other/repo", "build, test"),
    ]
    said = "Saved other/repo. Focused PR #9. Restart GitKeeper to apply."
    assert view_model.repositoryNotice == said
    view_model.addRepository("other/repo", "")
    assert view_model.repositoryNotice == "Saved other/repo. Restart GitKeeper to apply."
    view_model.removeRepository("SumukhaK/Setu-mobile")
    assert load_config(path).repositories == ("other/repo",)


def test_closed_pr_and_invalid_input(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    store = FakeStore()
    view_model = SettingsViewModel(
        store,
        load_config(path),
        config_path=path,
        github=FakeGithub(open_=False),
        repository_async=False,
    )
    view_model.addRepository("https://github.com/other/repo/pull/9", "lint")
    assert "focus_pr" not in store.settings
    assert "closed or merged" in view_model.repositoryNotice

    view_model.addRepository("https://gitlab.com/o/r", "build")
    assert view_model.repositoryError
    assert load_config(path).repositories == ("SumukhaK/Setu-mobile", "other/repo")


def test_adding_a_pr_runs_the_lookup_off_the_caller_thread(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    started, release = threading.Event(), threading.Event()
    names = []

    class BlockingGithub(FakeGithub):
        def get_pr_details(self, repository, pr):
            names.append(threading.current_thread().name)
            started.set()
            release.wait(2)
            return super().get_pr_details(repository, pr)

    view_model = SettingsViewModel(
        FakeStore(), load_config(path), config_path=path, github=BlockingGithub()
    )
    view_model.addRepository("https://github.com/other/repo/pull/9", "")
    assert started.wait(2)
    thread = view_model._repository_thread
    view_model._repository_focused.disconnect()
    release.set()
    if thread is not None:
        thread.join(2)
    assert names == ["gitkeeper-add-repository"]


def test_connections_status_and_sign_in_are_injected():
    opened = []
    status = {"github": "signed in", "account": "SumukhaK", "opencode": "signed in", "error": ""}
    view_model = SettingsViewModel(
        FakeStore(),
        make_config(),
        connection_check=lambda: status,
        connections_async=False,
        open_terminal=opened.append,
    )
    view_model.refreshConnections()
    view_model.signIn()
    assert view_model.connections["account"] == "SumukhaK" and opened == [
        "cmd /c opencode auth login"
    ]

    status |= {"github": "not signed in", "engines": [{"login_hint": "sarvam-code login"}]}
    view_model.refreshConnections()
    view_model.signIn()
    assert opened[1] == "gh auth login\ngh auth setup-git\nsarvam-code login"

    for error in (OSError("gh missing"), sqlite3.OperationalError("gh missing")):

        def missing(error=error):
            raise error

        failing = SettingsViewModel(
            FakeStore(), make_config(), connection_check=missing, connections_async=False
        )
        failing.refreshConnections()
        assert "gh missing" in failing.connectionsError


def test_connections_follow_the_signed_in_account(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(),
        load_config(path),
        config_path=path,
        follow_account=True,
        connection_check=lambda: _status(account="Rakeshcool"),
        connections_async=False,
    )
    owners = []
    view_model.owner_changed.connect(owners.append)

    view_model.refreshConnections()

    assert load_config(path).owner == "Rakeshcool"
    assert view_model.configOwner == "Rakeshcool"
    assert owners == ["Rakeshcool"]
    assert "@Rakeshcool" in view_model.ownerNotice


def test_account_follow_ignores_an_invalid_login(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(),
        load_config(path),
        config_path=path,
        follow_account=True,
        connection_check=lambda: _status(account="bad owner"),
        connections_async=False,
    )

    view_model.refreshConnections()

    assert load_config(path).owner == "SumukhaK"
    assert view_model.configOwner == "SumukhaK"
    assert view_model.ownerNotice == ""


def test_refresh_connections_does_not_block_the_caller():
    started, release = threading.Event(), threading.Event()

    def check():
        started.set()
        release.wait(2)
        return {"github": "signed in", "account": "", "opencode": "signed in", "error": ""}

    view_model = SettingsViewModel(FakeStore(), make_config(), connection_check=check)

    view_model.refreshConnections()

    assert started.wait(2)
    assert view_model._connections_loading is True
    release.set()
    deadline = time.monotonic() + 5
    while view_model._connections_loading:
        assert time.monotonic() < deadline, "connections did not load"
        QTest.qWait(10)


def test_go_key_saves_and_clears_in_credential_manager_not_the_store(caplog, credentials):
    store = FakeStore()
    view_model = SettingsViewModel(store, make_config())

    view_model.saveGoKey("sk-secret-value")
    assert credentials.entries[GO_KEY_TARGET] == "sk-secret-value".encode("utf-16-le")
    assert store.settings == {}
    assert (view_model.goKeySet, view_model.goKeyNoticeKey) == (True, "settings.goKeySaved")
    assert "sk-secret-value" not in caplog.text

    view_model.clearGoKey()
    assert (GO_KEY_TARGET in credentials.entries, view_model.goKeySet) == (False, False)
    assert view_model.goKeyNoticeKey == "settings.goKeyCleared"


def test_a_go_key_that_cannot_be_saved_says_so(monkeypatch):
    def unavailable():
        raise CredentialStoreUnavailable("Windows Credential Manager is only on Windows.")

    monkeypatch.setattr("gitkeeper.relay.go_key.default_backend", unavailable)
    view_model = SettingsViewModel(FakeStore(), make_config())
    view_model.saveGoKey("sk-secret-value")
    assert (view_model.goKeySet, view_model.goKeyNoticeKey) == (False, "settings.goKeySaveFailed")
    view_model.clearGoKey()
    assert view_model.goKeyNoticeKey == "settings.goKeyClearFailed"


def test_the_go_key_shows_only_for_go_ladders_or_a_saved_key(credentials):
    store = FakeStore()
    non_go = make_config(review=("anthropic/claude",), worker=("ollama/qwen",))
    view_model = SettingsViewModel(store, non_go)
    assert view_model.showsGoKey is False

    view_model.addModel("worker", GO_GLM)
    assert view_model.showsGoKey is True
    view_model.removeModel("worker", 1)
    assert view_model.showsGoKey is False

    credentials.entries[GO_KEY_TARGET] = "sk-secret-value".encode("utf-16-le")
    assert SettingsViewModel(store, non_go).showsGoKey is True
    assert SettingsViewModel(FakeStore(), make_config()).showsGoKey is True


def test_providers_lists_what_opencode_is_signed_in_to():
    view_model = SettingsViewModel(FakeStore(), make_config(), run=fake_run())
    assert view_model.providers == ""
    load_catalog(view_model)
    assert view_model.providers == "opencode-go"


def test_setup_writes_a_valid_config_and_reports_restart(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "https://github.com/SumukhaK/GitKeeper/")
    setup.setField("checks", "build, test")
    setup.save()
    assert (setup.error, setup.saved) == ("", True)
    config = load_config(path)
    assert config.repositories == ("SumukhaK/GitKeeper",)
    assert config.required_checks == {"SumukhaK/GitKeeper": ("build", "test")}
    assert config.autopilot.enabled is False

    invalid = SetupViewModel(tmp_path / "other.toml")
    invalid.setField("owner", "bad owner")
    invalid.save()
    assert invalid.error and not (tmp_path / "other.toml").exists()


def test_setup_needs_checks_unless_no_checks_is_ticked(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.save()
    assert setup.error == "Enter at least one required check, or tick “No required checks”."
    assert not path.exists()
    setup.setNoChecks(True)
    setup.save()
    assert (setup.error, setup.saved) == ("", True)
    assert load_config(path).required_checks == {"SumukhaK/GitKeeper": ()}


@pytest.mark.parametrize(
    ("names", "text"),
    [
        (("Lint, test", "build"), '"Lint, test", build'),
        (("build", "Tests (ubuntu, 3.10)"), "build, Tests (ubuntu, 3.10)"),
        (("deploy (a (b), c)", "build"), "deploy (a (b), c), build"),
        (('Say "hi", then stop', "build"), '"Say ""hi"", then stop", build'),
        (("a (b", "c) d"), '"a (b", c) d'),
        (('"quoted"', 'say "hi"'), '"""quoted""", say "hi"'),
        (('"open',), '"""open"'),
        (('Build, "fast" tests',), '"Build, ""fast"" tests"'),
        (('Lint, "x',), '"Lint, ""x"'),
    ],
)
def test_an_edit_saved_without_a_change_keeps_every_check_name(tmp_path, names, text):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    config = replace(load_config(path), required_checks={"SumukhaK/Setu-mobile": names})
    view_model = SettingsViewModel(FakeStore(), config, config_path=path, repository_async=False)

    assert view_model.repositories[0]["checks"] == text
    view_model.addRepository("SumukhaK/Setu-mobile", text)

    assert load_config(path).required_checks == {"SumukhaK/Setu-mobile": names}


def test_setup_reads_a_check_name_in_quotes_in_one_piece(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", ' "Lint, test" ,build')
    setup.save()
    assert load_config(path).required_checks == {"SumukhaK/GitKeeper": ("Lint, test", "build")}


def test_settings_rejects_a_check_name_with_an_unclosed_quote(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(), load_config(path), config_path=path, repository_async=False
    )
    saved = []
    view_model.repositories_saved.connect(lambda: saved.append(True))

    view_model.addRepository("SumukhaK/Setu-mobile", '"open')
    assert view_model.repositoryError == (
        "A required check starts with a quote that is not closed."
    )
    view_model.addRepository("SumukhaK/Setu-mobile", 'build, "open')

    assert path.read_text(encoding="utf-8") == before
    assert [r["checks"] for r in view_model.repositories] == ["build, test"]
    assert saved == []


def test_settings_rejects_an_escaped_quote_in_an_unclosed_check_name(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(), load_config(path), config_path=path, repository_async=False
    )
    saved = []
    view_model.repositories_saved.connect(lambda: saved.append(True))

    view_model.addRepository("SumukhaK/Setu-mobile", '"say ""hi')
    assert view_model.repositoryError == (
        "A required check starts with a quote that is not closed."
    )
    assert path.read_text(encoding="utf-8") == before
    assert [r["checks"] for r in view_model.repositories] == ["build, test"]
    assert saved == []


def test_setup_rejects_a_check_name_with_an_unclosed_quote(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", '"open')
    setup.save()
    assert setup.error == "A required check starts with a quote that is not closed."
    assert not path.exists()
    assert setup.checks == '"open'


def test_setup_rejects_an_escaped_quote_in_an_unclosed_check_name(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", '"say ""hi')
    setup.save()
    assert setup.error == "A required check starts with a quote that is not closed."
    assert not path.exists()
    assert setup.checks == '"say ""hi'


def test_a_quote_inside_a_check_name_is_still_allowed(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", 'Build 24" screen, "Lint, test"')
    setup.save()
    assert setup.error == ""
    assert load_config(path).required_checks == {
        "SumukhaK/GitKeeper": ('Build 24" screen', "Lint, test")
    }


def test_setup_reads_a_closed_quote_followed_by_words_and_a_check_name(tmp_path):
    path = tmp_path / "config.toml"
    setup = SetupViewModel(path)
    setup.setField("owner", "SumukhaK")
    setup.setField("repository", "SumukhaK/GitKeeper")
    setup.setField("checks", '"Lint" extra, build')
    setup.save()
    assert setup.error == ""
    assert load_config(path).required_checks == {"SumukhaK/GitKeeper": ('"Lint" extra', "build")}


def test_settings_adds_a_repository_without_checks_only_when_ticked(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(), load_config(path), config_path=path, repository_async=False
    )
    view_model.addRepository("other/repo", "")
    assert "No required checks" in view_model.repositoryError
    assert load_config(path).repositories == ("SumukhaK/Setu-mobile",)
    view_model.setNoChecks(True)
    view_model.addRepository("other/repo", "")
    view_model.addRepository("SumukhaK/Setu-mobile", "")
    assert load_config(path).required_checks == {"SumukhaK/Setu-mobile": (), "other/repo": ()}
    assert [r["checks"] for r in view_model.repositories] == ["", ""]


def test_catalog_recovers_from_a_non_oserror_failure():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[-1] == "--version":
            return subprocess.CompletedProcess(argv, 0, "1.19.6", "")
        if len(calls) == 2:
            raise ValueError("catalog exploded")
        return subprocess.CompletedProcess(argv, 0, GO_KIMI + "\n" + GO_GLM + "\n", "")

    view_model = SettingsViewModel(FakeStore(), make_config(), run=run)
    load_catalog(view_model)

    assert view_model.catalogError == "catalog exploded"

    view_model.refreshCatalog()
    deadline = time.monotonic() + 5
    while not view_model.catalogModels:
        assert time.monotonic() < deadline, "catalog did not reload"
        QTest.qWait(10)


def _status(github="signed in", account="Octo-Dev"):
    return dict(
        github=github, account=account, github_error="", opencode="not signed in", opencode_error=""
    )


def test_home_keeps_github_signed_in_when_opencode_is_missing():
    status = dict(_status(), opencode_error="OpenCode is not installed.")
    home = HomeViewModel(connection_check=lambda: status)
    home.checkAuth()
    assert (home.authStatus, home.githubAccount) == ("signed_in", "Octo-Dev")


def test_lists_saved_during_a_connection_check_are_checked_once_more():
    config, store, checked = make_config(), FakeStore(), []
    started, release = threading.Event(), threading.Event()

    def check():
        checked.append(ladder.worker_models(config, store))
        started.set()
        release.wait(2)
        return _status(account=f"check-{len(checked)}")

    view_model = SettingsViewModel(store, config, run=fake_run(), connection_check=check)
    load_catalog(view_model)
    view_model.ladders_changed.connect(view_model.refreshConnections)  # As the app does.
    view_model.refreshConnections()
    assert started.wait(2)
    for model in (GO_KIMI, GO_DEEP):
        view_model.addModel("worker", model)
        view_model.save()
        assert view_model.validationError == ""
    release.set()

    deadline = time.monotonic() + 2
    while view_model.connections["account"] != "check-2" and time.monotonic() < deadline:
        QTest.qWait(10)
    QTest.qWait(50)
    assert checked == [(GO_GLM,), (GO_GLM, GO_KIMI, GO_DEEP)]


def test_sign_out_pauses_refreshes_and_reports_failures():
    calls, paused = [], []
    states = iter([_status(), _status(github="not signed in", account="")])
    view_model = SettingsViewModel(
        FakeStore(),
        make_config(),
        connection_check=lambda: next(states),
        connections_async=False,
        sign_out=lambda: calls.append("logout"),
        pause_runtime=lambda: paused.append(True),
    )
    view_model.refreshConnections()
    view_model.signOut()
    assert calls == ["logout"] and paused == [True] and "Signed out" in view_model.signOutNotice

    def fail():
        raise GitHubAuthorizationError()

    failing = SettingsViewModel(
        FakeStore(),
        make_config(),
        connection_check=lambda: _status(),
        sign_out=fail,
        connections_async=False,
    )
    failing.signOut()
    assert "sign-out failed" in failing.signOutError and failing.signOutNotice == ""


def test_settings_publishes_the_installed_version():
    view_model = SettingsViewModel(
        FakeStore(),
        make_config(),
        run=fake_run(),
        updates=SimpleNamespace(mode="source", version="0.1.4"),
    )

    assert view_model.version == "0.1.4"


def test_follow_account_from_start_rewrites_the_owner(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE, encoding="utf-8")
    view_model = SettingsViewModel(
        FakeStore(), load_config(path), config_path=path, follow_account=True
    )
    owners = []
    view_model.owner_changed.connect(owners.append)

    view_model.followAccount("Rakeshcool")
    view_model.followAccount("Rakeshcool")

    assert load_config(path).owner == "Rakeshcool"
    assert owners == ["Rakeshcool"]


def test_model_notices_wait_for_a_good_catalog_read():
    view_model = SettingsViewModel(
        FakeStore(), make_config(review=("gone/x",), worker=(GO_GLM, "gone/y")), run=fake_run()
    )
    assert view_model.modelNotices == []

    load_catalog(view_model)

    assert view_model.modelNotices == [
        {"key": "settings.noReviewModels", "models": "gone/x"},
        {"key": "settings.skippedModels", "models": "gone/y"},
    ]


def test_a_failed_catalog_read_shows_no_model_notice():
    view_model = SettingsViewModel(
        FakeStore(), make_config(review=("gone/x",)), run=failing_run("timeout")
    )
    load_catalog(view_model)
    assert view_model.modelNotices == []


@pytest.fixture
def diagnostics(tmp_path):
    """Settings on a real store, with a log and a saved run of a little over 1 MB."""
    if QApplication.instance() is None:
        QApplication([])
    logs, run = tmp_path / "logs", tmp_path / "runs" / "20261223T090000-build-issue5-abcdef"
    logs.mkdir()
    run.mkdir(parents=True)
    (logs / "gitkeeper.log").write_text("line\n", encoding="utf-8")
    (run / "reply.md").write_text("x" * 1_100_000, encoding="utf-8")
    with closing(RelayStore(tmp_path / "relay.sqlite3")) as store:
        store.record_problem("app", "stopped", "unknown", "", "", at=datetime.now(timezone.utc))
        yield SettingsViewModel(store, make_config(), logs=logs), store


def finish_diagnostics(view_model):
    view_model.diagnostics_thread.join(5)
    QTest.qWait(1)
    assert not view_model.diagnosticsBusy


def test_the_diagnostics_choices_are_saved_at_once_and_reach_the_archive(diagnostics):
    view_model, store = diagnostics
    assert (view_model.keepRuns, view_model.keepDays) == (True, 14)

    view_model.setKeepRuns(False)
    view_model.setKeepDays(30)
    view_model.setKeepDays(5)  # Not one of the choices.

    again = SettingsViewModel(store, make_config())
    assert (view_model.keepRuns, view_model.keepDays) == (False, 30)
    assert (again.keepRuns, again.keepDays) == (False, 30)
    archive = archive_for(store)
    assert (archive.enabled, archive.keep_days) == (False, 30)


def test_export_and_clear_run_off_the_ui_thread_and_say_how_it_went(diagnostics, tmp_path):
    view_model, store = diagnostics
    view_model.refreshDiagnostics()
    finish_diagnostics(view_model)
    assert (view_model.diagnosticsUsed, view_model.diagnosticsState) == (2, "")

    chosen = tmp_path / "my report.zip"
    view_model.exportDiagnostics(QUrl.fromLocalFile(str(chosen)).toString(), False)
    assert view_model.diagnosticsBusy
    assert view_model.diagnostics_thread.name == "gitkeeper-diagnostics"
    finish_diagnostics(view_model)
    assert view_model.diagnosticsState == "exported"
    assert chosen.exists()

    view_model.exportDiagnostics(str(tmp_path / "missing" / "a.zip"), True)
    finish_diagnostics(view_model)
    assert view_model.diagnosticsState == "failed"
    assert "missing" in view_model.diagnosticsError
    view_model.refreshDiagnostics()
    finish_diagnostics(view_model)
    assert view_model.diagnosticsState == "failed"
    assert "missing" in view_model.diagnosticsError

    view_model.clearDiagnostics()
    finish_diagnostics(view_model)
    assert (view_model.diagnosticsState, view_model.diagnosticsError) == ("cleared", "")
    assert view_model.diagnosticsUsed == 0
    assert store.open_problem_count() == 0


TYPED = "sarvam-code:sarvam-105b"
UI_THREAD = threading.current_thread().name


def stub_engine(detected, calls):
    def detect():
        calls.append(("detect", threading.current_thread().name))
        return detected["value"]

    return SimpleNamespace(
        name="sarvam-code",
        label="Sarvam Code",
        install_url="",
        review_only=False,
        login_hint="",
        detect=detect,
    )


@pytest.fixture
def typed_engine(monkeypatch):
    if QApplication.instance() is None:
        QApplication([])
    statuses = {
        "opencode": EngineStatus(True, "1.0.7", ""),
        "sarvam-code": EngineStatus(True, "2.3.4", ""),
    }
    detected, calls, store = {"value": statuses["sarvam-code"]}, [], FakeStore()
    monkeypatch.setattr(
        engines,
        "REGISTRY",
        {"opencode": OpenCodeEngine, "sarvam-code": lambda: stub_engine(detected, calls)},
    )

    def detect_all():
        calls.append(("detect_all", threading.current_thread().name))
        return dict(statuses)

    def test_model(entry, role):
        calls.append((("test_model", entry, role), threading.current_thread().name))
        return engines.TestResult(True, "none", "")

    monkeypatch.setattr(engines, "detect_all", detect_all)
    monkeypatch.setattr(engines, "test_model", test_model)
    return SimpleNamespace(statuses=statuses, detected=detected, calls=calls, store=store)


@pytest.fixture
def ready(typed_engine):
    vm = SettingsViewModel(typed_engine.store, make_config(), run=fake_run())
    vm.ctx = typed_engine
    vm.refreshEngines()
    finish_engines(vm)
    return vm


def finish_engines(view_model):
    view_model.engines_thread.join(5)
    QTest.qWait(1)


def run_test(view_model, role="review"):
    view_model.testModel("sarvam-code", "sarvam-105b", role)
    view_model.test_thread.join(5)
    QTest.qWait(1)


def test_engines_are_empty_until_refresh_and_detection_runs_off_the_ui_thread(typed_engine):
    vm = SettingsViewModel(typed_engine.store, make_config(), run=fake_run())
    assert (vm.engines, vm.testState["state"]) == ([], "idle")
    vm.refreshEngines()
    finish_engines(vm)
    assert [tuple(r.values()) for r in vm.engines] == [
        (
            "opencode",
            "OpenCode",
            True,
            "1.0.7",
            "ready",
            "",
            "https://opencode.ai/v1/docs/",
            False,
            0,
            False,
        ),
        ("sarvam-code", "Sarvam Code", True, "2.3.4", "ready", "", "", False, 0, False),
    ]
    assert [(c[0], c[1] != UI_THREAD) for c in typed_engine.calls] == [("detect_all", True)]

    load_catalog(vm)
    assert [r["models"] for r in vm.engines] == [3, 0]
    ladder.save_tested_model(typed_engine.store, TYPED, "review", "2.3.4", True)
    assert [r["models"] for r in vm.engines] == [3, 1]


def test_the_test_and_detection_run_off_the_ui_thread_and_a_second_call_does_nothing(
    ready, monkeypatch
):
    calls = ready.ctx.calls
    started, release = threading.Event(), threading.Event()

    def slow_test(entry, role):
        calls.append((("test_model", entry, role), threading.current_thread().name))
        started.set()
        release.wait(3)
        return engines.TestResult(True, "none", "")

    monkeypatch.setattr(engines, "test_model", slow_test)
    ready.testModel("sarvam-code", "sarvam-105b", "review")
    assert started.wait(2)
    assert tuple(ready.testState.values())[:3] == ("testing", TYPED, "review")
    ready.testModel("opencode", "other", "worker")
    release.set()
    ready.test_thread.join(5)
    QTest.qWait(1)
    assert [c[0] for c in calls][-2:] == ["detect", ("test_model", TYPED, "review")]
    assert all(name != UI_THREAD for _, name in calls)
    assert tuple(ready.testState.values()) == ("passed", TYPED, "review", "2.3.4", "none", "")


def test_a_detection_error_fails_the_test_and_updates_the_row(ready):
    ready.ctx.detected["value"] = EngineStatus(True, "2.3.5", "Sarvam Code is unreadable.")
    run_test(ready)
    assert ready.testState["error"] == "Sarvam Code is unreadable."
    assert ready.engines[1]["version"] == "2.3.5"


def test_a_passed_test_shows_everything_the_fresh_detection_said(ready):
    ready.ctx.statuses["sarvam-code"] = EngineStatus(True, "2.3.4", "Sarvam Code is unreadable.")
    ready.refreshEngines()
    finish_engines(ready)
    assert ready.engines[1]["state"] == "repair"

    ready.ctx.detected["value"] = EngineStatus(True, "2.3.5", "")
    run_test(ready)
    row = ready.engines[1]
    assert (row["state"], row["version"], row["error"]) == ("ready", "2.3.5", "")


@pytest.mark.parametrize("problem", [OSError("disk gone"), ConfigError("bad entry")])
def test_an_exception_in_the_thread_ends_as_failed(ready, monkeypatch, problem):
    def broken(entry, role):
        raise problem

    monkeypatch.setattr(engines, "test_model", broken)
    run_test(ready)
    assert ready.testState["state"] == "failed"
    assert ready.testState["error"] == str(problem)
    assert ready.test_thread is None


def test_add_tested_model_is_refused_before_a_test(ready):
    ready.addModel("review", TYPED)
    ready.addTestedModel("review")
    assert ready.unsavedChanges == 0


def test_add_tested_model_is_refused_after_a_failed_test(ready, monkeypatch):
    monkeypatch.setattr(engines, "test_model", lambda e, r: engines.TestResult(False, "limit", ""))
    run_test(ready)
    ready.addTestedModel("review")
    assert ready.unsavedChanges == 0


def test_a_test_that_stop_cut_off_counts_as_nothing(ready, monkeypatch):
    run_test(ready)
    saved = ladder.tested_models(ready.ctx.store)
    cut_off = engines.TestResult(False, "interrupted", "no reply")
    monkeypatch.setattr(engines, "test_model", lambda entry, role: cut_off)

    run_test(ready)

    assert ladder.tested_models(ready.ctx.store) == saved
    assert saved[0]["ok"] is True
    assert ready.testState == dict.fromkeys(ready.testState, "") | {"state": "idle"}
    assert ready.test_thread is None


def test_add_tested_model_is_refused_for_the_other_role(ready):
    run_test(ready, "review")
    ready.addTestedModel("worker")
    assert ready.unsavedChanges == 0


def test_a_review_only_model_is_refused_for_build_and_fix(ready, monkeypatch):
    engine = stub_engine(ready.ctx.detected, ready.ctx.calls)
    engine.review_only = True
    monkeypatch.setitem(engines.REGISTRY, "sarvam-code", lambda: engine)
    assert [row["reviewOnly"] for row in ready.engines] == [False, True]
    run_test(ready, "worker")
    ready.addTestedModel("worker")
    assert ready.unsavedChanges == 0
    run_test(ready, "review")
    ready.addTestedModel("review")
    assert ready.reviewModels[-1]["id"] == TYPED


def test_add_tested_model_is_refused_after_the_engines_version_changed(ready):
    run_test(ready)
    ready.ctx.statuses["sarvam-code"] = EngineStatus(True, "2.4.0", "")
    ready.refreshEngines()
    finish_engines(ready)
    ready.addTestedModel("review")
    assert ready.unsavedChanges == 0


def test_a_passed_typed_model_is_added_and_saved_as_its_entry(ready):
    load_catalog(ready)
    run_test(ready)
    ready.addTestedModel("review")
    assert ready.reviewModels[-1]["id"] == TYPED
    ready.save()
    saved = json.loads(ready.ctx.store.settings["autopilot_ladders"])
    assert saved["review"] == [GO_KIMI, GO_DEEP, TYPED]


@pytest.mark.parametrize(
    "status",
    [
        EngineStatus(False, "", "Sarvam Code is not installed."),
        EngineStatus(True, "0.1.0", "too old", outdated=True),
        EngineStatus(True, "", "unreadable"),
    ],
)
@pytest.mark.parametrize("load", [None, load_catalog])
def test_an_engine_that_cannot_run_has_a_notice_also_without_a_catalog(ready, status, load):
    ready._review, ready._worker = [TYPED], [TYPED, GO_GLM]
    if load:
        load(ready)
    assert ready.modelNotices == []
    ready.ctx.statuses["sarvam-code"] = status
    ready.refreshEngines()
    finish_engines(ready)
    assert ready.modelNotices == [
        {"key": "settings.noReviewModels", "models": TYPED},
        {"key": "settings.skippedModels", "models": TYPED},
    ]
