from pathlib import Path

import pytest

from gitkeeper.relay.ci_log import (
    FALLBACK_LINES,
    MAX_EXCERPT_LINES,
    failure_excerpt,
    infra_signature,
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
