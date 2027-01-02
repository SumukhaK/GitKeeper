"""Build, run and parse one OpenCode CLI invocation."""

from __future__ import annotations

import contextlib
import json
import logging
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from gitkeeper.relay.cli_output import json_lines, matches_limit
from gitkeeper.relay.config import AutopilotConfig
from gitkeeper.relay.engine import EngineStatus, Run, RunResult, RunUsage
from gitkeeper.relay.job_object import end_with_gitkeeper
from gitkeeper.relay.live_steps import step_text
from gitkeeper.relay.process import NO_WINDOW, UTF8

_CMD_TARGET = re.compile(r'"([^"]*%dp0%[^"]*\.exe)"', re.IGNORECASE)
_VERSION = re.compile(r"v?(\d+)\.\d+\.\d+")
_VERSION_TIMEOUT_S = 30
# OpenCode logs a failure as error="…" or error.error="…"; a cause="…" after it repeats the stack.
_LOGGED_ERROR = re.compile(r' error(?:\.error)?="((?:[^"\\]|\\.)*)"')
# OpenCode's JSON names a tool only when it has ended; its log has this line when one starts.
_TOOL_STARTS = re.compile(r" message=evaluated permission=.* action\.action=allow(?:\s|$)")
# The event OpenCode prints when only its log knows the reason.
_SEE_LOG = "Unexpected server error."
AGENT = "gitkeeper-review"
_DENY = ("edit", "bash", "task", "webfetch", "websearch", "skill", "external_directory")
_ALLOW = ("read", "glob", "grep")


def version_error(text: str) -> str:
    """The reason this CLI version cannot run worker commands, or an empty string."""
    match = _VERSION.fullmatch(text.strip())
    if match is None:
        return "GitKeeper needs OpenCode 1.x; could not read the installed version."
    found = match.group(0).lstrip("v")
    if match.group(1) != "1":
        return f"GitKeeper needs OpenCode 1.x; found {found}."
    return ""


def _resolve_executable(command: str) -> str:
    """Avoid npm .cmd shims: cmd.exe truncates multi-line arguments.

    A .cmd is launched through cmd.exe, where a newline inside an argument ends
    the command. The OpenCode npm shim simply calls a real .exe, so run that
    executable directly and the full prompt survives.
    """
    resolved = shutil.which(command)
    if resolved is None or not resolved.lower().endswith((".cmd", ".bat")):
        return resolved or command
    try:
        text = Path(resolved).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return resolved
    for match in _CMD_TARGET.finditer(text):
        candidate = Path(match.group(1).replace("%dp0%", str(Path(resolved).parent)))
        if candidate.is_file():
            return str(candidate)
    return resolved


INTERRUPTED = "interrupted"  # the owner pressed Stop; not a failure of the model


def review_agent_config() -> dict:
    permission = {"*": "deny"}
    permission.update(dict.fromkeys(_DENY, "deny"))
    permission.update(dict.fromkeys(_ALLOW, "allow"))
    return {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            AGENT: {
                "description": "GitKeeper autopilot reviewer: reads the packet, changes nothing.",
                "mode": "primary",
                "permission": permission,
            }
        },
    }


def build_argv(
    model: str,
    message: str,
    *,
    directory: str,
    files: Sequence[str] = (),
    agent: str | None = None,
    auto: bool = False,
) -> list[str]:
    argv = [
        "opencode",
        "run",
        "-m",
        model,
        "--format",
        "json",
        "--pure",
        "--print-logs",
        "--dir",
        directory,
    ]
    if agent is not None:
        argv.extend(("--agent", agent))
    if auto:
        argv.append("--auto")
    argv.append(message)
    for item in files:
        argv.extend(("-f", item))
    return argv


def _error_messages(event: dict[str, Any]) -> list[str]:
    error = event.get("error")
    if not isinstance(error, dict):
        return []
    messages = []
    for key in ("name", "message"):
        value = error.get(key)
        if isinstance(value, str):
            messages.append(value)
    data = error.get("data")
    if isinstance(data, dict):
        for key in ("message", "name"):
            value = data.get(key)
            if isinstance(value, str):
                messages.append(value)
    return messages


def _status_code(event: dict[str, Any]) -> int | None:
    error = event.get("error")
    data = error.get("data") if isinstance(error, dict) else None
    value = data.get("statusCode") if isinstance(data, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _coerce_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return ""


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _count(mapping: object, key: str) -> int:
    value = _number(mapping.get(key)) if isinstance(mapping, dict) else None
    return int(value) if value is not None else 0


def _usage(steps: Sequence[dict[str, Any]]) -> RunUsage | None:
    """The summed usage of every `step_finish` part; None when there were none."""
    if not steps:
        return None
    tokens = [part.get("tokens") for part in steps]
    caches = [value.get("cache") if isinstance(value, dict) else None for value in tokens]
    costs = [cost for part in steps if (cost := _number(part.get("cost"))) is not None]
    return RunUsage(
        input=sum(_count(value, "input") for value in tokens),
        output=sum(_count(value, "output") for value in tokens),
        reasoning=sum(_count(value, "reasoning") for value in tokens),
        cache_read=sum(_count(value, "read") for value in caches),
        cache_write=sum(_count(value, "write") for value in caches),
        cost=float(sum(costs)) if costs else None,
    )


def _own_errors(stderr: str, *, whole: bool = False) -> str:
    """What went wrong in this run, without OpenCode's log or its title model's errors.

    `whole` keeps each error's full log line: a limit may be named only beside the reason.
    """
    errors = []
    for line in stderr.splitlines():
        if not line.startswith("timestamp="):
            errors.append(line)
        elif " level=ERROR " in line and " small=true " not in line:
            found = None if whole else _LOGGED_ERROR.search(line)
            errors.append(found[1] if found else line)
    return "\n".join(errors).strip()


def _waits_for_reset(line: str) -> bool:
    """OpenCode retries a used-up plan until it resets, days later, and prints no event."""
    error = _own_errors(line, whole=True).lower()
    return any(words in error for words in ("usage limit", "quota", "insufficient"))


def parse_events(
    stdout: str,
    stderr: str,
    exit_code: int,
    limit_patterns: Sequence[str],
) -> RunResult:
    logged, stderr = _own_errors(stderr, whole=True), _own_errors(stderr)
    text = ""
    messages: list[str] = []
    status_codes: set[int] = set()
    failed = exit_code != 0
    steps: list[dict[str, Any]] = []

    for event in json_lines(stdout):
        kind = event.get("type")
        if kind == "text":
            part = event.get("part")
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                text = part["text"]
        elif kind == "step_finish" and isinstance(event.get("part"), dict):
            steps.append(event["part"])
        elif kind == "error":
            messages.extend(_error_messages(event))
            if (code := _status_code(event)) is not None:
                status_codes.add(code)
            failed = True

    usage = _usage(steps)
    failed = failed or (bool(stderr) and not text)
    if not failed:
        return RunResult(text, "none", "", usage)
    evidence = "\n".join([logged, *messages])
    if stderr and any(message.startswith(_SEE_LOG) for message in messages):
        messages = []
    error_text = "\n".join([stderr, *messages] if stderr else messages)
    if any(matches_limit(pattern, evidence, status_codes) for pattern in limit_patterns):
        return RunResult(text, "limit", error_text, usage)
    return RunResult(text, "other", error_text, usage)


# Each live process, with the event that marks its model run as cut off by Stop.
_live: dict[subprocess.Popen[str], threading.Event | None] = {}
_runs: set[threading.Event] = set()
_live_lock = threading.Lock()
_closing = threading.Event()
_stopped = threading.Event()  # Unlike _closing, Start clears it.


def _kill_tree(process: subprocess.Popen[str]) -> None:
    subprocess.run(
        ["taskkill", "/T", "/F", "/PID", str(process.pid)],
        capture_output=True,
        shell=False,
        creationflags=NO_WINDOW,
    )


def stop_all() -> None:
    """Kill every running CLI process and refuse new ones: the app is closing."""
    with _live_lock:
        _closing.set()
        running = tuple(_live)
    for process in running:
        _kill_tree(process)


def interrupt_runs() -> None:
    """Refuse new model runs, and end the live ones on a thread: taskkill can take seconds."""
    with _live_lock:
        _stopped.set()
        for cut in _runs:
            cut.set()
        running = [process for process, cut in _live.items() if cut is not None]

    def kill() -> None:
        for process in running:
            _kill_tree(process)

    threading.Thread(target=kill, name="gitkeeper-stop", daemon=True).start()


def allow_runs() -> None:
    """Let model runs start again; a run that was cut off stays cut off."""
    _stopped.clear()


class _CutOff(Exception):
    """Stop was pressed before this model run's process started."""


def _refuse_if_ended(cut: threading.Event | None = None) -> None:
    # An OSError, so a cut-off run is reported as an error and never as the model's result.
    if _closing.is_set():
        raise InterruptedError("GitKeeper is closing.")
    if cut is not None and cut.is_set():
        raise _CutOff


def _safe(callback, value, warned) -> None:
    if callback is None:
        return
    try:
        callback(value)
    except Exception as error:
        if not warned[0]:
            warned[0] = True
            logging.getLogger(__name__).warning("live step callback: %s", error, exc_info=True)


def _on_log(line: str, on_step: Callable[..., None], warned) -> None:
    if _TOOL_STARTS.search(line):
        _safe(partial(on_step, running=True), "Running a tool", warned)


def _on_line(line: str, on_step: Callable[..., None], warned) -> None:
    try:
        event = json.loads(line)
    except (ValueError, TypeError):
        return
    if not isinstance(event, dict):
        return
    if event.get("type") == "step_finish":  # Tools can run side by side; now all have ended.
        _safe(partial(on_step, running=False), "", warned)
    elif text := step_text(event):
        _safe(on_step, text, warned)


def _send_input(process: subprocess.Popen[str], text: str | None) -> None:
    """Write the input and close it, on a thread: a command that never reads it must time out."""
    if text is None:
        return

    def write() -> None:
        with contextlib.suppress(OSError), process.stdin as stdin:  # It may end without reading.
            stdin.write(text)

    threading.Thread(target=write, name="gitkeeper-stdin", daemon=True).start()


def _end_timed_out(process, readers) -> None:
    """Kill the run, then give its readers a moment to take in what it had printed."""
    _kill_tree(process)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=5)
    for reader in readers:
        reader.join(1)


def run_process(
    argv: Sequence[str],
    *,
    timeout: int,
    env: Mapping[str, str] | None = None,
    on_line: Callable[[str], None] | None = None,
    cut: threading.Event | None = None,
    input: str | None = None,
    stop_when: Callable[[str], bool] | None = None,
    on_log: Callable[[str], None] | None = None,
    on_exit: Callable[[], None] = lambda: None,
    ends_with_app: bool = False,
    **_: Any,
) -> subprocess.CompletedProcess[str]:
    """Run one CLI command; end it early once stop_when accepts a line of its stderr.

    on_exit is called when the process has gone, though its output may still be open.
    ends_with_app is for a process that must not outlive a crash of GitKeeper.
    """
    command = list(argv)
    if command:
        command[0] = _resolve_executable(command[0])
    with _live_lock:
        _refuse_if_ended(cut)
        process = subprocess.Popen(
            command,
            stdin=None if input is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            **UTF8,
            shell=False,
            creationflags=NO_WINDOW,
            env=env,
        )
        if ends_with_app:
            end_with_gitkeeper(process)
        _live[process] = cut
    errors, lines, out, log, warned = [], [], process.stdout, process.stderr, [False]
    process.stdout = None  # reading a pipe on a thread shows each line as it arrives
    process.stderr = None
    deadline = time.monotonic() + timeout

    def read_log() -> None:
        with log:
            for line in log:
                errors.append(line)
                _safe(on_log, line, warned)
                if stop_when is not None and stop_when(line):
                    _kill_tree(process)

    def read_output() -> None:
        with out:
            for line in out:
                lines.append(line)
                _safe(on_line, line, warned)

    log_reader = threading.Thread(target=read_log, name="gitkeeper-opencode-log", daemon=True)
    out_reader = threading.Thread(target=read_output, name="gitkeeper-opencode-out", daemon=True)
    log_reader.start()
    out_reader.start()
    _send_input(process, input)
    try:
        process.wait(timeout=timeout)
        on_exit()
        for reader in (out_reader, log_reader):
            reader.join(max(0, deadline - time.monotonic()))
            if reader.is_alive():
                raise subprocess.TimeoutExpired(command, timeout)
    except subprocess.TimeoutExpired as expired:
        _end_timed_out(process, (out_reader, log_reader))
        expired.output, expired.stderr = "".join(lines), "".join(errors)
        raise
    finally:
        with _live_lock:
            _live.pop(process, None)
    _refuse_if_ended()
    return subprocess.CompletedProcess(argv, process.returncode, "".join(lines), "".join(errors))


def run_model(
    execute: Callable[[threading.Event], RunResult], *, by_hand: bool = False
) -> RunResult:
    """Register one model run so Stop can end it, and pass it the event that marks it cut off.

    After Stop only a run by hand still starts.
    """
    with _live_lock:
        if _stopped.is_set() and not by_hand:
            return RunResult("", INTERRUPTED, "")
        cut = threading.Event()
        _runs.add(cut)
    try:
        result = execute(cut)
    except _CutOff:
        result = RunResult("", INTERRUPTED, "")
    finally:
        with _live_lock:
            _runs.discard(cut)
    if cut.is_set():
        return replace(result, text="", error_kind=INTERRUPTED, raw_error="")
    return result


def run_opencode(
    argv: Sequence[str],
    *,
    timeout_s: int,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    limit_patterns: Sequence[str] = AutopilotConfig().limit_patterns,
    env: Mapping[str, str] | None = None,
    on_step: Callable[..., None] | None = None,
    by_hand: bool = False,
) -> RunResult:
    """Run one model. Stop ends it as `interrupted`, whatever it had printed by then."""

    def model(cut: threading.Event) -> RunResult:
        execute = run or partial(
            run_process, cut=cut, stop_when=_waits_for_reset, ends_with_app=True
        )
        return _run_model(argv, timeout_s, execute, limit_patterns, env, on_step)

    return run_model(model, by_hand=by_hand)


def _run_model(argv, timeout_s, execute, limit_patterns, env, on_step) -> RunResult:
    extra = {} if env is None else {"env": env}
    if on_step is not None:
        warned = [False]
        extra["on_line"] = partial(_on_line, on_step=on_step, warned=warned)
        extra["on_log"] = partial(_on_log, on_step=on_step, warned=warned)
        extra["on_exit"] = partial(_safe, partial(on_step, running=False), "", warned)
    try:
        completed = execute(
            list(argv),
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_s,
            **extra,
        )
    except subprocess.TimeoutExpired as expired:
        printed = _coerce_text(expired.stdout), _coerce_text(expired.stderr)
        return RunResult("", "other", "timeout", None, *printed)
    out, log = _coerce_text(completed.stdout), _coerce_text(completed.stderr)
    result = parse_events(out, log, completed.returncode, limit_patterns)
    result = replace(result, stdout=out, stderr=log)
    if result.error_kind != "other":
        return result
    unsupported = installed_version_error(execute, timeout_s=min(timeout_s, _VERSION_TIMEOUT_S))
    return replace(result, text="", raw_error=unsupported) if unsupported else result


def installed_version_error(
    run: Callable[..., subprocess.CompletedProcess[str]], *, timeout_s: int
) -> str:
    """Why the installed CLI cannot run worker commands, or an empty string."""
    try:
        completed = run(
            ["opencode", "--version"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return version_error("")
    if completed.returncode != 0:
        return version_error("")
    return version_error(_coerce_text(completed.stdout))


class OpenCodeEngine:
    """Runs a model with the OpenCode CLI."""

    name = "opencode"
    label = "OpenCode"
    extra_limit_patterns: tuple[str, ...] = ()
    install_url = "https://opencode.ai/v1/docs/"
    # PowerShell would pick npm's opencode.ps1, which Windows blocks by default; cmd never does.
    login_hint = "cmd /c opencode auth login"
    review_only = False
    reports_steps = True

    def prepare(self, request: Run) -> None:
        if request.read_only:
            config = json.dumps(review_agent_config(), indent=2)
            (request.directory / "opencode.json").write_text(config, encoding="utf-8")

    def run(self, request: Run, on_step: Callable[..., None] | None = None) -> RunResult:
        self.prepare(request)
        argv = build_argv(
            request.model,
            request.message,
            directory=str(request.directory),
            files=request.files,
            agent=AGENT if request.read_only else None,
            auto=not request.read_only,
        )
        result = run_opencode(
            argv,
            timeout_s=request.timeout_s,
            limit_patterns=request.limit_patterns,
            env=request.env,
            on_step=on_step,
            by_hand=request.by_hand,
        )
        return replace(result, argv=tuple(argv))

    def version_error(self) -> str:
        return installed_version_error(run_process, timeout_s=_VERSION_TIMEOUT_S)

    def detect(self) -> EngineStatus:
        unreadable = version_error("")
        try:
            done = run_process(["opencode", "--version"], timeout=_VERSION_TIMEOUT_S)
        except OSError:
            return EngineStatus(False, "", "OpenCode is not installed.")
        except subprocess.TimeoutExpired:
            return EngineStatus(True, "", unreadable)
        if done.returncode != 0:
            return EngineStatus(True, "", unreadable)
        text = _coerce_text(done.stdout).strip()
        found = _VERSION.fullmatch(text)
        return EngineStatus(
            True,
            text.lstrip("v") if found else "",
            version_error(text),
            bool(found) and int(found.group(1)) < 1,
        )
