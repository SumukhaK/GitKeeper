"""Build, run and parse one OpenCode CLI invocation."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gitkeeper.relay.config import AutopilotConfig


@dataclass(frozen=True)
class RunResult:
    text: str
    error_kind: str
    raw_error: str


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
        "--dir",
        directory,
    ]
    if agent is not None:
        argv.extend(("--agent", agent))
    if auto:
        argv.append("--auto")
    for item in files:
        argv.extend(("-f", item))
    argv.append(message)
    return argv


def _json_objects(lines: str) -> Iterable[dict[str, Any]]:
    for line in lines.splitlines():
        try:
            value = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict):
            yield value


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


def _coerce_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return ""


def parse_events(
    stdout: str,
    stderr: str,
    exit_code: int,
    limit_patterns: Sequence[str],
) -> RunResult:
    text = ""
    errors: list[str] = []
    if stderr:
        errors.append(stderr)
    if exit_code != 0:
        errors.append(_exit_note(exit_code))

    for event in _json_objects(stdout):
        kind = event.get("type")
        if kind == "text":
            part = event.get("part")
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                text = part["text"]
        elif kind == "error":
            errors.extend(_error_messages(event))

    error_text = "\n".join(errors)
    if any(pattern.lower() in error_text.lower() for pattern in limit_patterns):
        return RunResult(text, "limit", error_text)
    if errors:
        raw = "\n".join(message for message in errors if message != _exit_note(exit_code))
        return RunResult(text, "other", raw)
    return RunResult(text, "none", "")


def _exit_note(exit_code: int) -> str:
    return f"opencode exited with code {exit_code}"


def run_opencode(
    argv: Sequence[str],
    *,
    timeout_s: int,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    limit_patterns: Sequence[str] = AutopilotConfig().limit_patterns,
) -> RunResult:
    try:
        completed = run(
            list(argv),
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as expired:
        process = getattr(run, "process", None)
        pid = getattr(process, "pid", None)
        if pid is not None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                capture_output=True,
                shell=False,
            )
        return RunResult(
            _coerce_text(expired.stdout),
            "other",
            "\n".join(filter(None, ("timeout", _coerce_text(expired.stderr)))),
        )
    except FileNotFoundError:
        return RunResult("", "other", "opencode not found")

    return parse_events(
        _coerce_text(completed.stdout),
        _coerce_text(completed.stderr),
        completed.returncode,
        limit_patterns,
    )


def log_unmatched(
    result: RunResult,
    path: Path,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> None:
    if result.error_kind != "other":
        return
    with path.open("a", encoding="utf-8") as stream:
        stream.write(f"{now().isoformat()} {result.raw_error}\n")
