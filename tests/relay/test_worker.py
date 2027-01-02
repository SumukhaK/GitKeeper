import json
import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.engine import Run
from gitkeeper.relay.opencode import RunResult
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.worker import run_worker
from tests.relay.argv_engine import ArgvEngine, OtherEngine

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
MODEL = "opencode-go/glm-5.3"


class Runner:
    def __init__(self):
        self.kwargs = []

    def __call__(self, argv, **kwargs):
        self.kwargs.append(kwargs)
        return RunResult("done", "none", "")


def work(tmp_path, environment, notes, **options):
    runner = Runner()
    store = RelayStore(tmp_path / "relay.db")
    result = run_worker(
        store,
        "o/r",
        7,
        [MODEL],
        "do it",
        tmp_path,
        ArgvEngine(runner),
        AutopilotConfig(),
        NOW,
        notes.append,
        environment=environment,
        **options,
    )
    return result, runner


def test_the_worker_runs_with_the_worker_environment(tmp_path):
    notes = []
    env = {"GH_TOKEN": "github_pat_worker"}
    (model, _, _), runner = work(tmp_path, lambda: env, notes)
    assert model == MODEL
    assert runner.kwargs[0]["env"]["GH_TOKEN"] == "github_pat_worker"
    assert env == {"GH_TOKEN": "github_pat_worker"}
    assert not any("own GitHub login" in note for note in notes)


def test_the_worker_environment_reaches_the_run_request(tmp_path):
    requests = []

    class CapturingEngine:
        name, label, extra_limit_patterns = "capture", "Capture", ()

        def run(self, request, on_step=None):
            requests.append(request)
            return RunResult("done", "none", "")

    store = RelayStore(tmp_path / "relay.db")
    run_worker(
        store,
        "o/r",
        7,
        [MODEL],
        "do it",
        tmp_path,
        CapturingEngine(),
        AutopilotConfig(),
        NOW,
        lambda _: None,
        environment=lambda: {"GH_TOKEN": "github_pat_worker"},
    )

    assert requests[0].env == {"GH_TOKEN": "github_pat_worker", "PIP_REQUIRE_VIRTUALENV": "1"}
    assert requests[0].read_only is False


def test_a_read_only_run_with_the_worker_token_is_refused_before_anything_starts(tmp_path):
    with pytest.raises(ValueError, match="read-only"):
        Run(MODEL, "do it", tmp_path, read_only=True, env={"GH_TOKEN": "github_pat_worker"})

    assert Run(MODEL, "do it", tmp_path, read_only=True, env={"PATH": "x"}).env == {"PATH": "x"}
    assert Run(MODEL, "do it", tmp_path, env={"GH_TOKEN": "github_pat_worker"}).read_only is False


def test_without_a_worker_token_the_log_says_workers_use_the_owner_login(tmp_path):
    notes = []
    (model, _, _), runner = work(tmp_path, lambda: None, notes)
    assert model == MODEL
    assert any("own GitHub login" in note for note in notes)


@pytest.mark.parametrize("env", [None, {"GH_TOKEN": "github_pat_worker", "PATH": "x"}])
def test_pip_refuses_to_install_into_the_owners_python(tmp_path, monkeypatch, env):
    monkeypatch.setenv("PATH", "x")
    monkeypatch.delenv("PIP_REQUIRE_VIRTUALENV", raising=False)
    _, runner = work(tmp_path, lambda: env, [])
    assert runner.kwargs[0]["env"]["PIP_REQUIRE_VIRTUALENV"] == "1"
    assert runner.kwargs[0]["env"]["PATH"] == "x"
    assert "PIP_REQUIRE_VIRTUALENV" not in os.environ


def test_the_workers_python_imports_the_code_in_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)
    source = tmp_path / "src"
    source.mkdir()
    _, runner = work(tmp_path, lambda: None, [])
    assert runner.kwargs[0]["env"]["PYTHONPATH"] == str(source)

    monkeypatch.setenv("PYTHONPATH", "owner")
    _, runner = work(tmp_path, lambda: None, [])
    assert runner.kwargs[0]["env"]["PYTHONPATH"] == os.pathsep.join((str(source), "owner"))


def test_a_folder_without_src_keeps_the_python_path(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)
    _, runner = work(tmp_path, lambda: None, [])
    assert "PYTHONPATH" not in runner.kwargs[0]["env"]


def test_a_limit_is_returned_as_the_failure_naming_the_model(tmp_path):
    message = "Free usage limit reached (monthly, resets in 3d)"
    store = RelayStore(tmp_path / "relay.db")
    try:

        def runner(argv, **kwargs):
            return RunResult("", "limit", message)

        model, output, failure = run_worker(
            store,
            "o/r",
            7,
            [MODEL],
            "do it",
            tmp_path,
            ArgvEngine(runner),
            AutopilotConfig(),
            NOW,
            lambda _: None,
            environment=lambda: {"GH_TOKEN": "github_pat_worker"},
        )
    finally:
        store.close()
    assert (model, output) == (None, "")
    assert failure == f"glm-5.3: {message}"


def test_a_missing_model_rests_and_the_next_one_is_tried(tmp_path):
    results = [RunResult("", "limit", "Model not found: go/gone."), RunResult("done", "none", "")]
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        model, output, _failure = run_worker(
            store, "o/r", 7, ["go/gone", MODEL], "do it", tmp_path,
            ArgvEngine(lambda argv, **kwargs: results.pop(0)),
            AutopilotConfig(), NOW, lambda _: None,
            environment=lambda: {"GH_TOKEN": "github_pat_worker"},
        )  # fmt: skip
        assert (model, output) == (MODEL, "done")
        assert list(store.resting_models(NOW)) == ["go/gone"]


def test_a_limit_never_reads_its_message_or_reset_from_the_models_own_text(tmp_path):
    text = "It parses messages such as 'resets in 3d'."
    autopilot = AutopilotConfig()
    store = RelayStore(tmp_path / "relay.db")
    try:
        model, output, failure = run_worker(
            store,
            "o/r",
            7,
            [MODEL],
            "do it",
            tmp_path,
            ArgvEngine(lambda argv, **kwargs: RunResult(text, "limit", "")),
            autopilot,
            NOW,
            lambda _: None,
            environment=lambda: {"GH_TOKEN": "github_pat_worker"},
        )
        resting = store.resting_models(NOW)
    finally:
        store.close()
    assert (model, output) == (None, "")
    assert failure == "glm-5.3: limit"
    assert resting == {MODEL: NOW + timedelta(minutes=autopilot.retry_after_minutes)}


def test_a_limit_hit_mid_run_rests_and_records_usage_from_the_end_time(tmp_path):
    end = NOW + timedelta(minutes=8)
    current = [NOW]
    store = RelayStore(tmp_path / "relay.db")

    def runner(argv, **kwargs):
        current[0] = end
        return RunResult("", "limit", "429 rate limit")

    try:
        model, _, failure = run_worker(
            store,
            "o/r",
            7,
            [MODEL],
            "do it",
            tmp_path,
            ArgvEngine(runner),
            AutopilotConfig(),
            NOW,
            lambda _: None,
            clock=lambda: current[0],
            environment=lambda: {"GH_TOKEN": "github_pat_worker"},
        )
        assert model is None and failure == "glm-5.3: 429 rate limit"
        assert store.resting_models(end) == {MODEL: end + timedelta(minutes=60)}
        assert store.resting_models(NOW) == {MODEL: end + timedelta(minutes=60)}
        db = sqlite3.connect(store.path)
        try:
            rows = db.execute("SELECT at, outcome FROM run_usage").fetchall()
        finally:
            db.close()
        assert rows == [(end.isoformat(), "limit")]
    finally:
        store.close()


@pytest.mark.parametrize(
    ("first", "earlier"),
    [
        ((), ""),
        ((RunResult("", "other", "timeout"),), "glm-5.3: timeout"),
        ((RunResult("", "limit", "429 rate limit"),), "glm-5.3: 429 rate limit"),
    ],
    ids=["alone", "after-a-timeout", "after-a-limit"],
)
def test_an_interrupted_run_starts_no_other_model_and_keeps_the_earlier_failure(
    tmp_path, first, earlier
):
    models = [MODEL, "opencode-go/kimi-k3.1", "opencode-go/minimax-m3"]
    results = [*first, RunResult("", "interrupted", "")]
    store = RelayStore(tmp_path / "relay.db")
    try:
        outcome = run_worker(
            store,
            "o/r",
            7,
            models,
            "do it",
            tmp_path,
            ArgvEngine(lambda argv, **kwargs: results.pop(0)),
            AutopilotConfig(),
            NOW,
            lambda _: None,
            environment=lambda: None,
        )
        resting = store.resting_models(NOW)
    finally:
        store.close()
    assert outcome == (None, earlier, "interrupted")
    assert results == []
    assert models[len(first)] not in resting


def test_a_pause_between_models_keeps_the_earlier_failure(tmp_path):
    paused = iter([False, True])
    store = RelayStore(tmp_path / "relay.db")
    try:
        outcome = run_worker(
            store,
            "o/r",
            7,
            [MODEL, "opencode-go/kimi-k3.1"],
            "do it",
            tmp_path,
            ArgvEngine(lambda argv, **kwargs: RunResult("", "other", "timeout")),
            AutopilotConfig(),
            NOW,
            lambda _: None,
            environment=lambda: None,
            paused=lambda: next(paused),
        )
    finally:
        store.close()
    assert outcome == (None, "glm-5.3: timeout", "paused")


@pytest.mark.parametrize("kind", ["fix", "build"])
def test_a_fix_and_a_build_are_saved_and_linked_to_their_usage(tmp_path, kind):
    start, end = NOW, NOW + timedelta(seconds=90)
    times = iter([start, end])
    work(tmp_path, lambda: {}, [], kind=kind, clock=lambda: next(times))

    with sqlite3.connect(tmp_path / "relay.db") as db:
        (run_id,) = db.execute("SELECT run_id FROM run_usage").fetchone()
    folder = tmp_path / "runs" / run_id
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert (meta["kind"], meta["number"], meta["model"]) == (kind, 7, MODEL)
    assert meta["seconds"] == 90
    assert "do it" not in meta["argv"]
    assert (folder / "reply.md").read_text(encoding="utf-8") == "done"


def index_with(monkeypatch, outcome, cgrep="cgrep.exe"):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs["cwd"]))
        if isinstance(outcome, Exception):
            raise outcome
        return subprocess.CompletedProcess(argv, outcome, "", "disk full")

    monkeypatch.setattr("gitkeeper.relay.worker.which", lambda name: cgrep)
    monkeypatch.setattr("gitkeeper.relay.worker.process.run", run)
    return calls


def test_the_folder_is_indexed_for_cgrep_before_the_worker_starts(tmp_path, monkeypatch):
    calls = index_with(monkeypatch, 0)
    notes = []
    (model, _, _), _ = work(tmp_path, lambda: {}, notes)
    assert calls == [(["cgrep.exe", "index", "--force"], tmp_path)]
    assert model == MODEL
    assert not any("cgrep" in note for note in notes)


def test_without_cgrep_nothing_is_indexed(tmp_path, monkeypatch):
    calls = index_with(monkeypatch, 0, cgrep=None)
    (model, _, _), _ = work(tmp_path, lambda: {}, [])
    assert (calls, model) == ([], MODEL)


@pytest.mark.parametrize(
    "outcome", [1, OSError("blocked"), subprocess.TimeoutExpired("cgrep", 120)]
)
def test_a_failed_index_is_logged_and_the_worker_still_runs(tmp_path, monkeypatch, outcome):
    index_with(monkeypatch, outcome)
    notes = []
    (model, _, _), _ = work(tmp_path, lambda: {}, notes)
    assert model == MODEL
    assert any("cgrep could not index" in note for note in notes)


SARVAM = "sarvam-code:sarvam-105b"


def test_a_limit_on_the_first_engine_falls_back_to_the_next_entrys_engine(tmp_path, monkeypatch):
    sarvam = OtherEngine(RunResult("", "limit", "credits are used up")).register(monkeypatch)
    runner, notes = Runner(), []
    autopilot = AutopilotConfig()

    with closing(RelayStore(tmp_path / "relay.db")) as store:
        outcome = run_worker(
            store,
            "o/r",
            7,
            [SARVAM, MODEL],
            "do it",
            tmp_path,
            ArgvEngine(runner),
            autopilot,
            NOW,
            notes.append,
            environment=lambda: {},
        )
        resting = list(store.resting_models(NOW))
        last = store.last_model("o/r", 7)

    assert outcome == (MODEL, "done", "")
    assert [request.model for request in sarvam.requests] == ["sarvam-105b"]
    assert (resting, last) == ([SARVAM], MODEL)
    assert notes[-3:] == [
        "#7: fixing with sarvam-105b (Sarvam Code)",
        "#7: sarvam-105b (Sarvam Code) is at its limit or can't be used",
        "#7: fixing with glm-5.3",
    ]
    assert sarvam.requests[0].limit_patterns == (*autopilot.limit_patterns, "credits are used up")
    assert runner.kwargs[0]["limit_patterns"] == autopilot.limit_patterns


def test_the_entry_that_finished_is_remembered_with_its_engine(tmp_path, monkeypatch):
    OtherEngine(RunResult("done", "none", "")).register(monkeypatch)
    with closing(RelayStore(tmp_path / "relay.db")) as store:
        store.rest_model(MODEL, NOW + timedelta(hours=1))
        model, _, _ = run_worker(
            store,
            "o/r",
            7,
            [MODEL, SARVAM],
            "do it",
            tmp_path,
            ArgvEngine(Runner()),
            AutopilotConfig(),
            NOW,
            lambda _: None,
            environment=lambda: {},
        )
        assert model == store.last_model("o/r", 7) == SARVAM


@pytest.mark.parametrize(
    ("result", "line"),
    [
        (RunResult("", "other", "timeout"), "#7: glm-5.3 ran out of time after 30 min"),
        (RunResult("", "limit", "quota"), "#7: glm-5.3 is at its limit or can't be used"),
        (RunResult("the reply", "other", "crash"), "#7: glm-5.3 ended without a result"),
    ],
)
def test_the_log_says_why_the_next_model_takes_over(tmp_path, result, line):
    results, notes = [result, RunResult("done", "none", "")], []
    run_worker(
        RelayStore(tmp_path / "relay.db"),
        "o/r",
        7,
        [MODEL, "opencode-go/hy4"],
        "do it",
        tmp_path,
        ArgvEngine(lambda argv, **kwargs: results.pop(0)),
        AutopilotConfig(),
        NOW,
        notes.append,
        environment=lambda: {"GH_TOKEN": "x"},
    )
    assert notes[-3:] == ["#7: fixing with glm-5.3", line, "#7: fixing with hy4"]
