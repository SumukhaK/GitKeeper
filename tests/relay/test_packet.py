from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from gitkeeper.relay.packet import (
    EarlierReview,
    PacketIssue,
    PacketPr,
    build_review_packet,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _pr() -> PacketPr:
    return PacketPr(
        number=58,
        title="Add review packet builder",
        body="Implements the packet contract.\n\n## Verification\n\nTests pass.",
        head_sha="0123456789abcdef0123456789abcdef01234567",
        url="https://github.com/SumukhaK/GitKeeper/pull/58",
    )


def _kwargs() -> dict[str, object]:
    return {
        "review_prompt": (
            "Review the pull request below against the linked issue.\n\n<REVIEW PACKET>"
        ),
        "pr": _pr(),
        "issue": PacketIssue(
            number=58,
            title="R5: Review packet builder",
            body="Build the packet.\n\n- Preserve the diff.",
        ),
        "checks": (("Python checks", "passed"), ("No copy-paste", "passed")),
        "diff": "diff --git a/src/packet.py b/src/packet.py\n+packet = True",
    }


def test_builds_deterministic_golden_review_packet() -> None:
    expected = (FIXTURES / "packet_golden.md").read_text(encoding="utf-8").rstrip("\n")

    first = build_review_packet(**_kwargs())
    second = build_review_packet(**_kwargs())

    assert first == second == expected
    assert first.index("## Issue") < first.index("## Pull request")
    assert first.index("## Pull request") < first.index("## CI results")
    assert first.index("## CI results") < first.index("## Diff")


def test_renders_missing_issue_placeholder() -> None:
    kwargs = _kwargs()
    kwargs["issue"] = None

    packet = build_review_packet(**kwargs)

    assert "## Issue\n_No linked issue — check the PR body._" in packet


def test_truncates_diff_at_a_complete_line_with_character_counts() -> None:
    diff = "first line\nsecond line\nthird line\nfourth line"
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = 23

    packet = build_review_packet(**kwargs)

    assert "```diff\nfirst line\nsecond line\n```" in packet
    assert "second line\n[diff truncated:" not in packet
    assert "third line" not in packet
    notice = (
        "[diff truncated: 22 of 45 characters shown — review the rest on GitHub: "
        "https://github.com/SumukhaK/GitKeeper/pull/58/files]"
    )
    assert packet.endswith(notice)


def test_keeps_a_first_line_longer_than_the_limit() -> None:
    long_line = "x" * 100
    diff = f"{long_line}\nsecond line"
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = 20

    packet = build_review_packet(**kwargs)

    assert f"```diff\n{long_line}\n```" in packet
    assert "second line" not in packet
    notice = (
        f"[diff truncated: 100 of {len(diff)} characters shown — review the rest on GitHub: "
        "https://github.com/SumukhaK/GitKeeper/pull/58/files]"
    )
    assert packet.endswith(notice)


def test_does_not_truncate_diff_at_or_below_limit() -> None:
    diff = "diff --git a/src/packet.py b/src/packet.py\n+packet = True"
    assert len(diff) == 57
    kwargs = _kwargs()
    kwargs["diff"] = diff
    kwargs["max_diff_chars"] = len(diff)

    packet = build_review_packet(**kwargs)

    assert "[diff truncated:" not in packet
    assert f"```diff\n{diff}\n```" in packet


def test_appends_packet_when_placeholder_is_missing() -> None:
    kwargs = _kwargs()
    kwargs["review_prompt"] = "Review this PR.\n"

    packet = build_review_packet(**kwargs)

    assert packet.startswith("Review this PR.\n")
    assert "## Issue #58:" in packet
    assert "## Pull request #58:" in packet
    assert "## CI results" in packet
    assert "## Diff" in packet
    assert packet.index("## Issue") < packet.index("## Pull request")
    assert packet.index("## Pull request") < packet.index("## CI results")
    assert packet.index("## CI results") < packet.index("## Diff")
    assert "<REVIEW PACKET>" not in packet


def test_appends_packet_after_existing_text_with_standard_spacing() -> None:
    kwargs = _kwargs()
    kwargs["review_prompt"] = "Review this PR."

    packet = build_review_packet(**kwargs)

    assert packet.startswith("Review this PR.\n\n## Issue #58:")


def test_pr_and_issue_records_are_frozen() -> None:
    pr = _pr()
    issue = kwargs_issue = PacketIssue(58, "R5: Review packet builder", "Build the packet.")

    with pytest.raises(FrozenInstanceError):
        pr.title = "Changed"
    with pytest.raises(FrozenInstanceError):
        issue.title = "Changed"
    with pytest.raises(FrozenInstanceError):
        kwargs_issue.number = 99


def _diff_section(packet: str) -> str:
    return packet[packet.index("## Diff\n") + len("## Diff\n") :]


def test_lists_earlier_reviews_oldest_first_with_verdict_head_and_prompt() -> None:
    first = "1" * 40
    second = "2" * 40
    kwargs = _kwargs()
    kwargs["earlier_reviews"] = (
        EarlierReview(
            verdict="CHANGES_REQUESTED",
            head_sha=first,
            worker_prompt="1. Add the retry test.\n2. Fix the timeout.",
        ),
        EarlierReview(
            verdict="CHANGES_REQUESTED",
            head_sha=second,
            worker_prompt="1. Stop the host when the screen clears.",
        ),
    )

    packet = build_review_packet(**kwargs)

    assert "## Earlier reviews" in packet
    assert "No earlier reviews" not in packet
    assert packet.index("CHANGES_REQUESTED") < packet.index("Stop the host")
    checks = packet.index("## CI results")
    earlier = packet.index("## Earlier reviews")
    diff = packet.index("## Diff")
    assert checks < earlier < diff
    section = packet[earlier:diff]
    assert section.index("APPROVE") == -1
    assert section.index(first) < section.index("Add the retry test")
    assert section.index("Add the retry test") < section.index(second)
    assert section.index(second) < section.index("Stop the host")


def test_says_when_there_are_no_earlier_reviews() -> None:
    packet = build_review_packet(**_kwargs())

    assert "## Earlier reviews\n_No earlier reviews._" in packet


def test_an_approved_earlier_review_shows_its_verdict_and_head_without_a_prompt() -> None:
    sha = "3" * 40
    kwargs = _kwargs()
    kwargs["earlier_reviews"] = (EarlierReview("APPROVE", sha, None),)

    section = build_review_packet(**kwargs).split("## Earlier reviews", 1)[1]

    assert "APPROVE" in section
    assert sha in section
    assert "(none)" in section


@pytest.mark.parametrize(
    ("diff", "fence"),
    [
        ("@@ -1,4 +1,4 @@\n # Title\n ```\n-old\n+new\n ```", "````"),
        ("@@ -1 +1 @@\n-````text\n+````md", "`````"),
        ("diff --git a/src/packet.py b/src/packet.py\n+packet = True", "```"),
    ],
    ids=["context-fence", "four-backtick-run", "no-backticks"],
)
def test_diff_fence_is_longer_than_any_backtick_run_in_the_diff(diff: str, fence: str) -> None:
    kwargs = _kwargs()
    kwargs["diff"] = diff

    section = _diff_section(build_review_packet(**kwargs))

    assert section == f"{fence}diff\n{diff}\n{fence}"
