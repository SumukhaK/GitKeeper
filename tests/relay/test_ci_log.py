from pathlib import Path

import pytest

from gitkeeper.relay.ci_log import (
    FALLBACK_LINES,
    MAX_EXCERPT_LINES,
    failure_excerpt,
    infra_signature,
    is_runner_notice,
)

LOGS = Path(__file__).parent / "fixtures" / "ci_logs"
# Setu-mobile run 48723962958, attempt 1: Robolectric could not download its jars.
ROBOLECTRIC = (LOGS / "robolectric_download.log").read_text(encoding="utf-8")
ASSERTION = (LOGS / "assertion_failure.log").read_text(encoding="utf-8")


def test_a_robolectric_download_failure_is_infrastructure():
    assert infra_signature(ROBOLECTRIC) == "dependency download failed (MavenArtifactFetcher)"


def test_a_real_assertion_is_not_infrastructure_even_with_connection_refused():
    assert infra_signature(ASSERTION) is None


@pytest.mark.parametrize(
    "line, signature",
    [
        ("Could not download foo.jar (com.x:foo:1.0)", "dependency download failed"),
        (
            "> Could not GET 'https://repo/x.pom'. Received status code 503",
            "dependency download failed",
        ),
        ("No space left on device", "runner out of disk space"),
        ("The runner has received a shutdown signal.", "runner shut down"),
        ("lost communication with the server", "runner lost"),
    ],
)
def test_other_infrastructure_signatures(line, signature):
    assert infra_signature(f"2026-12-11T05:54:21.6053732Z {line}\n") == signature


def test_the_excerpt_names_failing_tests_and_errors_without_noise():
    excerpt = failure_excerpt(ASSERTION)
    assert excerpt.splitlines() == [
        "AdbdRecoveryTest > p10WarningWinsOverAStaleEndpoint FAILED",
        "    java.lang.AssertionError: Failed: assert exists "
        "(node with text 'Fix Android debugger')",
        "    Caused by: java.net.ConnectException: Connection refused",
        "22 tests completed, 1 failed",
        "> Task :feature:host:testDebugUnitTest FAILED",
        "BUILD FAILED in 1m 12s",
    ]


def test_the_excerpt_drops_timestamps_and_terminal_colours():
    excerpt = failure_excerpt(ROBOLECTRIC)
    assert "BatteryCheckTest > classMethod FAILED" in excerpt.splitlines()
    assert "\x1b" not in excerpt
    assert "2026-12-11T" not in excerpt
    assert "Post job cleanup." not in excerpt


def test_the_excerpt_is_bounded():
    log = "".join(f"Test{n} > case FAILED\n" for n in range(500))
    assert len(failure_excerpt(log).splitlines()) == MAX_EXCERPT_LINES


def test_an_empty_log_has_no_excerpt_or_signature():
    assert failure_excerpt("") == ""
    assert infra_signature("") is None


T = "2026-12-10T09:00:00.0000000Z "
SEGFAULT = (
    f"{T}##[group]Run pytest -q\n"
    f"{T}tests/ui/test_settings_viewmodel.py ....\n"
    f"{T}Fatal Python error: Bus error\n"
    f"{T}\n"
    f"{T}Current thread 0x00007f (most recent call first):\n"
    f'{T}  File "tests/ui/test_settings_viewmodel.py", line 88 in test_save\n'
    f"{T}/home/runner/work/_temp/abc.sh: line 1:  2412 Bus error (core dumped) pytest -q\n"
    f"{T}##[error]Process completed with exit code 135.\n"
    f"{T}Post job cleanup.\n"
)
APT = (
    f"{T}Reading package lists...\n"
    f"{T}E: Unable to locate package libegl1\n"
    f"{T}##[error]Process completed with exit code 100.\n"
)
PERMISSION = (
    f"{T}Run ./gradlew test\n"
    f"{T}/home/runner/work/_temp/x.sh: line 1: ./gradlew: Permission denied\n"
    f"{T}##[error]Process completed with exit code 126.\n"
)


@pytest.mark.parametrize(
    "log, line",
    [
        (SEGFAULT, "Fatal Python error: Bus error"),
        (APT, "E: Unable to locate package libegl1"),
        (PERMISSION, "./gradlew: Permission denied"),
    ],
)
def test_without_known_evidence_the_excerpt_is_the_tail_before_the_error(log, line):
    excerpt = failure_excerpt(log)

    assert line in excerpt
    assert "##[" not in excerpt
    assert "Post job cleanup" not in excerpt
    assert "2026-12-10T" not in excerpt


def test_the_fallback_tail_is_bounded():
    log = (
        "".join(f"step {n}\n" for n in range(200))
        + "##[error]Process completed with exit code 1.\n"
    )

    excerpt = failure_excerpt(log).splitlines()

    assert len(excerpt) == FALLBACK_LINES
    assert excerpt[-1] == "step 199"


def test_a_crash_line_above_a_long_stack_is_kept():
    stack = "".join(f'{T}  File "x.py", line {n} in f\n' for n in range(40))
    error = f"{T}##[error]Process completed with exit code 135.\n"
    log = f"{T}Fatal Python error: Bus error\n{stack}{error}"

    excerpt = failure_excerpt(log).splitlines()

    assert excerpt[0] == "Fatal Python error: Bus error"
    assert len(excerpt) == FALLBACK_LINES + 1


# GitKeeper run 49748535736 (PR #542): the PR rules job echoes the PR body as a variable.
NODE_NOTICE = "Node.js 20 is deprecated. The following actions target Node.js 20 …"
SIZE_LINES = [
    "579 changed lines; the limit is 400. Split the work into smaller PRs.",
    "15 files changed; the limit is 12. Split the work into smaller PRs.",
]
PR_RULES = (
    f"{T}  PR_BODY: ## Linked issue\n"
    "Closes #540\n"
    'VerdictError("ASKS list is missing an earlier ask")\n'
    "FAILED tests/relay/test_actions.py::test_incomplete_asks_list_is_refused_before_posting\n"
    "\n"
    "10 failed, 76 passed in 0.65s\n"
    f"{T}  BASE_REF: develop\n"
    f"{T}##[error]{SIZE_LINES[0]}\n"
    f"{T}##[error]{SIZE_LINES[1]}\n"
    f"{T}##[error]Process completed with exit code 1.\n"
    f"{T}##[warning]{NODE_NOTICE}\n"
)


def test_an_echoed_pr_body_is_not_evidence_but_the_guard_errors_are():
    assert failure_excerpt(PR_RULES).splitlines() == SIZE_LINES


def test_the_first_line_of_an_echoed_multi_line_value_is_not_evidence():
    log = PR_RULES.replace("## Linked issue", "Fix the TypeError")
    assert failure_excerpt(log).splitlines() == SIZE_LINES


def test_an_echoed_body_is_not_in_the_fallback_tail_either():
    log = f"{T}  PR_BODY: ## Linked issue\nCloses #540\n{APT}"
    assert failure_excerpt(log) == failure_excerpt(APT)


def test_plain_output_after_a_timestamped_line_that_is_no_variable_is_kept():
    log = f"{T}Run pytest\nFAILED tests/test_a.py::test_b\n"
    assert failure_excerpt(log) == "FAILED tests/test_a.py::test_b"


@pytest.mark.parametrize(
    "message",
    [
        "Process completed with exit code 1.",
        "The process '/usr/bin/git' failed with exit code 128",
        "The operation was canceled.",
    ],
)
def test_a_generic_error_message_still_gives_the_tail(message):
    log = f"{T}fatal: repository not found\n{T}##[error]{message}\n"
    assert failure_excerpt(log) == "fatal: repository not found"


@pytest.mark.parametrize(
    "text, notice",
    [
        (f".github:2 {NODE_NOTICE}", True),
        ("Node.js 16 actions are deprecated. Please update the following actions", True),
        ("The `set-output` command is deprecated and will be disabled soon.", True),
        ("tests/test_a.py:3 DeprecationWarning: utcnow() is deprecated", False),
        (".github:105 " + SIZE_LINES[0], False),
    ],
)
def test_runner_deprecation_notices_are_told_from_project_warnings(text, notice):
    assert is_runner_notice(text) is notice


def test_a_deprecation_notice_reported_as_an_error_is_not_evidence():
    log = PR_RULES.replace("##[warning]", "##[error]")
    assert failure_excerpt(log).splitlines() == SIZE_LINES
