"""Parse the strict verdict block at the end of a reviewer reply."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from gitkeeper.relay.packet import EarlierReview

_GITKEEPER_BYLINE = re.compile(
    r"^GitKeeper (?:autopilot )?review · [^\n]+ · ([0-9a-f]{40}|[0-9a-f]{64})\s*$",
    re.MULTILINE,
)
_ASKS_HEADER = "ASKS:"
_FOLLOW_UPS_HEADER = "FOLLOW-UPS:"
_PROOF_HEADER = "PROOF:"
_BLOCK_STARTS = (_ASKS_HEADER, _FOLLOW_UPS_HEADER, _PROOF_HEADER, "VERDICT:", "WORKER PROMPT:")
_LIST_MARKER = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_ASK_STATUS = re.compile(r"^(done|open|waived)\b", re.IGNORECASE)
_ASK_PREFIX = re.compile(
    r"^(?:[-*+]\s+)?(?:ask\s+)?(?:(\d+)(?:\s*[.):\-–—]\s*|\s+))?", re.IGNORECASE
)


@dataclass(frozen=True)
class Proof:
    """One line of an approval's PROOF list: what proved a criterion, or what is missing."""

    criterion: str
    shown: bool
    evidence: str


@dataclass(frozen=True)
class Verdict:
    approved: bool
    worker_prompt: str | None
    asks: tuple[tuple[int, str], ...] = ()
    follow_ups: tuple[str, ...] = ()
    proof: tuple[Proof, ...] = ()

    @property
    def open_asks(self) -> tuple[int, ...]:
        return tuple(number for number, status in self.asks if status == "open")


class VerdictError(Exception):
    """A reviewer reply does not contain a valid verdict block."""


_VERDICT_VALUES = {"APPROVE", "CHANGES_REQUESTED"}
_NO_VERDICT = (
    "No verdict found. End the reply with VERDICT: APPROVE, or with "
    "VERDICT: CHANGES_REQUESTED followed by WORKER PROMPT: and the prompt."
)
_FORMATTED_VERDICT = (
    "The verdict line must start with VERDICT: exactly, "
    "without formatting such as **bold**, quotes or headings."
)
_OPEN_ASK = "an earlier ask is still open"
_PROOF_LINE = "- <criterion> | shown | <the command, output or picture that shows it>"
_NO_PROOF = (
    "The PROOF list is missing or empty. Put PROOF: before the verdict, and one line below it "
    f"for each acceptance criterion: {_PROOF_LINE}"
)
_BAD_PROOF = f"A line of the PROOF list can't be read. Write it like this: {_PROOF_LINE}"
_MISSING_PROOF = "Line {} of the PROOF list says that proof is missing. Show it or request changes."
_FORMATTING = "*_#>` "


def _is_fence(line: str) -> bool:
    return line.strip().startswith("```")


def _parse_ask_line(line: str, fallback_number: int) -> tuple[int, str]:
    text = line.strip()
    match = _ASK_PREFIX.match(text)
    number = int(match.group(1)) if match and match.group(1) else fallback_number
    text = text[match.end() :].strip().lstrip(":.-–—) ").strip() if match else text
    status_match = _ASK_STATUS.match(text)
    if not status_match:
        raise VerdictError("ASKS status is unknown.")
    return number, status_match.group(1).lower()


def _find_header(lines: list[str], header: str) -> int | None:
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].strip().startswith(header):
            return index
    return None


def _parse_asks_body(
    lines: list[str], start: int, entries: list[tuple[int, str]], ignored: set[int]
) -> None:
    for index in range(start, len(lines)):
        stripped = lines[index].strip()
        if not stripped:
            if entries:
                break
            ignored.add(index)
            continue
        if _is_fence(stripped):
            ignored.add(index)
            continue
        if stripped.startswith(_BLOCK_STARTS):
            break
        if not entries and stripped.lower() in ("none", "(none)"):
            ignored.add(index)
            continue
        entries.append(_parse_ask_line(stripped, len(entries) + 1))
        ignored.add(index)


def _asks_block(lines: list[str]) -> tuple[tuple[tuple[int, str], ...], set[int]]:
    header_index = _find_header(lines, _ASKS_HEADER)
    if header_index is None:
        return (), set()
    ignored = {header_index}
    entries: list[tuple[int, str]] = []
    header_rest = lines[header_index].strip()[len(_ASKS_HEADER) :].strip()
    if header_rest:
        entries.append(_parse_ask_line(header_rest, 1))
    _parse_asks_body(lines, header_index + 1, entries, ignored)
    return tuple(entries), ignored


def _follow_ups_block(lines: list[str]) -> tuple[tuple[str, ...], set[int]]:
    """The points a review notes without blocking on them, and the lines they take up."""
    header_index = _find_header(lines, _FOLLOW_UPS_HEADER)
    if header_index is None:
        return (), set()
    taken = {header_index}
    points: list[str] = []
    header_rest = lines[header_index].strip()[len(_FOLLOW_UPS_HEADER) :].strip()
    if header_rest:
        points.append(header_rest)
    for index in range(header_index + 1, len(lines)):
        line = lines[index]
        stripped = line.strip()
        if _is_fence(stripped) or stripped.startswith(_BLOCK_STARTS) or (points and not stripped):
            break
        taken.add(index)
        if not stripped:
            continue
        text = _LIST_MARKER.sub("", stripped)
        if points and text == stripped and line[:1].isspace():
            points[-1] += f" {text}"
        else:
            points.append(text)
    if [point.lower().strip("().") for point in points] == ["none"]:
        points = []
    return tuple(points), taken


def _proof_line(text: str) -> Proof:
    cells = [cell.strip() for cell in _LIST_MARKER.sub("", text).strip("| ").split("|")]
    words = [cell.strip(_FORMATTING).lower() for cell in cells]
    at = next((i for i, word in enumerate(words) if i and word in ("shown", "missing")), 0)
    evidence = " | ".join(cells[at + 1 :])
    if not at or not cells[0] or not evidence:
        raise VerdictError(_BAD_PROOF)
    return Proof(" | ".join(cells[:at]), words[at] == "shown", evidence)


def _proof_body(lines: list[str], start: int) -> tuple[tuple[Proof, ...], set[int]]:
    entries: list[str] = []
    taken: set[int] = set()
    for index in range(start, len(lines)):
        line, stripped = lines[index], lines[index].strip()
        empty = not stripped or _is_fence(stripped)
        if stripped.startswith(_BLOCK_STARTS) or (entries and empty):
            break
        taken.add(index)
        if empty:
            continue
        if entries and line[:1].isspace() and not _LIST_MARKER.match(stripped):
            entries[-1] += f" {stripped}"
        else:
            entries.append(stripped)
    return tuple(_proof_line(entry) for entry in entries), taken


def _proof_block(lines: list[str]) -> tuple[tuple[Proof, ...], set[int]]:
    """The PROOF list and the lines it takes up; no lines when there is no list."""
    header_index = _find_header(lines, _PROOF_HEADER)
    if header_index is None:
        return (), set()
    proof, taken = _proof_body(lines, header_index + 1)
    return proof, {header_index, *taken}


def _require_proof(proof: tuple[Proof, ...]) -> None:
    if not proof:
        raise VerdictError(_NO_PROOF)
    missing = [str(number) for number, line in enumerate(proof, 1) if not line.shown]
    if missing:
        raise VerdictError(_MISSING_PROOF.format(", ".join(missing)))


def parse_follow_up_proof(text: str) -> tuple[Proof, ...]:
    """The PROOF list in a follow-up reply, headed or bare; empty when it can't be read."""
    lines = text.splitlines()
    try:
        return _proof_block(lines)[0] or _proof_body(lines, 0)[0]
    except VerdictError:
        return ()


def _starts_bare_ask(text: str) -> bool:
    match = _ASK_PREFIX.match(text)
    return match is not None and (match.group(1) is not None or text[:1] in "-*+")


def _bare_asks(lines: list[str]) -> tuple[tuple[int, str], ...]:
    entries: list[tuple[int, str]] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or _is_fence(stripped):
            continue
        if stripped.startswith(("VERDICT:", "WORKER PROMPT:")):
            break
        if not entries and not _starts_bare_ask(stripped):
            return ()
        entries.append(_parse_ask_line(stripped, len(entries) + 1))
    return tuple(entries)


def parse_follow_up_asks(text: str) -> tuple[tuple[int, str], ...]:
    """The ASKS list in a follow-up reply: headed or a bare numbered list."""
    lines = text.splitlines()
    if _find_header(lines, _ASKS_HEADER) is not None:
        return _asks_block(lines)[0]
    return _bare_asks(lines)


def _approval_is_final(
    lines: list[str], verdict_index: int, in_fence: bool, ignored: set[int]
) -> None:
    fence_closed = not in_fence
    for index in range(verdict_index + 1, len(lines)):
        if index in ignored:
            continue
        stripped = lines[index].strip()
        if not stripped:
            continue
        if not fence_closed and stripped == "```":
            fence_closed = True
            continue
        raise VerdictError("Approval must be the final text.")


def _worker_prompt(lines: list[str], verdict_index: int, in_fence: bool, ignored: set[int]) -> str:
    header_index = verdict_index + 1
    while header_index < len(lines) and not lines[header_index].strip():
        header_index += 1
    if header_index >= len(lines) or lines[header_index].strip() != "WORKER PROMPT:":
        raise VerdictError("Changes requested requires a worker prompt.")

    prompt_lines: list[str] = []
    for index in range(header_index + 1, len(lines)):
        if index in ignored:
            continue
        line = lines[index]
        if in_fence and line.strip() == "```":
            break
        prompt_lines.append(line)

    prompt = "\n".join(prompt_lines).strip()
    if not prompt:
        raise VerdictError("Changes requested requires a worker prompt.")
    return prompt


def _approval_proof(
    lines: list[str], asks: tuple[tuple[int, str], ...], enforce: bool
) -> tuple[tuple[Proof, ...], set[int]]:
    """An approval's PROOF list and its lines; with enforce, refuses what may not be approved."""
    if enforce and any(status == "open" for _number, status in asks):
        raise VerdictError(_OPEN_ASK)
    try:
        proof, taken = _proof_block(lines)
    except VerdictError:
        if enforce:
            raise
        return (), set()
    if enforce:
        _require_proof(proof)
    return proof, taken


def _parse_verdict(text: str, *, enforce_lists: bool) -> Verdict:
    lines = text.splitlines()
    asks, ignored = _asks_block(lines)
    follow_ups, follow_up_lines = _follow_ups_block(lines)
    ignored |= follow_up_lines
    verdicts: list[tuple[int, str, bool]] = []
    in_fence = False

    for index, line in enumerate(lines):
        stripped = line.strip()
        if _is_fence(line):
            in_fence = not in_fence
            continue
        if not stripped.startswith("VERDICT:"):
            continue
        value = stripped.removeprefix("VERDICT:").strip()
        if value not in _VERDICT_VALUES:
            raise VerdictError("Verdict value is unknown.")
        verdicts.append((index, value, in_fence))

    if not verdicts:
        if any(line.strip().lstrip(_FORMATTING).startswith("VERDICT") for line in lines):
            raise VerdictError(_FORMATTED_VERDICT)
        raise VerdictError(_NO_VERDICT)
    if len({value for _, value, _ in verdicts}) > 1:
        raise VerdictError("Verdict values conflict.")

    verdict_index, value, verdict_in_fence = verdicts[-1]
    if value == "APPROVE":
        proof, proof_lines = _approval_proof(lines, asks, enforce_lists)
        _approval_is_final(lines, verdict_index, verdict_in_fence, ignored | proof_lines)
        return Verdict(True, None, asks, follow_ups, proof)
    return Verdict(
        approved=False,
        worker_prompt=_worker_prompt(lines, verdict_index, verdict_in_fence, ignored),
        asks=asks,
        follow_ups=follow_ups,
    )


def parse_verdict(text: str) -> Verdict:
    """Return the last verdict, rejecting ambiguous or malformed replies."""
    return _parse_verdict(text, enforce_lists=True)


def read_reply(text: str) -> Verdict:
    """The verdict of a reply whose ASKS or PROOF list may still be missing."""
    return _parse_verdict(text, enforce_lists=False)


def parse_earlier_review(text: str) -> EarlierReview | None:
    """Read a PR comment as an earlier review, ignoring non-verdict comments."""
    try:
        verdict = _parse_verdict(text, enforce_lists=False)
    except VerdictError:
        return None
    match = _GITKEEPER_BYLINE.search(text)
    return EarlierReview(
        verdict="APPROVE" if verdict.approved else "CHANGES_REQUESTED",
        head_sha=match.group(1) if match else "",
        worker_prompt=verdict.worker_prompt,
        follow_ups=verdict.follow_ups if match else (),
    )


def reviewer_name(comment: str) -> str:
    """The model that a GitKeeper review comment names; empty when the owner recorded it."""
    match = re.search(r"^GitKeeper autopilot review · ([^\n]+) · ", comment, re.MULTILINE)
    return match.group(1) if match else ""


def count_changes_requested(comments: Iterable[str]) -> int:
    """GitKeeper review comments that requested changes, for rebuilding review rounds."""
    count = 0
    for comment in comments:
        if _GITKEEPER_BYLINE.search(comment) is None:
            continue
        review = parse_earlier_review(comment)
        if review is not None and review.verdict == "CHANGES_REQUESTED":
            count += 1
    return count
