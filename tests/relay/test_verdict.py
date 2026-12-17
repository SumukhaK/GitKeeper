import re
from dataclasses import FrozenInstanceError

import pytest

from gitkeeper.relay.verdict import (
    Verdict,
    VerdictError,
    count_changes_requested,
    parse_earlier_review,
    parse_verdict,
)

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
        "VERDICT: APPROVE\n\nASKS:\n1. done\n2. open — still missing",
    ],
)
def test_approval_is_refused_while_an_earlier_ask_is_open(text: str) -> None:
    with pytest.raises(VerdictError, match="^an earlier ask is still open$"):
        parse_verdict(text)


@pytest.mark.parametrize(
    ("text", "asks"),
    [
        (
            "ASKS:\n1. done\n2. waived — superseded\n\nVERDICT: APPROVE",
            ((1, "done"), (2, "waived")),
        ),
        (
            "ASKS:\n- 1: done\n- 2: open — still missing\n\n"
            "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix the parser.",
            ((1, "done"), (2, "open")),
        ),
    ],
)
def test_verdict_exposes_every_ask_entry_and_derives_the_open_ones(
    text: str, asks: tuple[tuple[int, str], ...]
) -> None:
    verdict = parse_verdict(text)
    assert verdict.asks == asks
    assert verdict.open_asks == tuple(number for number, status in asks if status == "open")


def test_earlier_review_reads_the_head_sha_from_the_byline_not_the_body() -> None:
    decoy, byline_sha = "b" * 40, "c" * 40
    review = parse_earlier_review(
        f"Reviewed at {decoy}.\n\nGitKeeper autopilot review · opencode/model · {byline_sha}\n\n"
        "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."
    )
    assert review is not None and review.head_sha == byline_sha


def test_earlier_review_without_a_byline_has_no_head_sha() -> None:
    review = parse_earlier_review("Reviewed at " + "b" * 40 + ".\n\nVERDICT: APPROVE")
    assert review is not None and review.head_sha == ""


def test_manual_review_byline_gives_head_sha() -> None:
    sha = "d" * 40
    review = parse_earlier_review(
        f"GitKeeper review · recorded by the owner · {sha}\n\nVERDICT: APPROVE"
    )
    assert review is not None and review.head_sha == sha and review.verdict == "APPROVE"


def test_count_changes_requested_counts_autopilot_and_manual_verdicts() -> None:
    sha = "a" * 40
    changes = "VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\nFix it."
    comments = (
        f"GitKeeper autopilot review · opencode/model · {sha}\n\n{changes}",
        f"GitKeeper review · recorded by the owner · {sha}\n\n{changes}",
        f"GitKeeper autopilot review · opencode/model · {sha}\n\nVERDICT: APPROVE",
        f"{changes}",
        "Just a normal comment.",
    )
    assert count_changes_requested(comments) == 2
