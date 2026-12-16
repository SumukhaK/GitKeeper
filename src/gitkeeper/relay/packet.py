"""Build a deterministic review packet from already-fetched GitHub data."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PacketPr:
    number: int
    title: str
    body: str
    head_sha: str
    url: str


@dataclass(frozen=True)
class PacketIssue:
    number: int
    title: str
    body: str


@dataclass(frozen=True)
class EarlierReview:
    verdict: str
    head_sha: str
    worker_prompt: str | None


def _issue_section(issue: PacketIssue | None) -> str:
    if issue is None:
        return "## Issue\n_No linked issue — check the PR body._"
    return f"## Issue #{issue.number}: {issue.title}\n{issue.body}"


def _earlier_reviews_section(earlier_reviews: tuple[EarlierReview, ...]) -> str:
    if not earlier_reviews:
        return "## Earlier reviews\n_No earlier reviews._"
    lines = ["## Earlier reviews"]
    ask_number = 0
    for index, review in enumerate(earlier_reviews, start=1):
        head = review.head_sha or "unknown"
        if review.worker_prompt:
            ask_number += 1
            lines.append(
                f"### Earlier review {index} · Ask {ask_number} · "
                f"VERDICT: {review.verdict} · head {head}"
            )
            lines.append("WORKER PROMPT:")
            lines.append(review.worker_prompt)
        else:
            lines.append(f"### Earlier review {index} · VERDICT: {review.verdict} · head {head}")
            lines.append("WORKER PROMPT: (none)")
    return "\n".join(lines)


def _truncate_diff(diff: str, max_chars: int, url: str) -> tuple[str, str | None]:
    if len(diff) <= max_chars:
        return diff, None

    shown = diff[:max_chars]
    line_boundary = shown.rfind("\n") + 1
    if line_boundary:
        shown = shown[:line_boundary].rstrip("\n")
    else:
        next_newline = diff.find("\n", max_chars)
        shown = diff if next_newline == -1 else diff[:next_newline]
    notice = (
        f"[diff truncated: {len(shown)} of {len(diff)} characters shown — "
        f"review the rest on GitHub: {url}/files]"
    )
    return shown, notice


def _fence_for(text: str) -> str:
    """A backtick fence longer than any backtick run in text, so no line inside can close it."""
    longest = max((len(run) for run in re.findall(r"`{3,}", text)), default=2)
    return "`" * (longest + 1)


def build_review_packet(
    *,
    review_prompt: str,
    pr: PacketPr,
    issue: PacketIssue | None,
    checks: tuple[tuple[str, str], ...],
    diff: str,
    earlier_reviews: tuple[EarlierReview, ...] = (),
    max_diff_chars: int = 60_000,
) -> str:
    """Insert or append the review packet without fetching or altering source data."""
    issue_text = _issue_section(issue)
    pr_text = f"## Pull request #{pr.number}: {pr.title}\n{pr.url} · head {pr.head_sha}\n{pr.body}"
    checks_text = "## CI results\n" + "\n".join(
        f"- {name}: {conclusion}" for name, conclusion in checks
    )
    earlier_text = _earlier_reviews_section(earlier_reviews)
    shown_diff, truncation_notice = _truncate_diff(diff, max_diff_chars, pr.url)
    fence = _fence_for(shown_diff)
    diff_text = f"## Diff\n{fence}diff\n{shown_diff}\n{fence}"
    if truncation_notice is not None:
        diff_text += f"\n{truncation_notice}"
    packet = "\n\n".join((issue_text, pr_text, checks_text, earlier_text, diff_text))

    placeholder = "<REVIEW PACKET>"
    if placeholder in review_prompt:
        return review_prompt.replace(placeholder, packet)
    separator = "\n" if review_prompt.endswith("\n") else "\n\n"
    return review_prompt + separator + packet
