from datetime import datetime, timezone

import pytest

from gitkeeper.queue.checks import CheckConclusion, CheckResult, CheckState, PullRequestSnapshot

UTC = timezone.utc
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
SHA40 = "a153271a18241b3cf5b9d5ed7025916c6b11e9f8"
OTHER_SHA40 = "b" * 40
REPOSITORY = "SumukhaK/Setu-mobile"


def check_result(**overrides):
    values = {
        "check_id": "lint",
        "check_run_id": "101",
        "head_sha": SHA40,
        "conclusion": CheckConclusion.success,
    }
    values.update(overrides)
    return CheckResult(**values)


def check_state(**overrides):
    values = {
        "head_sha": SHA40,
        "required_check_ids": ("lint", "test"),
        "results": (
            check_result(),
            check_result(check_id="test", check_run_id="102"),
        ),
    }
    values.update(overrides)
    return CheckState(**values)


def snapshot(**overrides):
    values = {
        "repository": REPOSITORY,
        "pr_number": 42,
        "author": "SumukhaK",
        "head_repository": REPOSITORY,
        "head_sha": SHA40,
        "is_open": True,
        "is_draft": False,
        "observed_at": NOW,
    }
    values.update(overrides)
    return PullRequestSnapshot(**values)


def test_check_result_identity_is_trimmed_unique_and_positive_decimal():
    result = check_result(check_id=" lint ", check_run_id=" 101 ")
    assert result.check_id == "lint"
    assert result.check_run_id == "101"
    for run_id in ("", "0", "-1", "+1", "1.0", "abc", None):
        with pytest.raises(ValueError):
            check_result(check_run_id=run_id)
    with pytest.raises(ValueError):
        check_state(results=(check_result(), check_result(check_id="test", check_run_id="101")))
    with pytest.raises(ValueError):
        check_state(results=(check_result(check_id="other"),))


def test_check_ids_are_normalized_and_required_ids_are_unique():
    state = check_state(required_check_ids=(" lint ", "test"))
    assert state.required_check_ids == ("lint", "test")
    for required in ((), ("lint", " lint "), ("",), ("lint", 1)):
        with pytest.raises(ValueError):
            check_state(required_check_ids=required)
    with pytest.raises(ValueError):
        check_result(check_id=" ")


def test_snapshot_preserves_deleted_optional_identities():
    deleted = snapshot(author=None, head_repository=None)
    assert deleted.author is None
    assert deleted.head_repository is None
