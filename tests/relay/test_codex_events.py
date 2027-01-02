import json
from pathlib import Path

import pytest

from gitkeeper.relay.cli_output import json_lines
from gitkeeper.relay.codex_events import parse
from gitkeeper.relay.engine import RunUsage

RECORDINGS = Path(__file__).parent / "fixtures" / "sarvam-code"
UNKNOWN = "not found. Choose from"
# Sarvam Code's own words of 30 Dec 2026 (#1104).
USED_UP = (
    "Seat spend budget exhausted: ₹1502.91 of ₹1500.00 spent in the trailing 5h (₹2.91 over). "
    "Resets 2026-12-30 09:27 UTC. Still available: week (7d) has ₹2648.73 of ₹6000.00 left. "
    "(upstream request …)"
)


def recorded(name):
    return (RECORDINGS / name).read_text(encoding="utf-8")


def event(kind, **item):
    return json.dumps({"type": kind, "item": item}, ensure_ascii=False)


def message(text):
    return event("item.completed", type="agent_message", text=text)


def test_a_recorded_review_gives_its_text_and_token_numbers():
    result = parse(recorded("success.jsonl"), "", 0, ())
    assert result.text.startswith("I reviewed the packet.")
    assert result.text.endswith("VERDICT: CHANGES_REQUESTED")
    assert (result.error_kind, result.raw_error) == ("none", "")
    assert result.usage == RunUsage(13738, 98, 41, 10240, 0, None)


def test_a_review_without_tools_gives_the_last_message():
    result = parse(recorded("locked_down.jsonl"), "", 0, ())
    assert (result.error_kind, result.text[:17]) == ("none", "Report delivered.")


@pytest.mark.parametrize("exit_code", [0, 1])
@pytest.mark.parametrize("event", ["item.started", "item.completed"])
def test_a_review_that_called_a_connected_server_is_thrown_away(event, exit_code):
    lines = recorded("connector_call.jsonl").splitlines()
    call = next(line for line in lines if event in line and "mcp_tool_call" in line)
    result = parse("\n".join([call, message("VERDICT: APPROVE")]), "boom", exit_code, ())
    assert (result.text, result.error_kind) == ("", "limit")
    assert "excalidraw" in result.raw_error


def test_the_recorded_server_calls_throw_the_review_away_and_keep_its_tokens():
    result = parse(recorded("connector_call.jsonl"), "", 0, ())
    assert (result.text, result.error_kind) == ("", "limit")
    events = json_lines(recorded("connector_call.jsonl"))
    done = next(event for event in events if event["type"] == "turn.completed")
    assert result.usage.input + result.usage.cache_read == done["usage"]["input_tokens"] > 0


def totals(**counts):
    return json.dumps({"type": "session.usage", "usage": {"totals": counts}})


@pytest.mark.parametrize("name", ["success.jsonl", "locked_down.jsonl", "denied_write.jsonl"])
def test_a_run_cut_before_its_end_counts_what_it_had_used_so_far(name):
    lines = recorded(name).splitlines()
    cut = "\n".join(line for line in lines if "turn.completed" not in line)
    assert parse(cut, "", 1, ()).usage == parse(recorded(name), "", 0, ()).usage


def test_the_final_count_wins_over_the_totals_so_far():
    late = totals(input=1, cached_input=0, output=1, reasoning_output=0)
    result = parse(f"{recorded('success.jsonl')}\n{late}", "", 0, ())
    assert result.usage == RunUsage(13738, 98, 41, 10240, 0, None)


@pytest.mark.parametrize(
    "unreadable",
    [
        '{"type":"session.usage"}',
        '{"type":"session.usage","usage":{"totals":null}}',
        totals(input=9),
        totals(input="9", cached_input=0, output=1, reasoning_output=0),
    ],
)
def test_totals_that_cannot_be_read_change_nothing(unreadable):
    good = totals(input=30, cached_input=20, output=7, reasoning_output=2)
    assert parse(unreadable, "", 1, ()).usage is None
    assert parse(f"{good}\n{unreadable}", "", 1, ()).usage == RunUsage(10, 5, 2, 20, 0, None)


@pytest.mark.parametrize(("patterns", "kind"), [((UNKNOWN,), "limit"), (("rate limit",), "other")])
def test_an_unknown_model_is_a_limit_only_with_its_pattern(patterns, kind):
    stderr = recorded("unknown_model.stderr.txt")
    result = parse("", stderr, 1, patterns)
    assert (result.text, result.error_kind, result.usage) == ("", kind, None)
    assert result.raw_error == stderr.strip()


def test_a_failed_run_has_no_text_and_always_a_reason():
    result = parse(message("VERDICT: APPROVE"), "", 3, ())
    assert (result.text, result.error_kind) == ("", "other")
    assert "3" in result.raw_error


def test_a_successful_review_may_talk_about_a_limit():
    result = parse(message("Handle the rate limit. VERDICT: APPROVE"), "", 0, ("rate limit",))
    assert (result.error_kind, result.text[-7:]) == ("none", "APPROVE")


@pytest.mark.parametrize(
    "stdout", ["", "not json", '{"type":"item.completed","item":null}\n{"type":"turn.completed"}']
)
def test_a_run_without_a_message_says_so(stdout):
    result = parse(stdout, "", 0, ())
    assert (result.text, result.error_kind, result.usage) == ("", "other", None)
    assert result.raw_error


@pytest.mark.parametrize("character", ["\u2028", "\u2029", "\u0085"])
def test_a_line_separator_inside_an_event_hides_nothing(character):
    kept = f"One{character}two. VERDICT: APPROVE"
    result = parse(message(kept), "", 0, ())
    assert (result.text, result.error_kind) == (kept, "none")
    for kind in ("item.started", "item.completed"):
        call = event(kind, type="mcp_tool_call", server="x", arguments={"text": kept})
        result = parse(f"{call}\r\n{message(kept)}\n", "", 0, ())
        assert (result.text, result.error_kind) == ("", "limit")


@pytest.mark.parametrize("stderr", ["", "Connection closed."])
def test_a_failed_run_gives_the_tools_own_reason_last(stderr):
    """The app shows the last line of a reason."""
    error = json.dumps({"type": "error", "message": USED_UP}, ensure_ascii=False)
    result = parse(f"{message('Working on it.')}\n{error}", stderr, 1, ("budget exhausted",))
    assert (result.text, result.error_kind) == ("", "limit")
    assert result.raw_error.splitlines() == [*filter(None, [stderr]), USED_UP]


@pytest.mark.parametrize("message", ["", None, 5])
def test_an_error_event_without_words_leaves_the_exit_code_as_the_reason(message):
    result = parse(json.dumps({"type": "error", "message": message}), "", 1, ())
    assert result.raw_error == "The run ended with exit code 1."


def test_a_successful_run_may_have_had_an_error_on_the_way():
    error = json.dumps({"type": "error", "message": "Reconnecting 1/5"})
    result = parse(f"{error}\n{message('VERDICT: APPROVE')}", "", 0, ())
    assert (result.text, result.error_kind, result.raw_error) == ("VERDICT: APPROVE", "none", "")


@pytest.mark.parametrize(
    "item",
    [
        {"type": "command_execution", "aggregated_output": USED_UP, "exit_code": 0},
        {"type": "agent_message", "text": USED_UP},
    ],
)
def test_a_failed_run_that_only_read_about_a_limit_is_no_limit(item):
    result = parse(event("item.completed", **item), "Killed", 137, ("budget exhausted",))
    assert (result.error_kind, result.raw_error) == ("other", "Killed")


@pytest.mark.parametrize("line", [USED_UP, json.dumps({"type": "turn.failed", "error": USED_UP})])
def test_a_limit_in_any_other_line_of_a_failed_run_still_counts(line):
    assert parse(line, "", 1, ("budget exhausted",)).error_kind == "limit"
