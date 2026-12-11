from pathlib import Path

import pytest

from gitkeeper.relay.ci_log import MAX_EXCERPT_LINES, failure_excerpt, infra_signature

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
