import re
from dataclasses import FrozenInstanceError

import pytest

from gitkeeper.relay.verdict import Verdict, VerdictError, parse_earlier_review, parse_verdict

NO_VERDICT = (
    "No verdict found. End the reply with VERDICT: APPROVE, or with "
    "VERDICT: CHANGES_REQUESTED followed by WORKER PROMPT: and the prompt."
)
FORMATTED_VERDICT = (
    "The verdict line must start with VERDICT: exactly, "
    "without formatting such as **bold**, quotes or headings."
)


def test_verdict_is_frozen() -> None:
    verdict = Verdict(approved=True, worker_prompt=None)
    with pytest.raises(FrozenInstanceError):
        verdict.approved = False


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT: APPROVE",
        " \n\tVERDICT:   APPROVE  \n\t",
        "```\nVERDICT: APPROVE\n```",
        "```text\nVERDICT: APPROVE\n```\n",
        "Review complete.\r\n\r\nVERDICT: APPROVE\r\n",
    ],
)
def test_accepts_approve_with_optional_fence_and_whitespace(text: str) -> None:
    assert parse_verdict(text) == Verdict(approved=True, worker_prompt=None)


def test_real_review_can_mention_approve_in_prose() -> None:
    text = """## Findings

The validation looks correct. I would APPROVE this after the documentation typo is fixed.

VERDICT: APPROVE"""
    assert parse_verdict(text) == Verdict(approved=True, worker_prompt=None)


@pytest.mark.parametrize(
    ("text", "expected_prompt"),
    [
        (
            "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Fix the parser.\n2. Run tests.",
            "1. Fix the parser.\n2. Run tests.",
        ),
        (
            "```\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Fix it.\n\n```",
            "1. Fix it.",
        ),
        (
            " \nVERDICT: CHANGES_REQUESTED\r\n\r\n  WORKER PROMPT:  \r\n"
            "1. Preserve indentation.\r\n    nested = True\r\n2. Verify.\r\n",
            "1. Preserve indentation.\n    nested = True\n2. Verify.",
        ),
    ],
)
def test_accepts_multiline_changes_requested_prompt(text: str, expected_prompt: str) -> None:
    assert parse_verdict(text) == Verdict(approved=False, worker_prompt=expected_prompt)


def test_unfenced_worker_prompt_can_contain_a_code_fence() -> None:
    text = """VERDICT: CHANGES_REQUESTED
WORKER PROMPT:
1. Add this example:
```python
print("hello")
```
2. Run the tests."""
    assert parse_verdict(text) == Verdict(
        approved=False,
        worker_prompt='1. Add this example:\n```python\nprint("hello")\n```\n2. Run the tests.',
    )


def test_uses_last_identical_changes_requested_verdict() -> None:
    text = """VERDICT: CHANGES_REQUESTED
WORKER PROMPT:
Old instructions.
VERDICT: CHANGES_REQUESTED
WORKER PROMPT:
New instructions."""
    assert parse_verdict(text) == Verdict(approved=False, worker_prompt="New instructions.")


@pytest.mark.parametrize("text", ["", "The reviewer may APPROVE this.", "verdict: APPROVE"])
def test_rejects_replies_without_a_verdict_line(text: str) -> None:
    with pytest.raises(VerdictError, match=f"^{re.escape(NO_VERDICT)}$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    "text",
    [
        "Looks good.\n**VERDICT:** APPROVE",
        "**VERDICT: APPROVE**",
        "> VERDICT: APPROVE",
        "`VERDICT: APPROVE`",
        "## VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it.",
    ],
)
def test_names_a_formatted_verdict_line(text: str) -> None:
    with pytest.raises(VerdictError, match=f"^{re.escape(FORMATTED_VERDICT)}$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT:",
        "VERDICT: approve",
        "VERDICT: UNKNOWN",
        "VERDICT: APPROVE extra",
        "VERDICT: CHANGES_REQUESTED extra",
    ],
)
def test_rejects_unknown_verdict_values(text: str) -> None:
    with pytest.raises(VerdictError, match="^Verdict value is unknown\\.$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT: APPROVE\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it.",
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it.\nVERDICT: APPROVE",
    ],
)
def test_rejects_conflicting_verdict_values(text: str) -> None:
    with pytest.raises(VerdictError, match="^Verdict values conflict\\.$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT: CHANGES_REQUESTED",
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:",
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n \n\t",
        "```\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n```",
        "VERDICT: CHANGES_REQUESTED\nworker prompt:\nFix it.",
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT: Fix it inline.",
        "VERDICT: CHANGES_REQUESTED\nNot a prompt header.\nWORKER PROMPT:\nFix it.",
    ],
)
def test_rejects_missing_or_empty_worker_prompt(text: str) -> None:
    with pytest.raises(VerdictError, match="^Changes requested requires a worker prompt\\.$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT: APPROVE\nMore text.",
        "```\nVERDICT: APPROVE\nMore text.\n```",
        "```\nVERDICT: APPROVE\n```\nMore text.",
    ],
)
def test_rejects_text_after_approve(text: str) -> None:
    with pytest.raises(VerdictError, match="^Approval must be the final text\\.$"):
        parse_verdict(text)


def test_approval_uses_the_last_identical_verdict_line() -> None:
    assert parse_verdict("VERDICT: APPROVE\nVERDICT: APPROVE") == Verdict(True, None)


@pytest.mark.parametrize(
    "text",
    [
        "VERDICT: private-review-value",
        "VERDICT: APPROVE\nprivate-review-text",
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT: private-review-prompt",
        "VERDICT: APPROVE\nVERDICT: private-review-value",
    ],
)
def test_errors_never_echo_review_text(text: str) -> None:
    with pytest.raises(VerdictError) as caught:
        parse_verdict(text)
    assert "private-review" not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    [
        "ASKS:\n1. done\n2. open\n\nVERDICT: APPROVE",
        "ASKS:\n1. done\n2. open — still missing a test\n\nVERDICT: APPROVE",
        "VERDICT: APPROVE\n\nASKS:\n1. done\n2. open",
    ],
)
def test_approval_is_refused_while_an_earlier_ask_is_open(text: str) -> None:
    with pytest.raises(VerdictError, match="^an earlier ask is still open$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    ("text", "asks"),
    [
        (
            "ASKS:\n1. done\n2. done\n3. waived — superseded by the new design\n\nVERDICT: APPROVE",
            ((1, "done"), (2, "done"), (3, "waived")),
        ),
        (
            "VERDICT: APPROVE\n\nASKS:\n1. done\n2. waived — owner rejected it",
            ((1, "done"), (2, "waived")),
        ),
        (
            "ASKS:\n- 1: done\n- 2: waived — no longer applies\n\nVERDICT: APPROVE",
            ((1, "done"), (2, "waived")),
        ),
    ],
)
def test_approval_accepts_done_and_waived_earlier_asks(
    text: str, asks: tuple[tuple[int, str], ...]
) -> None:
    assert parse_verdict(text) == Verdict(approved=True, worker_prompt=None, asks=asks)


def test_changes_requested_returns_every_ask_entry_and_derives_the_open_ones() -> None:
    text = (
        "ASKS:\n1. done\n2. open — still missing\n3. waived — out of scope\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the parser."
    )
    verdict = parse_verdict(text)
    assert verdict == Verdict(
        approved=False,
        worker_prompt="Fix the parser.",
        asks=((1, "done"), (2, "open"), (3, "waived")),
    )
    assert verdict.open_asks == (2,)


def test_parse_exposes_a_partial_ask_list_so_the_caller_can_refuse_it() -> None:
    verdict = parse_verdict("ASKS:\n1. done\n\nVERDICT: APPROVE")
    assert verdict.asks == ((1, "done"),)
    assert verdict.open_asks == ()


def test_no_asks_list_still_parses_changes_requested_as_today() -> None:
    text = "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."
    assert parse_verdict(text) == Verdict(approved=False, worker_prompt="Fix it.")


def test_earlier_review_reads_the_head_sha_from_the_byline_not_the_body() -> None:
    decoy, byline_sha = "b" * 40, "c" * 40
    text = (
        f"Reviewed at {decoy} — this decoy comes first.\n\n"
        f"GitKeeper autopilot review · opencode/model · {byline_sha}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."
    )

    review = parse_earlier_review(text)

    assert review is not None
    assert review.head_sha == byline_sha


def test_earlier_review_without_a_byline_has_no_head_sha() -> None:
    text = "Reviewed at " + "b" * 40 + ".\n\nVERDICT: APPROVE"

    review = parse_earlier_review(text)

    assert review is not None
    assert review.head_sha == ""
