import sqlite3
import subprocess

import pytest

from gitkeeper.queue.errors import (
    GitHubAuthorizationError,
    GitHubResponseError,
    GitHubUnavailable,
    MergeRefused,
    RepositoryNotFound,
    SchemaMismatch,
    StaleHead,
)
from gitkeeper.relay.explain import ACTIONS, CODES, Explanation, classify, explain
from gitkeeper.relay.opencode import version_error
from gitkeeper.relay.verdict import VerdictError
from gitkeeper.relay.workspace import WorkspaceError


def test_the_codes_are_the_ones_the_design_names():
    assert set(CODES) == {
        "crash.thread",
        "review.unreadable",
        "review.asks_missing",
        "review.failing",
        "review.screens",
        "review.rounds",
        "review.model_failed",
        "review.models_resting",
        "model.limit",
        "model.timeout",
        "opencode.version",
        "worker.failed",
        "worker.no_push",
        "fix.size",
        "ci.infra",
        "ci.attempts",
        "ci.missing",
        "ci.checkout",
        "github.auth",
        "github.unavailable",
        "github.repository_missing",
        "github.stale_head",
        "github.merge_refused",
        "workspace.error",
        "storage.error",
        "builder.failed",
        "unknown",
    }
    assert len(CODES) == len(set(CODES))


@pytest.mark.parametrize("code", CODES)
def test_every_code_has_its_own_texts_and_one_known_action(code):
    explanation = explain(code)
    assert (explanation.code, explanation.title_key, explanation.step_key) == (
        code,
        f"problem.{code}.title",
        f"problem.{code}.step",
    )
    assert explanation.action in ACTIONS


def test_the_action_fits_the_failure():
    assert explain("crash.thread").action == "start"
    assert explain("github.auth").action == "sign_in"
    assert explain("review.unreadable").action == "reset"
    assert explain("review.asks_missing").action == "reset"
    assert explain("review.rounds").action == "reset"
    assert explain("github.stale_head").action == "none"
    assert explain("github.unavailable").action == "none"
    assert explain("github.repository_missing").action == "none"


def test_an_unknown_code_returns_the_unknown_entry():
    unknown = Explanation("unknown", "problem.unknown.title", "problem.unknown.step", "open_logs")
    assert explain("no.such.code") == explain("unknown") == unknown


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (VerdictError("ASKS list is missing an earlier ask."), "review.asks_missing"),
        (VerdictError("ASKS status is unknown."), "review.asks_missing"),
        (VerdictError("Verdict values conflict."), "review.unreadable"),
        (GitHubAuthorizationError(), "github.auth"),
        (GitHubUnavailable(), "github.unavailable"),
        (GitHubResponseError(), "github.unavailable"),
        (RepositoryNotFound("SumukhaK/no-such-repo"), "github.repository_missing"),
        (StaleHead(), "github.stale_head"),
        (MergeRefused(), "github.merge_refused"),
        (WorkspaceError("git failed"), "workspace.error"),
        (sqlite3.OperationalError("database is locked"), "storage.error"),
        (SchemaMismatch(), "storage.error"),
        (subprocess.TimeoutExpired("opencode", 30), "model.timeout"),
        (RuntimeError("boom"), "unknown"),
    ],
)
def test_classify_names_an_error(error, code):
    assert classify(error) == code


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        ("review_unreadable", "review.unreadable"),
        ("review_failing", "review.failing"),
        ("blocked: review_failing (exit code 1)", "review.failing"),
        ("asks_missing: 2, 3", "review.asks_missing"),
        ("asks_invalid: expected 1, got 2", "review.asks_missing"),
        ("worker_no_progress", "worker.no_push"),
        ("ci_infrastructure", "ci.infra"),
        ("review_rounds_exhausted", "review.rounds"),
        ("ci_attempts_exhausted", "ci.attempts"),
        ("checks_missing: lint, test", "ci.missing"),
        ("sha256_checkout", "ci.checkout"),
        ("size_cap: 612/400", "fix.size"),
        ("timeout", "model.timeout"),
        ("all review models are resting", "review.models_resting"),
        (version_error("2.0.1"), "opencode.version"),
        (version_error("not a version"), "opencode.version"),
        ("something else", "unknown"),
        ("", "unknown"),
    ],
)
def test_classify_names_a_reason(reason, code):
    assert classify(reason=reason) == code


def test_the_error_wins_and_an_unknown_error_falls_back_to_the_reason():
    assert classify(StaleHead(), "timeout") == "github.stale_head"
    assert classify(RuntimeError("boom"), "review_failing") == "review.failing"
    assert classify() == "unknown"
