import re
from dataclasses import FrozenInstanceError

import pytest

from gitkeeper.relay.verdict import (
    Proof,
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
LISTED = "PROOF:\n- It works | shown | pytest: 3 passed\n\n"
SHOWN = (Proof("It works", True, "pytest: 3 passed"),)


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
    assert parse_verdict(LISTED + text) == Verdict(True, None, proof=SHOWN)


def test_real_review_can_mention_approve_in_prose() -> None:
    text = """## Findings

The validation looks correct. I would APPROVE this after the documentation typo is fixed.

VERDICT: APPROVE"""
    assert parse_verdict(LISTED + text) == Verdict(True, None, proof=SHOWN)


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
        parse_verdict(LISTED + text)


def test_approval_uses_the_last_identical_verdict_line() -> None:
    text = LISTED + "VERDICT: APPROVE\nVERDICT: APPROVE"
    assert parse_verdict(text) == Verdict(True, None, proof=SHOWN)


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
    verdict = parse_verdict(LISTED + text)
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


FOLLOW_UPS = "FOLLOW-UPS:\n- Rename `x`\n  to say what it holds.\n2. Add a two-model case."
POINTS = ("Rename `x` to say what it holds.", "Add a two-model case.")


@pytest.mark.parametrize(
    "text",
    [
        f"Fine.\n\n{FOLLOW_UPS}\n\nASKS:\n1. done\n\nVERDICT: APPROVE",
        f"ASKS:\n1. done\n{FOLLOW_UPS}\nVERDICT: APPROVE",
        f"```\n{FOLLOW_UPS}\n```\nASKS:\n1. done\nVERDICT: APPROVE",
        f"ASKS:\n1. done\n\nVERDICT: APPROVE\n\n{FOLLOW_UPS}",
    ],
    ids=["before-asks", "straight-after-asks", "fenced", "after-the-verdict"],
)
def test_follow_ups_are_read_and_leave_the_approval_and_the_asks_alone(text: str) -> None:
    assert parse_verdict(LISTED + text) == Verdict(True, None, ((1, "done"),), POINTS, SHOWN)


@pytest.mark.parametrize(
    "text", ["", "FOLLOW-UPS:\n", "FOLLOW-UPS: none\n", "FOLLOW-UPS:\n- None.\n"]
)
def test_no_follow_ups_is_an_empty_list(text: str) -> None:
    assert parse_verdict(f"{LISTED}{text}\nVERDICT: APPROVE") == Verdict(True, None, proof=SHOWN)


def test_follow_ups_do_not_let_an_open_ask_through() -> None:
    with pytest.raises(VerdictError, match="still open"):
        parse_verdict(f"{FOLLOW_UPS}\n\nASKS:\n1. open\n\nVERDICT: APPROVE")


@pytest.mark.parametrize(
    "text",
    [
        f"{FOLLOW_UPS}\nVERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Fix it.\n\n2. Run pytest.",
        f"VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n1. Fix it.\n\n{FOLLOW_UPS}\n\n2. Run pytest.",
    ],
    ids=["before-the-verdict", "inside-the-worker-prompt"],
)
def test_follow_ups_never_reach_the_worker_prompt(text: str) -> None:
    verdict = parse_verdict(text)
    assert verdict.follow_ups == POINTS
    assert verdict.worker_prompt.split() == ["1.", "Fix", "it.", "2.", "Run", "pytest."]


def test_only_a_gitkeeper_review_carries_follow_ups_forward() -> None:
    reply = f"{FOLLOW_UPS}\n\nVERDICT: APPROVE"
    ours = parse_earlier_review(f"GitKeeper autopilot review · m · {'a' * 40}\n\n{reply}")
    assert ours.follow_ups == POINTS
    assert parse_earlier_review(reply).follow_ups == ()


@pytest.mark.parametrize(
    "text",
    [
        f"Fine.\n\n{LISTED}VERDICT: APPROVE",
        "PROOF:\n- It works | shown | pytest: 3 passed\nASKS:\n1. done\nVERDICT: APPROVE",
        "PROOF:\n\n1. It works | **Shown** | pytest:\n   3 passed\nVERDICT: APPROVE",
        "PROOF:\n| It works | shown | pytest: 3 passed |\n\nVERDICT: APPROVE",
        "PROOF:\n```\n- It works | shown | pytest: 3 passed\n```\nVERDICT: APPROVE",
        f"```\n{LISTED}VERDICT: APPROVE\n```",
        f"VERDICT: APPROVE\n\n{LISTED}",
    ],
)
def test_an_approval_says_what_proved_each_criterion(text: str) -> None:
    assert parse_verdict(text).proof == SHOWN


def test_a_proof_may_be_a_command_with_a_pipe() -> None:
    text = "PROOF:\n- It counts | shown | `git log | wc -l`: 3\nVERDICT: APPROVE"
    assert parse_verdict(text).proof == (Proof("It counts", True, "`git log | wc -l`: 3"),)


@pytest.mark.parametrize(
    ("proof", "message"),
    [
        ("", "missing or empty"),
        ("PROOF:\n\n", "missing or empty"),
        *(
            (f"{LISTED.rstrip()}\n{gap}- private-review | missing | a run\n", "^Line 2 of")
            for gap in ("", "\n", "\n\n", "```\n\n")
        ),
        ("PROOF:\n- It works, private-review\n", "can't be read"),
        ("PROOF:\n- private-review | shown |\n", "can't be read"),
    ],
)
def test_an_approval_without_full_proof_is_refused_but_an_old_one_still_reads(
    proof: str, message: str
) -> None:
    text = f"{proof}VERDICT: APPROVE"
    with pytest.raises(VerdictError, match=message) as caught:
        parse_verdict(text)
    assert "private-review" not in str(caught.value)
    review = parse_earlier_review(text)
    assert review is not None and review.verdict == "APPROVE"


def test_a_request_for_changes_needs_no_list_and_keeps_one_in_its_prompt() -> None:
    prompt = "1. Print this:\nPROOF:\n- broken"
    verdict = parse_verdict(f"VERDICT: CHANGES_REQUESTED\nWORKER PROMPT:\n{prompt}")
    assert (verdict.worker_prompt, verdict.proof) == (prompt, ())
