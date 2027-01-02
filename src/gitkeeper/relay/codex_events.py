"""Reads the JSON events that Codex CLI and the tools built on it print (ADR 0004)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from gitkeeper.relay.cli_output import json_lines, matches_limit
from gitkeeper.relay.engine import RunResult, RunUsage


def parse(stdout: str, stderr: str, exit_code: int, limit_patterns: Sequence[str]) -> RunResult:
    """The last message and the token numbers of a run, or why there is no message."""
    text, error, server, usage = "", "", "", _tokens(stdout)
    for event in json_lines(stdout):
        item = event.get("item")
        if isinstance(item, dict):
            if item.get("type") == "mcp_tool_call":
                server = server or str(item.get("server") or "unknown")
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                text = item.get("text", "")
        if event.get("type") == "error" and isinstance(event.get("message"), str):
            error = event["message"].strip()
    if server:
        # It may have sent the prompt out; only `limit` moves on to the next model at once.
        reason = f"The run called the connected server {server}."
        return RunResult("", "limit", reason, usage=usage)
    if exit_code != 0:
        # An item holds what the model wrote or a command printed, which may only mention a limit.
        own = (
            line for line in stdout.split("\n") if not any("item" in e for e in json_lines(line))
        )
        evidence = "\n".join([*own, stderr])
        limited = any(matches_limit(p, evidence, set()) for p in limit_patterns)
        # The tool's own words come last, because the app shows the last line.
        reasons = "\n".join(filter(None, [stderr.strip(), error]))
        reason = reasons or f"The run ended with exit code {exit_code}."
        return RunResult("", "limit" if limited else "other", reason, usage=usage)
    if not text.strip():
        return RunResult("", "other", "The run ended without a message.", usage=usage)
    return RunResult(text, "none", "", usage=usage)


def _tokens(stdout: str) -> RunUsage | None:
    """The count at the end of the run, or the last one so far when it was cut short."""
    final, so_far = None, None
    for event in json_lines(stdout):
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            final = _usage(event["usage"])
        if event.get("type") == "session.usage":
            so_far = _so_far(event) or so_far
    return final or so_far


def _so_far(event: dict[str, Any]) -> RunUsage | None:
    """The totals that Sarvam Code prints while it works; None when they can't be read."""
    usage = event.get("usage")
    totals = usage.get("totals") if isinstance(usage, dict) else None
    if not isinstance(totals, dict):
        return None
    names = ("input", "cached_input", "output", "reasoning_output")
    counts = {f"{name}_tokens": totals.get(name) for name in names}
    return _usage(counts) if all(type(count) is int for count in counts.values()) else None


def _usage(counts: dict[str, Any]) -> RunUsage:
    """Codex counts cached tokens inside the input and reasoning inside the output."""
    cached = counts.get("cached_input_tokens", 0)
    reasoning = counts.get("reasoning_output_tokens", 0)
    return RunUsage(
        input=counts.get("input_tokens", 0) - cached,
        output=counts.get("output_tokens", 0) - reasoning,
        reasoning=reasoning,
        cache_read=cached,
        cache_write=0,
        cost=None,
    )
