import pytest

from gitkeeper.relay.review_status import (
    CONTEXT,
    MAX_DESCRIPTION,
    ReviewStatus,
    error_status,
    pending_status,
    verdict_status,
)

FILES = "https://github.com/SumukhaK/GitKeeper/pull/7/files"
COMMENT = "https://github.com/SumukhaK/GitKeeper/pull/7#issuecomment-1"


def test_the_context_is_the_name_a_ruleset_requires():
    assert CONTEXT == "gitkeeper/review"


def test_pending_links_to_the_files_tab():
    assert pending_status(FILES) == ReviewStatus("pending", "GitKeeper is reviewing", FILES)


def test_approval_summarises_the_first_line_of_the_review():
    review = "## Review\n\n**Meets** every criterion.\nSecond line.\n\nVERDICT: APPROVE"
    status = verdict_status(True, review, None, COMMENT)
    assert status == ReviewStatus("success", "Approved: Meets every criterion.", COMMENT)


def test_approval_without_prose_still_says_approved():
    status = verdict_status(True, "VERDICT: APPROVE", None, COMMENT)
    assert status.description == "Approved"


@pytest.mark.parametrize(
    ("review", "count", "description"),
    [
        ("Meets it.", 2, "Approved, 2 follow-ups: Meets it."),
        ("FOLLOW-UPS:\n- Rename x.", 1, "Approved, 1 follow-up: Rename x."),
        ("VERDICT: APPROVE", 1, "Approved, 1 follow-up"),
    ],
)
def test_an_approval_counts_its_follow_ups(review, count, description):
    status = verdict_status(True, review, None, COMMENT, follow_ups=count)
    assert (status.state, status.description) == ("success", description)


def test_the_reason_keeps_no_lone_backtick():
    prompt = "In `src/gitkeeper/__main__.py`, accept `--version`."
    status = verdict_status(False, "", prompt, COMMENT)
    said = "Changes requested: In src/gitkeeper/__main__.py, accept --version."
    assert status.description == said


def test_changes_requested_gives_the_first_instruction_as_the_reason():
    status = verdict_status(False, "Two fixes.", "\n1. Stop the host.\n2. Add a test.", COMMENT)
    assert status == ReviewStatus("failure", "Changes requested: Stop the host.", COMMENT)


def test_error_names_the_reason():
    assert error_status("review_unreadable", FILES) == ReviewStatus(
        "error", "Review did not finish: review_unreadable", FILES
    )


@pytest.mark.parametrize("approved", [True, False])
def test_long_summaries_are_cut_to_the_github_limit(approved):
    line = "word " * 80
    status = verdict_status(approved, line, line, COMMENT)
    assert len(status.description) == MAX_DESCRIPTION == 140
    assert status.description.endswith("...")


def test_error_reasons_are_cut_to_the_github_limit():
    assert len(error_status("x" * 300, FILES).description) == MAX_DESCRIPTION
