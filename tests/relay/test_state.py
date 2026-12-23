from dataclasses import FrozenInstanceError, replace

import pytest

from gitkeeper.relay.state import (
    MAX_CI_ATTEMPTS,
    MAX_REVIEW_ROUNDS,
    Phase,
    PrFacts,
    PrRecord,
    advance,
    block,
    infra_rerun_due,
    merged,
    owner_reset,
    packet_copied,
    verdict_recorded,
)


def record(
    phase: Phase = Phase.ci_pending,
    *,
    head_sha: str = "old",
    review_rounds: int = 0,
    ci_attempts: int = 0,
    reviewed_sha: str | None = None,
    blocked_reason: str | None = None,
) -> PrRecord:
    return PrRecord(
        repository="SumukhaK/GitKeeper",
        number=56,
        head_sha=head_sha,
        phase=phase,
        review_rounds=review_rounds,
        ci_attempts=ci_attempts,
        reviewed_sha=reviewed_sha,
        blocked_reason=blocked_reason,
    )


def facts(
    checks: str = "pending",
    *,
    head_sha: str = "old",
    is_open: bool = True,
    is_merged: bool = False,
    is_draft: bool = False,
    review_rounds: int = 0,
) -> PrFacts:
    return PrFacts(
        repository="SumukhaK/GitKeeper",
        number=56,
        head_sha=head_sha,
        is_open=is_open,
        is_merged=is_merged,
        is_draft=is_draft,
        checks=checks,
        review_rounds=review_rounds,
    )


def test_records_are_frozen() -> None:
    with pytest.raises(FrozenInstanceError):
        record().phase = Phase.done
    with pytest.raises(FrozenInstanceError):
        facts().checks = "passed"


def test_first_seen_accepts_issue_fact_shape() -> None:
    minimal = PrFacts("old", True, False, False, "passed")
    assert advance(None, minimal).phase is Phase.review_needed


@pytest.mark.parametrize("current", [None, record(Phase.ready_to_merge), record(Phase.done)])
@pytest.mark.parametrize("closed", [{"is_open": False}, {"is_merged": True}])
def test_merged_or_closed_pr_is_done(current: PrRecord | None, closed: dict[str, bool]) -> None:
    assert advance(current, facts("passed", **closed)).phase is Phase.done


@pytest.mark.parametrize(
    ("checks", "phase", "attempts"),
    [("pending", Phase.ci_pending, 0), ("passed", Phase.review_needed, 0)],
)
def test_first_seen_pr_without_failure(checks: str, phase: Phase, attempts: int) -> None:
    result = advance(None, facts(checks))
    assert (result.phase, result.ci_attempts) == (phase, attempts)
    assert (result.repository, result.number) == ("SumukhaK/GitKeeper", 56)


@pytest.mark.parametrize(("rounds", "expected"), [(0, 0), (1, 1), (2, 2)])
def test_first_seen_pr_seeds_review_rounds_from_github_history(rounds, expected) -> None:
    result = advance(None, facts("passed", review_rounds=rounds))
    assert result.phase is Phase.review_needed
    assert result.review_rounds == expected


def test_first_seen_pr_with_three_previous_rejections_is_blocked() -> None:
    result = advance(None, facts("passed", review_rounds=3))
    assert result.phase is Phase.blocked
    assert result.review_rounds == 3
    assert result.blocked_reason == "review_rounds_exhausted"


def test_first_seen_pr_with_three_previous_rejections_blocks_despite_ci_failure() -> None:
    result = advance(None, facts("failed", review_rounds=3))
    assert result.phase is Phase.blocked
    assert result.review_rounds == 3
    assert result.ci_attempts == 0
    assert result.blocked_reason == "review_rounds_exhausted"


def test_a_review_rounds_block_survives_a_new_head_until_reset() -> None:
    current = record(Phase.blocked, review_rounds=3, blocked_reason="review_rounds_exhausted")
    result = advance(current, facts("passed", head_sha="new"))
    assert result.phase is Phase.blocked
    assert result.head_sha == "new"
    assert result.review_rounds == 3
    assert result.blocked_reason == "review_rounds_exhausted"


def test_first_seen_ci_failure_counts_first_attempt() -> None:
    result = advance(None, facts("failed"))
    assert (result.phase, result.ci_attempts) == (Phase.ci_failed, 1)


def test_first_seen_infra_failure_blocks() -> None:
    result = advance(None, facts("infra"))
    assert result.phase is Phase.blocked
    assert result.blocked_reason == "ci_infrastructure"


def test_ci_pending_pass_moves_to_review() -> None:
    assert advance(record(), facts("passed")).phase is Phase.review_needed


def test_ci_pending_failure_counts_attempt() -> None:
    result = advance(record(ci_attempts=1), facts("failed"))
    assert (result.phase, result.ci_attempts) == (Phase.ci_failed, 2)


def test_ci_pending_stays_pending_while_checks_run() -> None:
    assert advance(record(), facts("pending")) == record()


def test_fourth_ci_failure_blocks_without_exceeding_cap() -> None:
    result = advance(record(ci_attempts=MAX_CI_ATTEMPTS), facts("failed"))
    assert result.phase is Phase.blocked
    assert result.ci_attempts == MAX_CI_ATTEMPTS
    assert result.blocked_reason == "ci_attempts_exhausted"


@pytest.mark.parametrize("current", [None, *(record(p) for p in Phase if p is not Phase.done)])
def test_missing_checks_block_naming_the_checks(current: PrRecord | None) -> None:
    missing = replace(facts("missing"), missing_checks=("build", "lint"))
    result = advance(current, missing)
    assert result.phase is Phase.blocked
    assert result.blocked_reason == "checks_missing: build, lint"


@pytest.mark.parametrize("phase", [phase for phase in Phase if phase is not Phase.done])
def test_infra_blocks_every_active_phase(phase: Phase) -> None:
    result = advance(record(phase), facts("infra"))
    assert result.phase is Phase.blocked
    assert result.blocked_reason == "ci_infrastructure"


@pytest.mark.parametrize("phase", [Phase.review_needed, Phase.awaiting_verdict])
def test_packet_copy_enters_verdict_wait(phase: Phase) -> None:
    assert packet_copied(record(phase)).phase is Phase.awaiting_verdict


def test_approval_pins_reviewed_head() -> None:
    result = verdict_recorded(record(Phase.awaiting_verdict), approved=True)
    assert result.phase is Phase.ready_to_merge
    assert result.reviewed_sha == "old"


@pytest.mark.parametrize("rounds", [0, 1])
def test_changes_requested_counts_review_round(rounds: int) -> None:
    result = verdict_recorded(record(Phase.awaiting_verdict, review_rounds=rounds), False)
    assert result.phase is Phase.changes_requested
    assert result.review_rounds == rounds + 1


def test_third_changes_requested_blocks() -> None:
    result = verdict_recorded(
        record(Phase.awaiting_verdict, review_rounds=MAX_REVIEW_ROUNDS - 1), False
    )
    assert result.phase is Phase.blocked
    assert result.review_rounds == MAX_REVIEW_ROUNDS
    assert result.blocked_reason == "review_rounds_exhausted"


@pytest.mark.parametrize(
    "phase",
    [
        Phase.changes_requested,
        Phase.ci_failed,
        Phase.ci_pending,
        Phase.ready_to_merge,
        Phase.review_needed,
        Phase.awaiting_verdict,
    ],
)
@pytest.mark.parametrize(
    ("checks", "expected"),
    [("pending", Phase.ci_pending), ("passed", Phase.review_needed), ("failed", Phase.ci_failed)],
)
def test_new_head_recomputes_active_phase(phase: Phase, checks: str, expected: Phase) -> None:
    result = advance(
        record(phase, ci_attempts=1, reviewed_sha="old"), facts(checks, head_sha="new")
    )
    assert result.head_sha == "new"
    assert result.phase is expected
    assert result.reviewed_sha is None
    assert result.ci_attempts == (2 if checks == "failed" else 1)


def test_new_head_failure_applies_ci_cap() -> None:
    result = advance(
        record(Phase.ci_failed, ci_attempts=MAX_CI_ATTEMPTS),
        facts("failed", head_sha="new"),
    )
    assert result.phase is Phase.blocked
    assert result.blocked_reason == "ci_attempts_exhausted"
    assert result.ci_attempts == MAX_CI_ATTEMPTS


def test_new_head_rechecks_a_blocked_pr() -> None:
    result = advance(
        record(Phase.blocked, blocked_reason="ci_infrastructure", reviewed_sha="old"),
        facts("passed", head_sha="new"),
    )
    assert result.phase is Phase.review_needed
    assert result.head_sha == "new"
    assert result.reviewed_sha is None
    assert result.blocked_reason is None


def test_owner_reset_restarts_blocked_pr() -> None:
    result = owner_reset(
        record(
            Phase.blocked,
            review_rounds=2,
            ci_attempts=3,
            reviewed_sha="old",
            blocked_reason="ci_attempts_exhausted",
        )
    )
    assert result.phase is Phase.ci_pending
    assert (result.review_rounds, result.ci_attempts) == (0, 0)
    assert result.reviewed_sha is None
    assert result.blocked_reason is None


@pytest.mark.parametrize("reason", ["worker_no_progress", "review_rounds_exhausted"])
def test_owner_reset_goes_back_to_the_fix_when_the_head_has_open_changes(reason: str) -> None:
    current = record(Phase.blocked, review_rounds=3, ci_attempts=2, blocked_reason=reason)
    result = owner_reset(current, changes_open=True)
    assert result.phase is Phase.changes_requested
    assert (result.review_rounds, result.ci_attempts) == (0, 0)
    assert result.blocked_reason is None


def test_a_blocked_pr_keeps_its_counts_when_its_head_is_polled_again() -> None:
    current = record(
        Phase.blocked, review_rounds=2, ci_attempts=1, blocked_reason="worker_no_progress"
    )
    assert advance(current, facts("passed")) is current


def test_repeated_failed_poll_does_not_double_count_attempt() -> None:
    current = record(Phase.ci_failed, ci_attempts=1)
    assert advance(current, facts("failed")) is current


@pytest.mark.parametrize(
    "phase",
    [phase for phase in Phase if phase not in (Phase.review_needed, Phase.awaiting_verdict)],
)
def test_packet_copy_rejects_other_phases(phase: Phase) -> None:
    with pytest.raises(ValueError):
        packet_copied(record(phase))


@pytest.mark.parametrize("phase", [phase for phase in Phase if phase is not Phase.awaiting_verdict])
def test_verdict_rejects_other_phases(phase: Phase) -> None:
    with pytest.raises(ValueError):
        verdict_recorded(record(phase), approved=True)


@pytest.mark.parametrize("phase", [phase for phase in Phase if phase is not Phase.blocked])
def test_owner_reset_rejects_other_phases(phase: Phase) -> None:
    with pytest.raises(ValueError):
        owner_reset(record(phase))


def test_block_transitions_non_done_phase() -> None:
    for phase in Phase:
        if phase is Phase.done:
            continue
        result = block(record(phase), "manual")
        assert result.phase is Phase.blocked
        assert result.blocked_reason == "manual"


def test_block_done_raises() -> None:
    with pytest.raises(ValueError):
        block(record(Phase.done), "manual")


def test_reopened_pr_in_done_is_treated_as_first_seen() -> None:
    current = record(Phase.done, review_rounds=2)
    result = advance(current, facts("passed", head_sha="new"))
    assert result.phase is Phase.review_needed
    assert result.review_rounds == 0
    assert result.head_sha == "new"


def test_reopened_pr_with_three_rejections_blocks_again() -> None:
    current = record(Phase.done)
    result = advance(current, facts("passed", review_rounds=MAX_REVIEW_ROUNDS))
    assert result.phase is Phase.blocked
    assert result.blocked_reason == "review_rounds_exhausted"
    assert result.review_rounds == MAX_REVIEW_ROUNDS


def test_new_head_invalidates_approval_without_merge_action() -> None:
    current = record(Phase.ready_to_merge, reviewed_sha="old")
    result = advance(current, facts("passed", head_sha="new"))
    assert result.phase is Phase.review_needed
    assert result.reviewed_sha is None


def test_ci_failed_recovers_when_a_rerun_passes() -> None:
    current = record(Phase.ci_failed, ci_attempts=1)

    result = advance(current, facts("passed"))

    assert result.phase is Phase.review_needed
    assert result.ci_attempts == 1
    assert result.blocked_reason is None


def test_ci_failed_stays_failed_when_the_rerun_fails() -> None:
    current = record(Phase.ci_failed, ci_attempts=1)

    assert advance(current, facts("failed")) is current


def test_blocked_record_rechecks_checks_on_a_new_head() -> None:
    current = record(Phase.blocked, blocked_reason="ci_infrastructure")

    result = advance(current, facts("passed", head_sha="new"))

    assert result.phase is Phase.review_needed
    assert result.blocked_reason is None


@pytest.mark.parametrize(
    "checks, phase", [("passed", Phase.review_needed), ("pending", Phase.ci_pending)]
)
def test_a_re_run_recovers_an_infrastructure_block_on_the_same_head(checks, phase) -> None:
    result = advance(record(Phase.blocked, blocked_reason="ci_infrastructure"), facts(checks))
    assert (result.phase, result.blocked_reason, result.ci_attempts) == (phase, None, 0)


def test_other_blocks_stay_blocked_when_checks_pass() -> None:
    blocked = record(Phase.blocked, blocked_reason="review_rounds_exhausted")
    assert advance(blocked, facts("passed")) == blocked


def test_a_merged_pull_request_is_done() -> None:
    ready = record(Phase.ready_to_merge, reviewed_sha="old")
    assert merged(ready) == replace(ready, phase=Phase.done)


@pytest.mark.parametrize("phase", [p for p in Phase if p is not Phase.ready_to_merge])
def test_only_a_ready_pull_request_can_be_marked_merged(phase: Phase) -> None:
    with pytest.raises(ValueError):
        merged(record(phase))


def test_an_infrastructure_block_is_due_one_rerun_per_head() -> None:
    infra = record(Phase.blocked, blocked_reason="ci_infrastructure")
    assert infra_rerun_due(infra, rerun_sha="")
    assert not infra_rerun_due(infra, rerun_sha=infra.head_sha)
    assert infra_rerun_due(infra, rerun_sha="older")


@pytest.mark.parametrize(
    "phase, reason",
    [
        (Phase.ci_failed, None),
        (Phase.blocked, "ci_attempts_exhausted"),
        (Phase.blocked, "sha256_checkout"),
        (Phase.review_needed, None),
    ],
)
def test_only_an_infrastructure_block_is_rerun(phase: Phase, reason: str | None) -> None:
    assert not infra_rerun_due(record(phase, blocked_reason=reason), rerun_sha="")
