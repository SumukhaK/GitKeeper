import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from gitkeeper.relay import cli_engine, engines, sarvam_code
from gitkeeper.relay.engine import EngineStatus, Run, RunResult, RunUsage
from gitkeeper.relay.sarvam_code import SarvamCodeEngine
from tests.relay.test_cli_engine import completed, stub_process
from tests.relay.test_codex_events import USED_UP

RECORDINGS = Path(__file__).parent / "fixtures" / "sarvam-code"
SECRETS = {"GH_TOKEN", "GITHUB_TOKEN", "WSLENV"}
WSL = ["wsl.exe", "-d", "Ubuntu", "--cd", "/", "--exec"]
SHELL = ["bash", "-lc", 'exec "$@"', "bash"]
START = [*WSL, *SHELL, "systemd-run", "--user", "--scope", "--quiet"]
START += ["-p", "MemoryMax=600M", "-p", "MemorySwapMax=200M", "sarvam-code"]
OPTIONS = [
    'tools.allow=["finish_task"]',
    "tools.file_write=false",
    "tools.tool_search=false",
    "tools.analyse_image=false",
    "tools.view_image=false",
    "tools.web_search=false",
    "web.enabled=false",
    "shell.enabled=false",
    "agents.enabled=false",
    "workflows.enabled=false",
    "memories.enabled=false",
    "mcp.connector_tools=false",
    "rlm.enabled=false",
    "hooks.enabled=false",
    "tasks.enabled=false",
    "skills.tool=false",
]
FREE = """\
               total        used        free      shared  buff/cache   available
Mem:            3915        2807         310           3         1018         {}
Swap:           1024           0        1024
"""


def recorded(name):
    return (RECORDINGS / name).read_text(encoding="utf-8")


def free(megabytes=840):
    return completed(FREE.format(megabytes))


def review(**changes):
    values = dict(model="glm-5.3", message="Review it.", directory=Path("C:/Temp/x"))
    return Run(**{**values, "read_only": True, **changes})


def build(worktree, **changes):
    values = dict(model="kimi-k3.1-pro", message="Fix it.", directory=worktree)
    return Run(**{**values, **changes})


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True)


def head(worktree):
    return _git("-C", str(worktree), "rev-parse", "HEAD").stdout


def porcelain(worktree):
    return _git("-C", str(worktree), "status", "--porcelain").stdout


def writes(name, text="built\n", output="success.jsonl"):
    def model(clone, argv, kwargs):
        (Path(clone) / name).write_text(text, encoding="utf-8")
        return completed(recorded(output))

    return model


def _scratch_worktree(tmp_path):
    main = tmp_path / "main"
    main.mkdir()
    _git("init", "-q", str(main))
    (main / "calc.py").write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
    _git("-C", str(main), "add", "calc.py")
    owner = ("-C", str(main), "-c", "user.name=T", "-c", "user.email=t@e")
    _git(*owner, "commit", "-q", "-m", "first")
    worktree = tmp_path / "owner__repo__build"
    _git("-C", str(main), "worktree", "add", "-q", "-B", "feature/x", str(worktree))
    return worktree


class LocalWSL:
    """Stand-in for WSL and Sarvam Code that runs the git commands on a scratch repo."""

    def __init__(self, tmp_path, monkeypatch):
        self.home = tmp_path / "home"
        self.worktree = _scratch_worktree(tmp_path)
        self.calls = []
        self.model = writes("new.txt")
        monkeypatch.setattr(cli_engine, "run_process", self)
        monkeypatch.setattr(sarvam_code, "_wsl_path", lambda path: Path(path).as_posix())

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append((argv, kwargs))
        if argv == [*WSL, "free", "-m"]:
            return free(1300)
        return self._wsl(argv, kwargs) if argv[0] == "wsl.exe" else self._run(argv, kwargs)

    def _run(self, argv, kwargs):
        env = {**os.environ, **(kwargs.get("env") or {})}
        return subprocess.run(argv, capture_output=True, text=True, env=env)

    def _wsl(self, argv, kwargs):
        rem = argv[len(WSL) :]
        if rem == ["bash", "-lc", 'printf %s "$HOME"']:
            return completed(self.home.as_posix())
        if rem[:2] == ["mkdir", "-p"]:
            Path(rem[2]).mkdir(parents=True, exist_ok=True)
            return completed()
        if rem[:3] == ["bash", "-lc", 'test -d "$1"']:
            return completed("", "", 0 if Path(rem[4]).is_dir() else 1)
        if rem[:2] == ["bash", "-lc"] and rem[2].startswith("printf"):
            exclude = Path(rem[4], ".git", "info", "exclude")
            exclude.write_text(".venv/\n.cache/\n", encoding="utf-8")
            return completed()
        if "--version" in rem:
            return completed("cli 0.69.1")
        if "sarvam-code" in rem and "exec" in rem:
            return self.model(rem[rem.index("-C") + 1], argv, kwargs)
        if rem and rem[0] == "git":
            return self._run(rem, kwargs)
        raise AssertionError(rem)


def test_the_exact_command_of_a_review(monkeypatch):
    calls = stub_process(monkeypatch, free(), completed(recorded("success.jsonl")))
    result = SarvamCodeEngine().run(review())
    argv = [*START, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules"]
    argv += ["--skip-git-repo-check", "-s", "read-only", "--permission-mode", "ask"]
    argv += ["-C", "/mnt/c/Temp/x", "-m", "glm-5.3"]
    for option in OPTIONS:
        argv += ["-c", option]
    assert [call[0] for call in calls] == [[*WSL, "free", "-m"], [*argv, "-"]]
    assert calls[0][1]["cut"] is calls[1][1]["cut"] is not None
    assert result.text.endswith("VERDICT: CHANGES_REQUESTED")


def test_a_review_is_read_only_and_sarvam_code_can_build():
    assert SarvamCodeEngine().review_only is False
    argv = SarvamCodeEngine().argv(review())
    assert argv[argv.index("-s") + 1] == "read-only"
    assert {"tools.file_write=false", "shell.enabled=false", OPTIONS[0]} <= set(argv)
    assert not any(word in " ".join(argv) for word in ("dangerously", "yolo", "bypass", "cloud"))
    events = map(json.loads, recorded("denied_write.jsonl").splitlines())
    ended = [event["item"] for event in events if event["type"] == "item.completed"]
    assert [
        (item["type"], item["status"])
        for item in ended
        if item["type"] in ("file_change", "command_execution")
    ] == [("file_change", "failed")] * 2 + [("command_execution", "declined")]


def test_how_to_install_opens_the_steps_in_the_readme():
    page, _, section = SarvamCodeEngine.install_url.partition("#")
    readme = Path(__file__).parents[2].joinpath("README.md").read_text(encoding="utf-8")
    assert page == "https://github.com/SumukhaK/GitKeeper"
    heading = "### Path B: another engine, Sarvam Code\n"
    assert heading in readme
    assert section == re.sub(r"[:,\n#]", "", heading).strip().lower().replace(" ", "-")


def test_the_prompt_holds_the_message_and_the_packet(monkeypatch, tmp_path):
    packet = tmp_path / "packet.md"
    packet.write_text("Packet \u201cone\u201d", encoding="utf-8")
    calls = stub_process(monkeypatch, free(), completed(recorded("success.jsonl")))
    SarvamCodeEngine().run(review(files=(str(packet),)))
    assert calls[1][1]["input"] == "Review it.\n\nPacket \u201cone\u201d"


@pytest.mark.parametrize("env", [None, {"PATH": "p", "WSLENV": "GH_TOKEN"}])
def test_no_process_gets_the_github_token(monkeypatch, env):
    monkeypatch.setenv("PATH", "p")
    monkeypatch.setenv("GH_TOKEN", "t")
    monkeypatch.setenv("WSLENV", "GH_TOKEN")
    calls = stub_process(monkeypatch, free(), completed(), completed("cli 0.69.1"))
    SarvamCodeEngine().run(review(env=env))
    assert len(calls) == 3  # The memory, the review and, as it said nothing, the version.
    for _, options in calls:
        assert options["env"]["PATH"] == "p"
        assert not {"GH_TOKEN", "WSLENV"} & set(options["env"])


def test_a_build_runs_in_the_ubuntu_clone_and_fast_forwards_the_worktree(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    engine = SarvamCodeEngine()
    tokens = {"GH_TOKEN": "t", "GITHUB_TOKEN": "u", "WSLENV": "GH_TOKEN"}
    result = engine.run(build(runner.worktree, env=tokens))
    assert result.error_kind == "none"
    assert all(not SECRETS & set(o["env"]) for _, o in runner.calls)
    clone = runner.home / ".cache" / "gitkeeper" / runner.worktree.name
    assert not clone.is_relative_to(runner.worktree)
    assert (clone / "new.txt").read_text(encoding="utf-8") == "built\n"
    assert _git("-C", str(runner.worktree), "show", "HEAD:new.txt").stdout == "built\n"
    branch = _git("-C", str(runner.worktree), "branch", "--show-current").stdout.strip()
    assert branch == "feature/x"

    argv, options = next(
        (argv, kwargs) for argv, kwargs in runner.calls if "sarvam-code" in argv and "exec" in argv
    )
    assert argv[argv.index("-p") + 1] == "MemoryMax=1200M"
    assert argv[argv.index("-C") + 1] == clone.as_posix()
    assert argv[argv.index("-s") + 1] == "workspace-write"
    assert argv[argv.index("--permission-mode") + 1] == "ask"
    assert {"sandbox_workspace_write.network_access=true", "tools.web_search=false"} <= set(argv)
    assert {"web.enabled=false", "agents.enabled=false", "workflows.enabled=false"} <= set(argv)
    assert {"memories.enabled=false", "mcp.connector_tools=false", "rlm.enabled=false"} <= set(argv)
    assert {"hooks.enabled=false", "tasks.enabled=false", "skills.tool=false"} <= set(argv)
    assert not {"tools.file_write=false", "shell.enabled=false"} & set(argv)
    message = options["input"]
    assert message.startswith("Fix it.") and ".venv" in message
    assert all(w in message for w in ("`.git`", "read-only", "Do not commit or push", "GitKeeper"))
    (clone / ".venv").mkdir()
    (clone / ".venv" / "marker").write_text("keep", encoding="utf-8")
    runner.model = writes("second.txt", "again\n")
    result = engine.run(build(runner.worktree))
    assert result.error_kind == "none"
    assert (clone / ".venv" / "marker").read_text(encoding="utf-8") == "keep"
    assert _git("-C", str(runner.worktree), "show", "HEAD:second.txt").stdout == "again\n"
    assert _git("-C", str(runner.worktree), "ls-files", ".venv").stdout == ""


def test_a_build_commits_when_the_repository_ignores_venv(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    (runner.worktree / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    _git("-C", str(runner.worktree), "add", ".gitignore")
    owner = ("-C", str(runner.worktree), "-c", "user.name=T", "-c", "user.email=t@e")
    _git(*owner, "commit", "-q", "-m", "ignore the environment")

    def model(clone, argv, kwargs):
        (Path(clone) / ".venv").mkdir()
        (Path(clone) / ".venv" / "marker").write_text("keep", encoding="utf-8")
        (Path(clone) / "new.txt").write_text("built\n", encoding="utf-8")
        return completed(recorded("success.jsonl"))

    runner.model = model
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == "none"
    assert _git("-C", str(runner.worktree), "show", "HEAD:new.txt").stdout == "built\n"
    branch = _git("-C", str(runner.worktree), "branch", "--show-current").stdout.strip()
    assert branch == "feature/x"


def test_a_build_without_gitignore_leaves_venv_and_cache_out(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)

    def model(clone, argv, kwargs):
        for name in (".venv", ".cache"):
            (Path(clone) / name).mkdir()
            (Path(clone) / name / "marker").write_text("keep", encoding="utf-8")
        (Path(clone) / "new.txt").write_text("built\n", encoding="utf-8")
        return completed(recorded("success.jsonl"))

    runner.model = model
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == "none"
    assert _git("-C", str(runner.worktree), "show", "HEAD:new.txt").stdout == "built\n"
    assert _git("-C", str(runner.worktree), "ls-files", ".venv", ".cache").stdout == ""
    assert porcelain(runner.worktree) == ""


def test_a_build_that_changes_nothing_makes_no_commit(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    runner.model = lambda clone, argv, kwargs: completed(recorded("success.jsonl"))
    before = head(runner.worktree)
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == "none"
    assert (head(runner.worktree), porcelain(runner.worktree)) == (before, "")


@pytest.mark.parametrize(
    ("mode", "kind"), [("failed", "other"), ("timed_out", "other"), ("stopped", "interrupted")]
)
def test_a_failed_timed_out_or_stopped_build_leaves_the_worktree_unchanged(
    tmp_path, monkeypatch, mode, kind
):
    runner = LocalWSL(tmp_path, monkeypatch)
    before = head(runner.worktree)

    def model(clone, argv, kwargs):
        (Path(clone) / "new.txt").write_text("half done\n", encoding="utf-8")
        if mode == "failed":
            return completed("", "boom", 1)
        if mode == "timed_out":
            raise subprocess.TimeoutExpired(argv, 900)
        kwargs["cut"].set()
        return completed(recorded("success.jsonl"))

    runner.model = model
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == kind
    assert (head(runner.worktree), porcelain(runner.worktree)) == (before, "")


def cut_short(argv):
    """What a run had printed when its time was over."""
    lines = recorded("success.jsonl").splitlines()
    printed = "\n".join(line for line in lines if "turn.completed" not in line)
    return subprocess.TimeoutExpired(argv, 900, printed, "a warning")


USED = RunUsage(13738, 98, 41, 10240, 0, None)


def test_a_timed_out_build_keeps_its_output_and_its_tokens(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    before = head(runner.worktree)

    def model(clone, argv, kwargs):
        (Path(clone) / "new.txt").write_text("half done\n", encoding="utf-8")
        raise cut_short(argv)

    runner.model = model
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result == RunResult("", "other", "timeout", USED)
    assert "session.usage" in result.stdout and result.stderr == "a warning" and result.argv
    assert (head(runner.worktree), porcelain(runner.worktree)) == (before, "")


def test_a_timed_out_review_keeps_its_output_and_its_tokens(monkeypatch):
    stub_process(monkeypatch, free(), cut_short(["wsl.exe"]))
    result = SarvamCodeEngine().run(review())
    assert result == RunResult("", "other", "timeout", USED)
    assert "session.usage" in result.stdout and result.argv


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (completed("", "fatal: no space left", 128), "fatal: no space left"),
        (subprocess.TimeoutExpired(["git"], 120), "timeout"),
        (OSError("wsl.exe is gone"), "wsl.exe is gone"),
    ],
)
def test_a_build_whose_commit_fails_keeps_its_output_and_its_tokens(
    tmp_path, monkeypatch, outcome, reason
):
    runner = LocalWSL(tmp_path, monkeypatch)
    before = head(runner.worktree)

    def fail_to_commit(argv, **kwargs):
        if "commit" not in argv:
            return runner(argv, **kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(cli_engine, "run_process", fail_to_commit)
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result == RunResult("", "other", reason, USED)
    assert result.stdout == recorded("success.jsonl") and "sarvam-code" in result.argv
    assert (head(runner.worktree), porcelain(runner.worktree)) == (before, "")


def test_closing_gitkeeper_during_the_commit_is_not_a_failed_build(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)

    def closing(argv, **kwargs):
        if "commit" in argv:
            raise InterruptedError("GitKeeper is closing")
        return runner(argv, **kwargs)

    monkeypatch.setattr(cli_engine, "run_process", closing)
    with pytest.raises(InterruptedError):
        SarvamCodeEngine().run(build(runner.worktree))


def test_a_dirty_worktree_stops_before_the_model_runs(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    (runner.worktree / "calc.py").write_text("dirty\n", encoding="utf-8")
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == "other" and "uncommitted" in result.raw_error.lower()
    assert (runner.worktree / "calc.py").read_text(encoding="utf-8") == "dirty\n"
    assert not any("sarvam-code" in argv and "exec" in argv for argv, _ in runner.calls)


def test_a_connector_call_is_not_committed(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    before = head(runner.worktree)
    runner.model = writes("new.txt", "not kept\n", "connector_call.jsonl")
    result = SarvamCodeEngine().run(build(runner.worktree))
    assert result.error_kind == "limit" and "connected server" in result.raw_error
    assert result.text == "" and result.usage.input > 0
    assert (head(runner.worktree), porcelain(runner.worktree)) == (before, "")
    assert not (runner.worktree / "new.txt").exists()


def test_a_build_needs_1200_mb_and_gives_a_limit_below_that(monkeypatch):
    calls = stub_process(monkeypatch, free(1199))
    result = SarvamCodeEngine().run(build(Path("C:/Temp/x")))
    assert (len(calls), result.text, result.error_kind) == (1, "", "limit")
    assert "1199 MB" in result.raw_error
    assert "1200 MB" in result.raw_error


@pytest.mark.parametrize(
    ("memory", "reason"),
    [
        (free(599), "599 MB"),
        (completed("no table"), "could not be read"),
        (completed(FREE.format(900), returncode=1), "could not be read"),
        (FileNotFoundError("wsl.exe"), "could not be read"),
    ],
)
def test_too_little_memory_gives_the_next_model_its_turn(monkeypatch, memory, reason):
    calls = stub_process(monkeypatch, memory)
    result = SarvamCodeEngine().run(review())
    assert (len(calls), result.text, result.error_kind) == (1, "", "limit")
    assert reason in result.raw_error


def test_closing_during_the_memory_check_is_not_a_usage_limit(monkeypatch):
    stub_process(monkeypatch, InterruptedError("GitKeeper is closing."))
    with pytest.raises(InterruptedError):
        SarvamCodeEngine().run(review())


@pytest.mark.parametrize(
    "output",
    [
        completed(recorded("connector_call.jsonl")),
        completed("", recorded("unknown_model.stderr.txt"), 1),
    ],
)
def test_the_recorded_failures_move_on_to_the_next_model(monkeypatch, output):
    engine = SarvamCodeEngine()
    stub_process(monkeypatch, free(600), output)
    result = engine.run(review(limit_patterns=engine.extra_limit_patterns))
    assert (result.text, result.error_kind) == ("", "limit")


def used_up():
    event = {"type": "error", "message": USED_UP}
    return completed(json.dumps(event, ensure_ascii=False), returncode=1)


def test_a_used_up_budget_is_a_limit_for_a_review(monkeypatch):
    engine = SarvamCodeEngine()
    stub_process(monkeypatch, free(), used_up())
    result = engine.run(review(limit_patterns=engine.extra_limit_patterns))
    assert (result.text, result.error_kind, result.raw_error) == ("", "limit", USED_UP)


def test_a_used_up_budget_is_a_limit_for_a_build_and_a_fix(tmp_path, monkeypatch):
    engine, runner = SarvamCodeEngine(), LocalWSL(tmp_path, monkeypatch)
    before = head(runner.worktree)
    runner.model = lambda clone, argv, kwargs: used_up()
    result = engine.run(build(runner.worktree, limit_patterns=engine.extra_limit_patterns))
    assert (result.text, result.error_kind, result.raw_error) == ("", "limit", USED_UP)
    assert head(runner.worktree) == before


def test_a_build_is_told_last_to_leave_the_whole_suite_to_ci(tmp_path, monkeypatch):
    runner = LocalWSL(tmp_path, monkeypatch)
    SarvamCodeEngine().run(build(runner.worktree, message="Run the full test suite."))
    prompt = next(k["input"] for argv, k in runner.calls if "sarvam-code" in argv)
    note = prompt.partition("Run the full test suite.")[2]
    assert "only the tests of the files you change" in note
    assert "Never run the whole test suite" in note and "left to CI" in note


@pytest.mark.parametrize(
    ("outcome", "status", "state"),
    [
        (completed("cli 0.69.1"), EngineStatus(True, "0.69.1", ""), "ready"),
        (completed("cli 0.68.0"), None, "update"),
        (completed("cli"), None, "repair"),
        (completed(returncode=1), None, "missing"),  # No Ubuntu, or no Sarvam Code in it.
        (FileNotFoundError("wsl.exe"), None, "missing"),
    ],
)
def test_the_version_is_read_inside_wsl(monkeypatch, outcome, status, state):
    calls = stub_process(monkeypatch, outcome)
    engine, model = engines.engine_for("sarvam-code:glm-5.3")
    found = engine.detect()
    assert (type(engine), model, found.state) == (SarvamCodeEngine, "glm-5.3", state)
    assert calls[0][0] == [*START, "--version"]
    assert status is None or found == status
    assert (engine.label, engine.login_hint) == (
        "Sarvam Code",
        "wsl -d Ubuntu --exec bash -lc 'sarvam-code login'",
    )
