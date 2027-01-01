from pathlib import Path

import pytest

from gitkeeper.relay.prompts import (
    PROOF_REVIEW,
    PROVE_IT,
    CiFailure,
    asked_points,
    autopilot_push_addendum,
    autopilot_review_addendum,
    builder_addendum,
    changes_prompt,
    ci_fix_prompt,
    task_prompt,
)

PROMPTS = Path(__file__).parents[2] / "prompts"


def test_changes_prompt_fills_real_template_and_preserves_unknown_placeholders() -> None:
    template = (
        (PROMPTS / "changes.md")
        .read_text(encoding="utf-8")
        .replace(
            "PR #<PR_NUMBER> (branch `<BRANCH>`)",
            "PR #<PR_NUMBER> on branch `<BRANCH>` <UNCHANGED>",
        )
    )
    worker_prompt = "1. Fix the parser.\n2. Run the tests."

    result = changes_prompt(
        template,
        pr_number=79,
        branch="feature/r5-review-packet-builder",
        worker_prompt=worker_prompt,
    )

    assert "PR #79 on branch `feature/r5-review-packet-builder` <UNCHANGED>" in result
    assert "1. Check out `feature/r5-review-packet-builder`" in result
    assert f"\n\n{worker_prompt}\n\nDo this:" in result
    assert "<PR_NUMBER>" not in result
    assert "<BRANCH>" not in result
    assert "<WORKER PROMPT from the reviewer's verdict block>" not in result
    assert "<UNCHANGED>" in result


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("template", ""),
        ("pr_number", None),
        ("branch", ""),
        ("worker_prompt", ""),
    ],
)
def test_changes_prompt_rejects_missing_required_inputs(field: str, value: object) -> None:
    arguments = {
        "template": "PR #<PR_NUMBER> branch <BRANCH>\n<WORKER PROMPT from reviewer>",
        "pr_number": 59,
        "branch": "feature/r6",
        "worker_prompt": "Fix it.",
    }
    arguments[field] = value

    with pytest.raises(ValueError, match=field):
        changes_prompt(**arguments)


def test_changes_prompt_leaves_worker_line_untouched_when_template_omits_it() -> None:
    result = changes_prompt(
        "Review PR #<PR_NUMBER> on <BRANCH>.",
        pr_number=59,
        branch="feature/r6",
        worker_prompt="Fix it.",
    )

    assert result == "Review PR #59 on feature/r6."


def test_task_prompt_fills_real_template_and_preserves_unknown_placeholders() -> None:
    template = (PROMPTS / "task.md").read_text(encoding="utf-8")
    issue_body = "Build the prompts.\n\n- Preserve ordering."

    result = task_prompt(
        template,
        issue_number=59,
        issue_title="R6: Worker prompt builders",
        issue_body=issue_body,
    )

    assert "issue #59: R6: Worker prompt builders" in result
    assert f"{issue_body}\n\nDo this, in order:" in result
    assert "<feature|bugfix|upkeep>" in result
    assert "Closes #59" in result
    assert "<ISSUE_NUMBER>" not in result
    assert "<ISSUE_TITLE>" not in result
    assert (
        "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>"
        not in result
    )


def test_task_prompt_names_the_integration_branch_for_branch_and_pr() -> None:
    template = (PROMPTS / "task.md").read_text(encoding="utf-8")

    result = task_prompt(
        template,
        issue_number=27,
        issue_title="AT-08",
        issue_body="Body",
        base_branch="develop",
    )

    assert "from the latest `develop`" in result
    assert "PR into `develop`" in result
    assert "`main`" not in result
    assert "<BASE_BRANCH>" not in result


def test_task_prompt_without_the_placeholder_states_the_base_branch() -> None:
    result = task_prompt(
        "Branch from the latest `main`.",
        issue_number=1,
        issue_title="T",
        issue_body="B",
        base_branch="develop",
    )

    assert result.startswith("Branch from the latest `main`.")
    assert "open the PR into `develop`" in result


def test_task_prompt_rejects_an_empty_base_branch() -> None:
    with pytest.raises(ValueError, match="base_branch"):
        task_prompt(
            "<BASE_BRANCH>", issue_number=1, issue_title="T", issue_body="B", base_branch=""
        )


def test_task_prompt_preserves_similarly_prefixed_unknown_placeholder() -> None:
    template = (
        "#<ISSUE_NUMBER>: <ISSUE_TITLE>\n"
        "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>\n"
        "<ISSUE_BODY — unexpected>"
    )

    result = task_prompt(
        template,
        issue_number=59,
        issue_title="R6",
        issue_body="Build the prompts.",
    )

    assert "<ISSUE_BODY — unexpected>" in result
    assert (
        "<ISSUE_BODY — goal, acceptance criteria, files likely to change, expected proof>"
        not in result
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("template", ""),
        ("issue_number", None),
        ("issue_title", ""),
        ("issue_body", ""),
    ],
)
def test_task_prompt_rejects_missing_required_inputs(field: str, value: object) -> None:
    arguments = {
        "template": "Issue #<ISSUE_NUMBER>: <ISSUE_TITLE>\n<ISSUE_BODY — goal>",
        "issue_number": 59,
        "issue_title": "R6",
        "issue_body": "Build prompts.",
    }
    arguments[field] = value

    with pytest.raises(ValueError, match=field):
        task_prompt(**arguments)


def test_ci_fix_prompt_lists_failures_with_annotations_and_summaries() -> None:
    prompt = ci_fix_prompt(
        pr_number=59,
        branch="feature/r6-worker-prompt-builders-changes-ci",
        failures=(
            CiFailure(
                check_name="Python checks",
                annotations=("test_prompts.py:1: expected True", "another failure"),
                summary="The prompt builder is missing.",
            ),
            CiFailure(check_name="Ruff", annotations=(), summary="Lint failed."),
        ),
        attempt=2,
        max_attempts=3,
    )

    assert "PR #59" in prompt
    assert "branch `feature/r6-worker-prompt-builders-changes-ci`" in prompt
    assert "attempt 2 of 3" in prompt
    assert "### Python checks" in prompt
    assert "test_prompts.py:1: expected True" in prompt
    assert "another failure" in prompt
    assert "The prompt builder is missing." in prompt
    assert "### Ruff" in prompt
    assert "Lint failed." in prompt
    assert prompt.index("### Python checks") < prompt.index("### Ruff")
    assert "reproduce" in prompt.lower()
    assert "test" in prompt.lower()
    assert "push to the same branch" in prompt.lower()
    assert "stop" in prompt.lower()
    assert prompt.rstrip().endswith("**Stop.**")


def test_ci_fix_prompt_caps_each_check_at_twenty_annotations() -> None:
    annotations = tuple(f"annotation {number}" for number in range(25))

    prompt = ci_fix_prompt(
        pr_number=59,
        branch="feature/r6",
        failures=(CiFailure("Python checks", annotations, "Fix the tests."),),
        attempt=1,
        max_attempts=3,
    )

    for number in range(20):
        assert f"annotation {number}" in prompt
    for number in range(20, 25):
        assert f"annotation {number}" not in prompt


def test_ci_fix_prompt_caps_annotation_multiline_text_at_twenty_lines() -> None:
    annotations = ("\n".join(f"line {number}" for number in range(25)),)

    prompt = ci_fix_prompt(
        pr_number=59,
        branch="feature/r6",
        failures=(CiFailure("Python checks", annotations, "Fix the tests."),),
        attempt=1,
        max_attempts=3,
    )

    for number in range(20):
        assert f"line {number}" in prompt
    for number in range(20, 25):
        assert f"line {number}" not in prompt


def test_ci_fix_prompt_caps_each_summary_at_four_thousand_characters() -> None:
    summary = "s" * 4_001

    prompt = ci_fix_prompt(
        pr_number=59,
        branch="feature/r6",
        failures=(CiFailure("Python checks", (), summary),),
        attempt=1,
        max_attempts=3,
    )

    assert "s" * 4_000 in prompt
    assert "s" * 4_001 not in prompt


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pr_number", None),
        ("branch", ""),
        ("failures", ()),
        ("attempt", None),
        ("max_attempts", None),
    ],
)
def test_ci_fix_prompt_rejects_missing_required_inputs(field: str, value: object) -> None:
    arguments = {
        "pr_number": 59,
        "branch": "feature/r6",
        "failures": (CiFailure("Python checks", (), "Fix the tests."),),
        "attempt": 1,
        "max_attempts": 3,
    }
    arguments[field] = value

    with pytest.raises(ValueError, match=field):
        ci_fix_prompt(**arguments)


@pytest.mark.parametrize(
    ("check_name", "annotations", "summary"),
    [
        ("", (), "Failed."),
        ("Python checks", (None,), "Failed."),
        ("Python checks", (), ""),
    ],
)
def test_ci_fix_prompt_rejects_missing_failure_fields(
    check_name: str, annotations: tuple[object, ...], summary: str
) -> None:
    with pytest.raises(ValueError):
        CiFailure(check_name, annotations, summary)


def test_autopilot_review_addendum_says_where_the_packet_is() -> None:
    text = autopilot_review_addendum()
    assert "The review packet is packet.md in your working folder" in text
    assert "attached" not in text


def test_every_run_carries_the_rule_to_prove_it_works() -> None:
    assert PROVE_IT in builder_addendum("feature/x", "develop")
    assert PROVE_IT in builder_addendum("feature/x", "develop", resumed=True)
    assert PROVE_IT in autopilot_push_addendum("feature/x")
    assert "`Not proven: <what, and why>`" in PROVE_IT

    assert PROOF_REVIEW in autopilot_review_addendum()
    assert "a stand-in is not enough" in PROOF_REVIEW
    assert "Missing proof is never a follow-up" in PROOF_REVIEW
    assert "`Owner check before merging: <what to look at or run>`" in PROOF_REVIEW
    honest = "`Not proven:` line about something the worker could have run is missing proof"
    assert honest in PROOF_REVIEW


def test_the_review_prompt_says_what_is_not_proof() -> None:
    review = " ".join((PROMPTS / "review.md").read_text(encoding="utf-8").split())
    assert "A test against a stand-in is not proof that the real program works" in review
    assert "Missing proof blocks" in review


def test_the_review_prompt_and_the_addendum_describe_the_proof_list() -> None:
    for text in ((PROMPTS / "review.md").read_text(encoding="utf-8"), autopilot_review_addendum()):
        assert "PROOF:\n- <criterion> | shown | <the command, output or picture" in text
        assert "- <criterion> | missing | <what is needed>\n" in text
        assert text.index("PROOF:\n") < text.rindex("request changes")
        assert "leave it out of the list" in " ".join(text.split())


def test_autopilot_push_addendum_fills_the_branch_into_the_push_rules() -> None:
    text = autopilot_push_addendum("feature/at-06-hosting-screen")

    assert "git push origin HEAD:feature/at-06-hosting-screen" in text
    assert "never push to another branch" in text
    assert "never force-push" in text
    assert "never merge" in text
    assert "`BLOCKED: size_cap <measured>/<limit>`" in text
    assert "Both are whole numbers of changed lines, never of files." in text


def test_autopilot_push_addendum_sends_the_description_from_a_file() -> None:
    text = autopilot_push_addendum("feature/x")

    assert "While you work, run only the tests your change touches." in text
    assert "Run the full test suite and the linters once, at the end." in text
    assert "Write the pull request's description and your reply to files" in text
    assert "`gh pr edit <number> --body-file <file>`" in text
    assert "`gh pr comment <number> --body-file <file>`" in text
    assert "Read the description back once with `gh pr view <number> --json body`." in text
    assert "Never pass `@path` as the text" in text


@pytest.mark.parametrize("branch", ["", "   ", None])
def test_autopilot_push_addendum_rejects_missing_branch(branch: object) -> None:
    with pytest.raises(ValueError, match="branch"):
        autopilot_push_addendum(branch)


def test_ci_fix_prompt_shows_the_log_excerpt_of_each_check() -> None:
    prompt = ci_fix_prompt(
        pr_number=36,
        branch="feature/at-08",
        failures=(
            CiFailure(
                "Android CI",
                ("Process completed with exit code 1.",),
                "Check Android CI failed.",
                log_excerpt="AdbdRecoveryTest > p10 FAILED\n    java.lang.AssertionError: boom",
            ),
        ),
        attempt=1,
        max_attempts=3,
    )
    assert "From the job log:\n```\nAdbdRecoveryTest > p10 FAILED\n" in prompt
    assert "java.lang.AssertionError: boom\n```" in prompt


def test_builder_addendum_tells_a_resumed_worker_to_carry_on() -> None:
    fresh = builder_addendum("feature/x", "develop")
    resumed = builder_addendum("feature/x", "develop", resumed=True)

    assert "cut off" not in fresh and resumed.startswith(fresh)
    added = resumed.removeprefix(fresh)
    assert "An earlier run was cut off" in added and "unfinished work is in this folder" in added
    assert "`git status`" in added and "`git diff`" in added and "carry on" in added


@pytest.mark.parametrize(
    "template",
    [
        (PROMPTS / "changes.md").read_text(encoding="utf-8"),
        "1. Pull <BRANCH>.\n<WORKER PROMPT from the reviewer's verdict block>\n1. Push <BRANCH>.\n",
    ],
    ids=["ours", "a repository's own"],
)
def test_asked_points_are_the_reviews_and_not_the_templates_steps(template) -> None:
    def asked(worker_prompt, *open_asks):
        prompt = changes_prompt(
            template, pr_number=7, branch="b", worker_prompt=worker_prompt, open_asks=open_asks
        )
        return asked_points(prompt, {"changes": template})

    assert asked("Fix the\nparser.") == ["Fix the parser."]
    review = "Please fix:\n1. The parser,\n   in full.\n2) A test.\n3. The docs."
    points = ["The parser, in full.", "A test.", "The docs."]
    assert asked(review) == points
    earlier = (
        "Ask 1 (reviewed head abc):\n1. A name.\n2. A type.",
        "Ask 2 (reviewed head d):\nOld",
    )
    assert asked(review, *earlier) == [*points, "A name.", "A type.", "Old"]
