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


@dataclass(frozen=True)
class FixChanges:
    """What a pull request gained since the commit its last verdict was about."""

    reviewed_sha: str
    diff: str


_RE_REVIEW_SCOPE = """## Re-review scope
Commit {reviewed} of this pull request was already reviewed. This is a re-review, and these \
rules decide what may block it. Request changes only for:

1. **An open ask.** An earlier ask that is not done.
2. **The fix.** A problem in what changed since that review (see "Changes since the last \
review"), or something those changes broke elsewhere. Changes that only came in from the base \
branch are not part of the fix.
3. **Something serious, anywhere in the pull request,** even if earlier reviews missed it: an \
acceptance criterion that is not met or has no proof, a wrong result, a crash or lost data, a \
security hole or leaked secret, a test or check that was removed, skipped or weakened, or a \
broken rule of this repository. If you are not sure whether a point is serious, it is.

Everything else is a follow-up: naming, wording, style, an extra test case, or a nicer way to do \
something that works, in the fix too. Put those points in this list, before any `ASKS:` list and \
the verdict, and never in the worker prompt:

```
FOLLOW-UPS:
- <file, what to improve>
```

Follow-ups do not block. If only follow-ups are left, approve. Do not repeat a follow-up an \
earlier review already noted."""

_CHANGED_FILES_RULES = """Every file this pull request adds or changes, read whole at the head \
commit above, not at the branch. Look here before saying that something is missing. When a \
function now behaves differently or can raise an error, check every use of it shown here. For a \
file named as not shown, say that you could not check it instead of asking for a change on a \
guess."""

_NOT_SHOWN_NOTE = "Not shown (too large, not text, or GitHub could not give it at this commit):"
# Git puts a name in quotes when it holds a quote, a backslash or a non-English letter.
_DIFF_HEADER = re.compile(r'diff --git (?:a/[^"]+|"a/.+") (?:b/([^"]+)|("b/.+"))')
GIT_QUOTED = '"b/'


def _real_name(quoted: str) -> str:
    """The path in git's quoted form; that form itself if it isn't UTF-8 or has a line break."""
    try:
        name = quoted.encode().decode("unicode_escape").encode("latin-1").decode()[3:-1]
    except UnicodeError:
        return quoted
    return name if name.splitlines() == [name] else quoted


def changed_file_paths(diff: str) -> tuple[str, ...]:
    """New paths of files the diff adds or changes, in diff order; deleted files left out.

    A path that can't be read keeps git's quoted form and starts with GIT_QUOTED.
    """
    blocks: list[list[str]] = []
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
    paths = []
    for block in blocks:
        match = _DIFF_HEADER.fullmatch(block[0])
        if match and not any(line.startswith("deleted file mode ") for line in block):
            paths.append(match[1] or _real_name(match[2]))
    return tuple(dict.fromkeys(paths))


def _not_shown_note(paths: list[str]) -> str:
    return _NOT_SHOWN_NOTE + "".join(f"\n- `{path}`" for path in paths)


def _reading_order(path: str) -> int:
    """Code, then tests, then documents: what the reviewer needs most gets the space."""
    if "tests" in path.split("/")[:-1]:
        return 1
    return 2 if path.lower().endswith((".md", ".rst", ".txt")) else 0


def _changed_files_section(
    files: tuple[tuple[str, str | None], ...], max_file_chars: int, max_section_chars: int
) -> str:
    ordered = sorted(files, key=lambda entry: _reading_order(entry[0]))
    head = f"## Changed files in full\n{_CHANGED_FILES_RULES}"
    shown: list[tuple[str, str]] = []
    omitted: set[str] = set()

    def render() -> str:
        parts = [head, *(block for _, block in shown)]
        not_shown = [path for path, _ in ordered if path in omitted]
        if not_shown:
            parts.append(_not_shown_note(not_shown))
        return "\n\n".join(parts)

    for path, text in ordered:
        if text is None or len(text) > max_file_chars:
            omitted.add(path)
        else:
            fence = _fence_for(text)
            shown.append((path, f"### {path}\n{fence}\n{text}\n{fence}"))
        while shown and len(render()) > max_section_chars:
            omitted.add(shown.pop()[0])
    return render()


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


def _diff_block(title: str, diff: str) -> str:
    fence = _fence_for(diff)
    return f"## {title}\n{fence}diff\n{diff}\n{fence}"


def build_review_packet(
    *,
    review_prompt: str,
    pr: PacketPr,
    issue: PacketIssue | None,
    checks: tuple[tuple[str, str], ...],
    diff: str,
    earlier_reviews: tuple[EarlierReview, ...] = (),
    fix_changes: FixChanges | None = None,
    changed_files: tuple[tuple[str, str | None], ...] = (),
    max_diff_chars: int = 60_000,
    max_file_chars: int = 40_000,
    max_section_chars: int = 80_000,
) -> str:
    """Insert or append the review packet without fetching or altering source data.

    fix_changes narrows a re-review, but only when the reviewer can see both diffs whole.
    """
    issue_text = _issue_section(issue)
    pr_text = f"## Pull request #{pr.number}: {pr.title}\n{pr.url} · head {pr.head_sha}\n{pr.body}"
    checks_text = "## CI results\n" + "\n".join(
        f"- {name}: {conclusion}" for name, conclusion in checks
    )
    earlier_text = _earlier_reviews_section(earlier_reviews)
    shown_diff, truncation_notice = _truncate_diff(diff, max_diff_chars, pr.url)
    diff_text = _diff_block("Diff", shown_diff)
    if truncation_notice is not None:
        diff_text += f"\n{truncation_notice}"
    files_text = _changed_files_section(changed_files, max_file_chars, max_section_chars)
    sections = [issue_text, pr_text, checks_text, earlier_text, files_text, diff_text]
    if (
        fix_changes is not None
        and fix_changes.diff.strip()
        and max(len(diff), len(fix_changes.diff)) <= max_diff_chars
    ):
        sections.insert(0, _RE_REVIEW_SCOPE.format(reviewed=fix_changes.reviewed_sha))
        sections.insert(-1, _diff_block("Changes since the last review", fix_changes.diff))
    packet = "\n\n".join(sections)

    placeholder = "<REVIEW PACKET>"
    if placeholder in review_prompt:
        return review_prompt.replace(placeholder, packet)
    separator = "\n" if review_prompt.endswith("\n") else "\n\n"
    return review_prompt + separator + packet
