"""The gitkeeper/review commit status GitKeeper posts on the commit it reviews."""

import re
from dataclasses import dataclass
from typing import Literal

CONTEXT = "gitkeeper/review"
MAX_DESCRIPTION = 140
_FORMATTING = "*_>#"
_LIST_MARKER = re.compile(r"^(?:\d+[.)]|[-*+])\s+")


@dataclass(frozen=True)
class ReviewStatus:
    state: Literal["pending", "success", "failure", "error"]
    description: str
    target_url: str


def files_url(repository: str, number: int) -> str:
    return f"https://github.com/{repository}/pull/{number}/files"


def _fit(text: str) -> str:
    if len(text) <= MAX_DESCRIPTION:
        return text
    return text[: MAX_DESCRIPTION - 3].rstrip() + "..."


def _first_line(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "VERDICT:", "FOLLOW-UPS:", "```")):
            continue
        # A backtick can stand inside a word, such as `x.py`, with a comma after it.
        words = _LIST_MARKER.sub("", stripped).replace("`", "").split()
        return " ".join(word.strip(_FORMATTING) for word in words if word.strip(_FORMATTING))
    return ""


def pending_status(target_url: str) -> ReviewStatus:
    return ReviewStatus("pending", "GitKeeper is reviewing", target_url)


def verdict_status(
    approved: bool,
    review: str,
    worker_prompt: str | None,
    target_url: str,
    *,
    follow_ups: int = 0,
) -> ReviewStatus:
    if approved:
        summary = _first_line(review)
        approval = "Approved"
        if follow_ups:
            approval += f", {follow_ups} follow-up{'' if follow_ups == 1 else 's'}"
        description = f"{approval}: {summary}" if summary else approval
        return ReviewStatus("success", _fit(description), target_url)
    reason = _first_line(worker_prompt or "") or "see the review comment"
    return ReviewStatus("failure", _fit(f"Changes requested: {reason}"), target_url)


def error_status(reason: str, target_url: str) -> ReviewStatus:
    return ReviewStatus("error", _fit(f"Review did not finish: {reason}"), target_url)
