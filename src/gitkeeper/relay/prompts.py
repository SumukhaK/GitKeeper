"""Build ready-to-copy worker prompts from already-fetched repository data."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

_WORKER_PROMPT = "<WORKER PROMPT from the reviewer's verdict block>"
_OPEN_ASKS = "Earlier asks that are still open:\n"
_FILLED = {_WORKER_PROMPT: "(.*)", "<PR_NUMBER>": r"\d+", "<BRANCH>": r"[^\n]+"}
_ASK = re.compile(r"^Ask \d+(?: \([^)\n]*\))?:", re.MULTILINE)
_POINT = re.compile(r"^\d+[.)]\s+", re.MULTILINE)

# Every run gets the rule from here: a watched repository's own prompts may be older or missing.
PROVE_IT = (
    "**Prove it works.** Before you call this done, check the real thing: run what you changed "
    "and read what it really does. A test against a stand-in, a clean compile or your own summary "
    "is not enough on its own. Under `## Verification`, put the exact command and the output it "
    "printed. For everything you could not check on the real thing, add a line "
    "`Not proven: <what, and why>`. Never write that something works when you did not see it work."
    "\n\n"
    "Two kinds of change need one more line there, at the start of a line and spelled as here, "
    "because the repository's checks may look for it:\n\n"
    "- A file that draws a screen: `Compared with: <design picture or popup>, <what differs>`. If "
    "you could not look at it: `Compared with: nothing, <why>`. If no screen looks different: "
    "`No screen change: <reason>`.\n"
    "- A file that starts another program or reads its output: `Real run: <where>`, with the real "
    "program's command and output in a fenced block right below it. If you could not run it: "
    "`No real run: <reason>`.\n\n"
    "Never name a comparison or a run that you did not make."
)
PROOF_REVIEW = (
    "**Prove it works.** Approve only if the packet shows the change working on the real thing: a "
    "command with its output, not a claim. For a change in how another program is started or read, "
    "that is output from the real program; a stand-in is not enough. If proof is missing that the "
    "worker could have given, request changes and ask for exactly that proof. Missing proof is "
    "never a follow-up, and you cannot waive it as the owner. If only a person can check it, such "
    "as how a screen looks, or the worker could not reach the real program and says why in a "
    "`Not proven:` line, you may approve, but start your review with a line "
    "`Owner check before merging: <what to look at or run>`. A `Not proven:` line about something "
    "the worker could have run is missing proof. A change to documents or tests only needs its own "
    "checks.\n\n"
    "An approval needs a `PROOF:` list, before any `ASKS:` list and the verdict, with one line for "
    "each acceptance criterion, or for each earlier ask when a Re-review scope section limits the "
    "review:\n\n"
    "PROOF:\n"
    "- <criterion> | shown | <the command, output or picture in the packet>\n"
    "- <criterion> | missing | <what is needed>\n\n"
    "When an `Owner check before merging:` line names a criterion, leave it out of the list. "
    "GitKeeper refuses an approval without this list or with a `missing` line, so request changes "
    "when something is missing."
)


@dataclass(frozen=True)
class CiFailure:
    check_name: str
    annotations: tuple[str, ...]
    summary: str
    log_excerpt: str = ""

    def __post_init__(self) -> None:
        if not self.check_name.strip():
            raise ValueError("check_name is required")
        if any(
            not isinstance(annotation, str) or not annotation.strip()
            for annotation in self.annotations
        ):
            raise ValueError("annotations must contain non-empty strings")
        if not self.summary.strip():
            raise ValueError("summary is required")


def _require(name: str, value: object) -> None:
    if value is None or (isinstance(value, str) and not value.strip()) or value == ():
        raise ValueError(f"{name} is required")


def changes_prompt(
    template: str,
    *,
    pr_number: int,
    branch: str,
    worker_prompt: str,
    open_asks: tuple[str, ...] = (),
) -> str:
    _require("template", template)
    _require("pr_number", pr_number)
    _require("branch", branch)
    _require("worker_prompt", worker_prompt)
    if any(not isinstance(ask, str) or not ask.strip() for ask in open_asks):
        raise ValueError("open_asks must contain non-empty strings")
    result = template.replace("<PR_NUMBER>", str(pr_number)).replace("<BRANCH>", branch)
    asks_text = ""
    if open_asks:
        asks_text = _OPEN_ASKS + "\n\n".join(ask.strip() for ask in open_asks)
    if _WORKER_PROMPT in template:
        replacement = worker_prompt + (f"\n\n{asks_text}" if asks_text else "")
        return result.replace(_WORKER_PROMPT, replacement)
    return result + (f"\n\n{asks_text}" if asks_text else "")


def points(review: str) -> list[str]:
    """The numbered points of a review, or all of it as one point."""
    first, *numbered = _POINT.split(review)
    return [text for part in numbered or [first] if (text := " ".join(part.split()))]


def asked_points(prompt: str, templates: Mapping[str, str]) -> list[str]:
    """What a changes_prompt() asks for: the review's points and those of earlier open asks."""
    template = templates.get("changes", "")
    parts = re.split(f"({'|'.join(map(re.escape, _FILLED))})", template)
    filled = re.fullmatch(
        "".join(_FILLED.get(part) or re.escape(part) for part in parts), prompt, re.DOTALL
    )
    # The template has numbered steps of its own, which nobody asked for.
    asked = filled[1] if filled and _WORKER_PROMPT in template else prompt
    review, _, earlier = asked.partition(_OPEN_ASKS)
    return [point for ask in (review, *_ASK.split(earlier)) for point in points(ask)]


def _failure_section(failure: CiFailure) -> str:
    annotation_lines = [
        line for annotation in failure.annotations for line in annotation.splitlines()
    ]
    if len(annotation_lines) > 20:
        annotation_lines = annotation_lines[:20]
    annotations = "\n".join(f"- {line}" for line in annotation_lines)
    summary = failure.summary[:4_000]
    section = f"### {failure.check_name}\n{annotations}\n\nSummary:\n{summary}"
    if failure.log_excerpt.strip():
        section += f"\n\nFrom the job log:\n```\n{failure.log_excerpt.strip()}\n```"
    return section


def ci_fix_prompt(
    *,
    pr_number: int,
    branch: str,
    failures: tuple[CiFailure, ...],
    attempt: int,
    max_attempts: int,
) -> str:
    _require("pr_number", pr_number)
    _require("branch", branch)
    _require("failures", failures)
    _require("attempt", attempt)
    _require("max_attempts", max_attempts)
    failure_text = "\n\n".join(_failure_section(failure) for failure in failures)
    return (
        f"You are a worker agent on PR #{pr_number}, branch `{branch}`. "
        f"This is CI-fix attempt {attempt} of {max_attempts}.\n\n"
        f"Fix the failing checks below:\n\n{failure_text}\n\n"
        "First reproduce the failure with a test, then make the least fix that passes it. "
        "Run the full test suite and linters. Update the PR's Verification section with "
        "fresh proof, push to the same branch, and reply on the PR point by point. "
        "Do not create a new branch or PR. **Stop.**"
    )


def task_prompt(
    template: str,
    *,
    issue_number: int,
    issue_title: str,
    issue_body: str,
    base_branch: str = "main",
) -> str:
    _require("template", template)
    _require("issue_number", issue_number)
    _require("issue_title", issue_title)
    _require("issue_body", issue_body)
    _require("base_branch", base_branch)
    if "<BASE_BRANCH>" not in template:
        # Older project templates name no base; say it so work lands on the right branch.
        template += (
            f"\n\nBase branch: `{base_branch}`. Create your branch from the latest "
            f"`{base_branch}` and open the PR into `{base_branch}`, whatever the steps above say.\n"
        )
    result = (
        template.replace("<ISSUE_NUMBER>", str(issue_number))
        .replace("<BASE_BRANCH>", base_branch)
        .replace("<ISSUE_TITLE>", issue_title)
        .replace("<ISSUE_BODY>", issue_body)
    )
    return result.replace(
        "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>",
        issue_body,
    )


def autopilot_review_addendum() -> str:
    return (
        "You are reviewing under GitKeeper autopilot, so you are also the owner. "
        'Decide every "For the owner" item yourself, state each decision in your review, '
        "and never leave one open. The review packet is packet.md in your working folder; "
        "review the pull request it describes and end your reply with the verdict block. If the "
        "packet starts with a Re-review scope section, that section decides what may block.\n\n"
        f"{PROOF_REVIEW}"
    )


def autopilot_push_addendum(branch: str) -> str:
    _require("branch", branch)
    return (
        "You are fixing under GitKeeper autopilot. Commit on this branch and push with "
        f"`git push origin HEAD:{branch}`; never push to another branch, never "
        "force-push, never merge.\n\n"
        f"{PROVE_IT}\n\n"
        "While you work, run only the tests your change touches. Run the full test suite and the "
        "linters once, at the end.\n\n"
        "Write the pull request's description and your reply to files, and send them with "
        "`gh pr edit <number> --body-file <file>` and `gh pr comment <number> --body-file <file>`. "
        "Read the description back once with `gh pr view <number> --json body`. Never pass `@path` "
        "as the text: GitHub stores it as is.\n\n"
        "If the fix cannot fit the pull request's limit on changed lines, push nothing and end "
        "your reply with this one line, in plain text: `BLOCKED: size_cap <measured>/<limit>`. "
        "Both are whole numbers of changed lines, never of files."
    )


def builder_addendum(branch: str, base_branch: str, *, resumed: bool = False) -> str:
    """The one set of git rules for a build; it replaces the task prompt's branch and PR steps."""
    _require("branch", branch)
    _require("base branch", base_branch)
    rules = (
        "## You run inside GitKeeper\n\n"
        "These rules replace any step above about creating a branch or opening a pull request.\n\n"
        f"- `{branch}` is already checked out here, cut from `{base_branch}`. Commit on it.\n"
        "- Do not push, merge or open a pull request. GitKeeper does that after you stop.\n"
        "- Nobody can answer questions during this run. If the issue is ambiguous, take the "
        "simplest reading and say which one you took.\n"
        "- End your reply with the text of the pull request: a `## What changed` section, then a "
        "`## Verification` section with the commands you ran, their output, and anything you "
        "could not check.\n\n"
        f"{PROVE_IT}"
    )
    if not resumed:
        return rules
    return (
        f"{rules}\n\nAn earlier run was cut off before it finished. Its unfinished work is in this "
        "folder. Read `git status` and `git diff` first, then carry on from there."
    )
