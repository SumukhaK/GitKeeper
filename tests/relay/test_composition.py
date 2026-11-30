import base64
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from gitkeeper.__main__ import bundled_templates, compose, load_templates, main
from gitkeeper.queue.errors import PullRequestNotFound
from gitkeeper.queue.models import CheckConclusion, CheckResult, CheckState, PullRequestSnapshot
from gitkeeper.relay.config import (
    EXAMPLE,
    Config,
    ConfigError,
    data_dir,
    load_config,
    store_path,
)
from gitkeeper.relay.state import Phase
from gitkeeper.relay.store import RelayStore
from gitkeeper.ui import app as ui_app
from gitkeeper.ui.viewmodels.reviews import ReviewsViewModel

REPO = "SumukhaK/Setu-mobile"
OWNER = "SumukhaK"
SHA = "a" * 40
API = "https://api.github.com"


def write_config(path, text=EXAMPLE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def relay(tmp_path):
    store = RelayStore(tmp_path / "relay.sqlite3")
    yield load_config(write_config(tmp_path / "config.toml")), store
    store.close()


def test_data_paths_follow_the_platform(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert data_dir(windows=True) == tmp_path / "local" / "GitKeeper"
    assert data_dir(windows=False) == tmp_path / "home" / ".gitkeeper"
    assert store_path(windows=False) == tmp_path / "home" / ".gitkeeper" / "relay.sqlite3"


def test_load_config_reads_the_pilot_shape(relay):
    config, _ = relay
    assert config.owner == OWNER
    assert config.repositories == (REPO,)
    assert config.required_checks == {REPO: ("build", "test")}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (EXAMPLE.replace("\n[required_checks]", "\nunknown = true\n[required_checks]"), "unknown"),
        ('owner = "SumukhaK"\nrepositories = []\n[required_checks]\n', "repositories"),
        (EXAMPLE.replace(' = ["build", "test"]', " = []"), "required_checks"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile" = ["build", "test"]\n', ""), "required_checks"),
        (EXAMPLE + '\n[required_checks."SumukhaK/other"]\nbuild = ["build"]\n', "required_checks"),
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


def github_client():
    client = Mock(_api_url=API)
    client._get.side_effect = [
        ({"default_branch": "main"}, {}),
        ({"object": {"type": "commit", "sha": SHA}}, {}),
        *((content("prompt"), {}) for _ in range(3)),
    ]
    pull = PullRequestSnapshot(REPO, 19, OWNER, REPO, SHA, True, False, datetime.now(timezone.utc))
    client.list_open_pull_requests.return_value = [pull]
    client.get_check_state.side_effect = lambda repo, number, sha, required: CheckState(
        sha,
        required,
        tuple(
            CheckResult(name, str(index), SHA, CheckConclusion.success)
            for index, name in enumerate(required, 1)
        ),
    )
    client.get_pr_details.return_value = Mock(
        title="Setu-mobile pilot", is_open=True, is_merged=False
    )
    client.next_task_issue.return_value = None
    return client


def test_composition_rejects_an_ambiguous_multi_repository_profile():
    config = Config(
        OWNER,
        (REPO, "SumukhaK/GitKeeper"),
        {REPO: ("build",), "SumukhaK/GitKeeper": ("test",)},
    )
    with pytest.raises(ConfigError, match="one repository"):
        compose(config)


def test_composition_polls_once_and_exposes_live_reviews(relay):
    config, store = relay
    github = github_client()
    with closing(
        compose(
            config,
            github=github,
            store=store,
            clock=Mock(monotonic=lambda: 0.0, wait=threading.Event.wait),
        )
    ) as app:
        assert app.github is github
        assert isinstance(app.reviews, ReviewsViewModel)
        assert store.get(REPO, 19).phase is Phase.review_needed
        assert app.reviews.refresh()
        assert app.reviews.items[0]["title"] == "Setu-mobile pilot"


def test_composition_daemon_uses_the_default_clock_adapter(relay, monkeypatch):
    config, store = relay
    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(args.exc_value))
    with closing(compose(config, github=github_client(), store=store)) as app:
        app.start()
        thread = app._thread
        thread.join(0.25)
        assert errors == []
        assert thread.is_alive()
    assert not thread.is_alive()


def content(text):
    encoded = base64.b64encode(text.encode()).decode()
    return {"type": "file", "encoding": "base64", "content": encoded}


def contents(*responses):
    github = Mock(_api_url=API)
    github._get.side_effect = [(response, {}) for response in responses]
    return github


def test_prompt_templates_use_default_branch_sha_and_fall_back_per_file():
    github = contents(
        {"default_branch": "main"},
        {"object": {"type": "commit", "sha": SHA}},
        content("remote review"),
        PullRequestNotFound(),
        content("remote task"),
    )
    templates = load_templates(github, [REPO])
    assert templates["review"] == "remote review"
    assert templates["changes"] == bundled_templates()["changes"]
    assert templates["task"] == "remote task"
    assert github._get.call_args_list[2].kwargs["not_found_is_missing"] is True
    assert github._get.call_args_list[3].kwargs["not_found_is_missing"] is True
    assert github._get.call_args_list[4].args[0].endswith(f"prompts/task.md?ref={SHA}")


@pytest.mark.parametrize(
    "payload", [{"encoding": "base64", "content": "not base64!"}, PullRequestNotFound()]
)
def test_malformed_remote_prompt_falls_back_instead_of_trusting_it(payload):
    github = contents(
        {"default_branch": "main"},
        {"object": {"type": "commit", "sha": SHA}},
        payload,
        payload,
        payload,
    )
    assert load_templates(github, [REPO]) == bundled_templates()


def test_bundled_prompt_copies_are_available():
    templates = bundled_templates()
    assert set(templates) == {"review", "changes", "task"}
    assert "<REVIEW PACKET>" in templates["review"]
    assert "<WORKER PROMPT from the reviewer's verdict block>" in templates["changes"]
    assert "<ISSUE_BODY" in templates["task"]


def test_entry_point_starts_composition_exposes_reviews_and_always_closes(monkeypatch):
    import gitkeeper.__main__ as entrypoint

    composition = Mock(reviews=object())
    app_main = Mock(return_value=17)
    monkeypatch.setattr(entrypoint, "load_config", Mock(return_value=object()))
    monkeypatch.setattr(entrypoint, "compose", Mock(return_value=composition))
    monkeypatch.setattr(ui_app, "main", app_main)

    assert main([]) == 17
    composition.start.assert_called_once_with()
    app_main.assert_called_once_with(None, argv=[], reviews_view_model=composition.reviews)
    composition.close.assert_called_once_with()


def test_app_exposes_reviews_without_a_legacy_queue_service(monkeypatch):
    reviews = object()
    engine = Mock()
    engine.rootObjects.return_value = [object()]
    application = Mock()
    application.exec.return_value = 23
    for name, value in {
        "QGuiApplication": application,
        "QQmlApplicationEngine": engine,
        "create_viewmodels": (None, None),
        "SettingsViewModel": object(),
        "TelemetryViewModel": object(),
        "CommandApprovalViewModel": object(),
    }.items():
        monkeypatch.setattr(ui_app, name, Mock(return_value=value))
    monkeypatch.setattr(ui_app.QQuickStyle, "setStyle", Mock())

    assert ui_app.main(None, argv=[], reviews_view_model=reviews) == 23
    context = engine.rootContext.return_value
    context.setContextProperty.assert_any_call("appReviewsViewModel", reviews)
