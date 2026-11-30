import base64
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitkeeper.__main__ import compose, load_templates, main
from gitkeeper.queue.errors import PullRequestNotFound
from gitkeeper.queue.models import CheckConclusion, CheckResult, CheckState, PullRequestSnapshot
from gitkeeper.relay import config as config_module
from gitkeeper.relay.config import ConfigError, config_path, data_dir, load_config, store_path
from gitkeeper.relay.poller import RelayPoller
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

REPO = "SumukhaK/Setu-mobile"
OWNER = "SumukhaK"
SHA = "a" * 40
API = "https://api.github.com"
EXAMPLE = """owner = "SumukhaK"
repositories = ["SumukhaK/Setu-mobile"]

[required_checks]
"SumukhaK/Setu-mobile" = ["build", "test"]
"""


def write_config(path, text=EXAMPLE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_data_paths_follow_the_platform(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(config_module.Path, "home", lambda: tmp_path / "home")

    assert data_dir(windows=True) == tmp_path / "local" / "GitKeeper"
    assert data_dir(windows=False) == tmp_path / "home" / ".gitkeeper"
    assert config_path(windows=True) == tmp_path / "local" / "GitKeeper" / "config.toml"
    assert store_path(windows=False) == tmp_path / "home" / ".gitkeeper" / "relay.sqlite3"


def test_load_config_reads_the_pilot_shape(tmp_path):
    loaded = load_config(write_config(tmp_path / "config.toml"))

    assert loaded.owner == OWNER
    assert loaded.repositories == (REPO,)
    assert loaded.required_checks == {REPO: ("build", "test")}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (EXAMPLE + "\nunknown = true\n", "unknown"),
        ('owner = "SumukhaK"\nrepositories = []\n[required_checks]\n', "repositories"),
        (EXAMPLE.replace(' = ["build", "test"]', " = []"), "required_checks"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile" = ["build", "test"]\n', ""), "required_checks"),
        (EXAMPLE + '\n[required_checks."SumukhaK/other"]\nbuild = ["build"]\n', "unknown"),
        (EXAMPLE.replace('["build", "test"]', '"build"'), "required_checks"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile"', '"not-a-repository"', 1), "repository"),
        ("not = [valid", "TOML"),
    ],
)
def test_load_config_rejects_invalid_settings(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path / "config.toml", text))


def test_missing_config_names_the_path_and_shows_an_example(tmp_path):
    path = tmp_path / "missing" / "config.toml"

    with pytest.raises(ConfigError) as caught:
        load_config(path)

    assert str(path) in str(caught.value)
    assert EXAMPLE in str(caught.value)


class FakeClock:
    def monotonic(self):
        return 0.0

    def wait(self, stop, seconds):
        return stop.wait(seconds)


class FakeGitHub:
    def __init__(self):
        self.pull = PullRequestSnapshot(
            REPO, 19, OWNER, REPO, SHA, True, False, datetime.now(timezone.utc)
        )
        self.detail_calls = []

    def list_open_pull_requests(self, repository):
        return [self.pull]

    def get_check_state(self, repository, number, head_sha, required_check_ids):
        return CheckState(
            head_sha,
            required_check_ids,
            tuple(
                CheckResult(name, str(index), SHA, CheckConclusion.success)
                for index, name in enumerate(required_check_ids, 1)
            ),
        )

    def get_pr_details(self, repository, number):
        self.detail_calls.append((repository, number))
        return SimpleNamespace(title="Setu-mobile pilot", is_open=True, is_merged=False)

    def next_task_issue(self, repository):
        return None


def test_composition_rejects_an_ambiguous_multi_repository_profile(tmp_path):
    config = config_module.load_config(
        write_config(
            tmp_path / "config.toml",
            EXAMPLE.replace(
                '["SumukhaK/Setu-mobile"]',
                '["SumukhaK/Setu-mobile", "SumukhaK/GitKeeper"]',
            ).replace(
                '"SumukhaK/Setu-mobile" = ["build", "test"]',
                '"SumukhaK/Setu-mobile" = ["build", "test"]\n'
                '"SumukhaK/GitKeeper" = ["Python checks"]',
            ),
        )
    )

    with pytest.raises(ConfigError, match="one repository"):
        compose(config, templates={"review": "r", "changes": "c", "task": "t"})


def test_composition_polls_once_and_exposes_live_reviews(tmp_path):
    github = FakeGitHub()
    store = RelayStore(tmp_path / "relay.sqlite3")
    config = config_module.load_config(write_config(tmp_path / "config.toml"))
    templates = {"review": "review", "changes": "changes", "task": "task"}
    composition = None
    try:
        composition = compose(
            config, github=github, store=store, clock=FakeClock(), templates=templates
        )

        assert isinstance(composition.github, FakeGitHub)
        assert isinstance(composition.poller, RelayPoller)
        assert isinstance(composition.reviews, ReviewsViewModel)
        assert store.get(REPO, 19).phase is Phase.review_needed
        assert composition.reviews.refresh()
        assert composition.reviews.items[0]["title"] == "Setu-mobile pilot"
    finally:
        if composition is not None:
            composition.close()
        store.close()


def test_composition_daemon_uses_the_default_clock_adapter(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(args.exc_value))
    store = RelayStore(tmp_path / "relay.sqlite3")
    config = config_module.load_config(write_config(tmp_path / "config.toml"))
    composition = compose(
        config,
        github=FakeGitHub(),
        store=store,
        templates={"review": "review", "changes": "changes", "task": "task"},
    )
    try:
        composition.start()
        thread = composition._thread
        thread.join(0.25)

        assert errors == []
        assert thread.is_alive()
    finally:
        composition.close()
        store.close()

    assert not thread.is_alive()


def content(text):
    return {
        "type": "file",
        "encoding": "base64",
        "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
    }


class ContentsGitHub:
    _api_url = API

    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def _get(self, url, *, not_found_is_missing=False):
        self.calls.append((url, not_found_is_missing))
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        return response, {}


def test_prompt_templates_use_default_branch_sha_and_fall_back_per_file():
    github = ContentsGitHub(
        [
            {"default_branch": "main"},
            {"object": {"type": "commit", "sha": SHA}},
            content("remote review"),
            PullRequestNotFound(),
            content("remote task"),
        ]
    )
    fallback = {"review": "fallback review", "changes": "fallback changes", "task": "fallback task"}

    templates = load_templates(github, [REPO], fallback=fallback)

    assert templates == {
        "review": "remote review",
        "changes": "fallback changes",
        "task": "remote task",
    }
    assert github.calls[2] == (
        f"{API}/repos/{REPO}/contents/prompts/review.md?ref={SHA}",
        True,
    )
    assert github.calls[3][1] is True
    assert github.calls[4][0].endswith(f"prompts/task.md?ref={SHA}")


def test_malformed_remote_prompt_falls_back_instead_of_trusting_it():
    github = ContentsGitHub(
        [
            {"default_branch": "main"},
            {"object": {"type": "commit", "sha": SHA}},
            {"encoding": "base64", "content": "not base64!"},
            PullRequestNotFound(),
            PullRequestNotFound(),
        ]
    )

    templates = load_templates(
        github, [REPO], fallback={"review": "safe", "changes": "safe", "task": "safe"}
    )

    assert templates == {"review": "safe", "changes": "safe", "task": "safe"}


def test_bundled_prompt_copies_are_available():
    from gitkeeper.__main__ import bundled_templates

    templates = bundled_templates()

    assert set(templates) == {"review", "changes", "task"}
    assert "<REVIEW PACKET>" in templates["review"]
    assert "<WORKER PROMPT from the reviewer's verdict block>" in templates["changes"]
    assert "<ISSUE_BODY" in templates["task"]


def test_module_execution_calls_main_and_returns_its_exit_code(tmp_path):
    environment = dict(os.environ)
    environment["LOCALAPPDATA"] = str(tmp_path / "local")
    environment["HOME"] = str(tmp_path / "home")

    result = subprocess.run(
        [sys.executable, "-m", "gitkeeper"],
        cwd=Path(__file__).parents[2],
        env=environment,
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert result.returncode == 2
    assert "GitKeeper could not start" in result.stderr
    assert "config.toml" in result.stderr


def test_entry_point_stops_the_daemon_and_closes_the_store(monkeypatch):
    import gitkeeper.__main__ as entrypoint

    started, exited, closed = threading.Event(), threading.Event(), threading.Event()
    stop = threading.Event()

    class FakePoller:
        def run_until(self, stop_event):
            started.set()
            stop_event.wait(2)
            exited.set()

    class FakeStore:
        def close(self):
            closed.set()

    composition = SimpleNamespace(
        poller=FakePoller(),
        store=FakeStore(),
        reviews=object(),
        start=lambda: None,
        close=lambda: None,
    )

    threads = []

    def start():
        thread = threading.Thread(target=composition.poller.run_until, args=(stop,), daemon=True)
        thread.start()
        threads.append(thread)

    composition.start = start

    def close():
        stop.set()
        threads[0].join()
        composition.store.close()

    composition.close = close
    monkeypatch.setattr(entrypoint, "load_config", lambda: object())
    monkeypatch.setattr(entrypoint, "compose", lambda config: composition)

    def fake_app_main(
        queue_service,
        argv=None,
        config_publisher=None,
        telemetry_service=None,
        reviews_view_model=None,
    ):
        assert started.wait(1)
        assert reviews_view_model is composition.reviews
        return 17

    monkeypatch.setattr(ui_app, "main", fake_app_main)

    assert main([]) == 17
    assert exited.is_set()
    assert closed.is_set()


def test_app_exposes_reviews_without_a_legacy_queue_service(monkeypatch):
    properties = {}
    reviews = object()

    class Context:
        def setContextProperty(self, name, value):
            properties[name] = value

    class Engine:
        def rootContext(self):
            return Context()

        def load(self, url):
            return None

        def rootObjects(self):
            return [object()]

    application = SimpleNamespace(exec=lambda: 23)
    monkeypatch.setattr(ui_app.QQuickStyle, "setStyle", lambda style: None)
    monkeypatch.setattr(ui_app, "QGuiApplication", lambda argv: application)
    monkeypatch.setattr(ui_app, "QQmlApplicationEngine", Engine)
    monkeypatch.setattr(ui_app, "create_viewmodels", lambda service: (None, None))
    monkeypatch.setattr(ui_app, "SettingsViewModel", lambda *args, **kwargs: object())
    monkeypatch.setattr(ui_app, "TelemetryViewModel", lambda *args, **kwargs: object())
    monkeypatch.setattr(ui_app, "CommandApprovalViewModel", lambda: object())

    assert ui_app.main(None, argv=[], reviews_view_model=reviews) == 23
    assert properties["appReviewsViewModel"] is reviews
