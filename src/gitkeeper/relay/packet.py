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
    follow_ups: tuple[str, ...] = ()


def _issue_section(issue: PacketIssue | None) -> str:
    if issue is None:
        return "## Issue\n_No linked issue — check the PR body._"
    return f"## Issue #{issue.number}: {issue.title}\n{issue.body}"


def _numbered_reviews(
    earlier_reviews: tuple[EarlierReview, ...],
) -> tuple[tuple[EarlierReview, int | None], ...]:
    """Each earlier review with its stable Ask label, or None when it is not an ask."""
    numbered: list[tuple[EarlierReview, int | None]] = []
    ask_number = 0
    for review in earlier_reviews:
        if review.worker_prompt:
            ask_number += 1
            numbered.append((review, ask_number))
        else:
            numbered.append((review, None))
    return tuple(numbered)


def earlier_asks(earlier_reviews: tuple[EarlierReview, ...]) -> dict[int, EarlierReview]:
    """The earlier reviews that carry a worker prompt, keyed by the packet's Ask label."""
    return {ask: review for review, ask in _numbered_reviews(earlier_reviews) if ask is not None}


def _earlier_reviews_section(earlier_reviews: tuple[EarlierReview, ...]) -> str:
    if not earlier_reviews:
        return "## Earlier reviews\n_No earlier reviews._"
    lines = ["## Earlier reviews"]
    for review, ask in _numbered_reviews(earlier_reviews):
        head = review.head_sha or "unknown"
        if ask is None:
            lines.append(f"### Earlier review · VERDICT: {review.verdict} · head {head}")
            lines.append("WORKER PROMPT: (none)")
        else:
            lines.append(f"### Ask {ask} · VERDICT: {review.verdict} · head {head}")
            lines.append(
                f"Ask {ask} covers this whole worker prompt (including any numbered items) "
                f"and needs exactly one ASKS line: `{ask}. done`, `{ask}. open` or "
                f"`{ask}. waived`."
            )
            lines.append("WORKER PROMPT:")
            lines.append(review.worker_prompt)
        if review.follow_ups:
            lines.append("Follow-ups already noted (not asks, so they need no ASKS line):")
            lines.extend(f"- {point}" for point in review.follow_ups)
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
