"""Read a failed CI job log: infrastructure signatures and the lines a worker needs."""

import re

MAX_EXCERPT_LINES = 60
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
_NOISE = re.compile(r"^\s*at |^##\[")


def _lines(log: str) -> list[str]:
    return [_ESCAPE.sub("", _PREFIX.sub("", line)).rstrip() for line in log.splitlines()]


def infra_signature(log: str) -> str | None:
    """Name the infrastructure failure in a job log, or None when the code may be at fault."""
    for line in _lines(log):
        for pattern, name in _SIGNATURES:
            if pattern.search(line):
                return name
    return None


def failure_excerpt(log: str) -> str:
    """The failing test names and error lines of a job log, without timestamps or noise."""
    picked = [line for line in _lines(log) if _EVIDENCE.search(line) and not _NOISE.search(line)]
    return "\n".join(picked[:MAX_EXCERPT_LINES])
