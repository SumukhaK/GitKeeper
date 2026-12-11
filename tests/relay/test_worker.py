from datetime import datetime, timezone

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.worker import run_worker

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
MODEL = "opencode-go/glm-5.3"


class Runner:
    def __init__(self):
        self.kwargs = []

    def __call__(self, argv, **kwargs):
        self.kwargs.append(kwargs)
        return RunResult("done", "none", "")


def work(tmp_path, environment, notes):
    runner = Runner()
    store = RelayStore(tmp_path / "relay.db")
    result = run_worker(
        store,
        "o/r",
        7,
        [MODEL],
        "do it",
        tmp_path,
        runner,
        AutopilotConfig(),
        NOW,
        notes.append,
        environment=environment,
    )
    return result, runner


def test_the_worker_runs_with_the_worker_environment(tmp_path):
    notes = []
    env = {"GH_TOKEN": "github_pat_worker"}
    (model, _, _), runner = work(tmp_path, lambda: env, notes)
    assert model == MODEL
    assert runner.kwargs[0]["env"] is env
    assert not any("own GitHub login" in note for note in notes)


def test_without_a_worker_token_the_log_says_workers_use_the_owner_login(tmp_path):
    notes = []
    (model, _, _), runner = work(tmp_path, lambda: None, notes)
    assert model == MODEL
    assert "env" not in runner.kwargs[0]
    assert any("own GitHub login" in note for note in notes)
