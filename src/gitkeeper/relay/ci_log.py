"""Read a failed CI job log: infrastructure signatures and the lines a worker needs."""

import re

MAX_EXCERPT_LINES = 60
FALLBACK_LINES = 15
_PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_SIGNATURES = (
    (re.compile(r"MavenArtifactFetcher"), "dependency download failed (MavenArtifactFetcher)"),
    (re.compile(r"\bCould not (?:download|GET|HEAD)\b"), "dependency download failed"),
    (re.compile(r"No space left on device"), "runner out of disk space"),
    (re.compile(r"The runner has received a shutdown signal"), "runner shut down"),
    (re.compile(r"lost communication with the server", re.IGNORECASE), "runner lost"),
)
_EVIDENCE = re.compile(
    r"FAILED|Error|Exception|Caused by|tests completed|What went wrong|Execution failed"
)
_CRASH = re.compile(r"Fatal Python error|Segmentation fault|Bus error|core dumped|^E: ")
_NOISE = re.compile(r"^\s*at |^##\[")
_ERROR = "##[error]"
_GENERIC_ERROR = re.compile(
    r"^(?:Process completed|The process .* failed) with exit code -?\d+\.?$"
    r"|^The operation was canceled\.$"
)
_VARIABLE = re.compile(r"^\s+[\w.-]+:(?:\s|$)")
_RUNNER_NOTICE = re.compile(
    r"\bNode\.js \d+ (?:is|actions are) deprecated\b"
    r"|`(?:set-output|save-state|set-env|add-path)` command is deprecated\b"
)


def is_runner_notice(text: str) -> bool:
    """True for GitHub's own deprecation notices, which no change to the code can fix."""
    return _RUNNER_NOTICE.search(text) is not None


def _lines(log: str) -> list[str]:
    return [_ESCAPE.sub("", _PREFIX.sub("", line)).rstrip() for line in log.splitlines()]


def _without_echoed_values(log: str) -> str:
    """Drop multi-line variables a step echoes: only their first line has a timestamp."""
    kept: list[str] = []
    in_value = False
    for line in log.split("\n"):
        if _PREFIX.match(line):
            in_value = False
        elif in_value:
            continue
        elif kept and _PREFIX.match(kept[-1]) and _VARIABLE.match(_PREFIX.sub("", kept[-1])):
            kept.pop()
            in_value = True
            continue
        kept.append(line)
    return "\n".join(kept)


def _evidence(line: str) -> str | None:
    """The line as the worker should see it, or None when it names no failure."""
    if is_runner_notice(line):
        return None
    if line.startswith(_ERROR):
        message = line[len(_ERROR) :].strip()
        return message if message and not _GENERIC_ERROR.match(message) else None
    return line if _EVIDENCE.search(line) and not _NOISE.search(line) else None


def infra_signature(log: str) -> str | None:
    """Name the infrastructure failure in a job log, or None when the code may be at fault."""
    for line in _lines(log):
        for pattern, name in _SIGNATURES:
            if pattern.search(line):
                return name
    return None


def _tail_before_error(lines: list[str]) -> list[str]:
    """The last plain lines before the step's first ##[error], for failures with no pattern."""
    end = next((n for n, line in enumerate(lines) if line.startswith(_ERROR)), len(lines))
    plain = [line for line in lines[:end] if line.strip() and not line.startswith("##[")]
    tail = plain[-FALLBACK_LINES:]
    crashes = [line for line in plain[: len(plain) - len(tail)] if _CRASH.search(line)]
    return crashes[:FALLBACK_LINES] + tail


def failure_excerpt(log: str) -> str:
    """The failing test names and error lines of a job log, without timestamps or noise.

    When no known evidence line matches (a crash, a missing package, a permission error),
    the last lines before the first ##[error] stand in, so the worker never gets nothing.
    """
    lines = _lines(_without_echoed_values(log))
    picked = [text for line in lines if (text := _evidence(line)) is not None]
    return "\n".join(picked[:MAX_EXCERPT_LINES] or _tail_before_error(lines))
