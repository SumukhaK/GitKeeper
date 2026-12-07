import subprocess
from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from gitkeeper.queue.errors import ErrorCategory, GitHubAuthorizationError
from gitkeeper.relay.token import (
    GitHubCliMissing,
    connection_status,
    gh_account,
    gh_sign_out,
    gh_token_provider,
)

_COMMAND = ["gh", "auth", "token"]
_OPTIONS = {
    "capture_output": True,
    "text": True,
    "check": True,
    "shell": False,
    "timeout": 10,
}
_STDOUT_SECRET = "stdout-secret-must-not-leak"
_STDERR_SECRET = "stderr-secret-must-not-leak"


@dataclass
class FakeRun:
    outcomes: list[object]
    calls: list[tuple[list[str], dict[str, object]]] = field(default_factory=list)

    def __call__(self, command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        self.calls.append((command, options))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        assert isinstance(outcome, subprocess.CompletedProcess)
        return outcome


def _success(stdout: str, *, stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(_COMMAND, 0, stdout=stdout, stderr=stderr)


def test_provider_invokes_gh_without_a_shell_and_a_ten_second_timeout() -> None:
    run = FakeRun([_success("token")])

    gh_token_provider(run=run)()

    assert run.calls == [(_COMMAND, _OPTIONS)]


def test_provider_returns_stripped_stdout() -> None:
    run = FakeRun([_success(" \n  token-value \t\n", stderr="ignored stderr")])

    assert gh_token_provider(run=run)() == "token-value"


def test_provider_reads_a_fresh_token_for_every_invocation() -> None:
    run = FakeRun([_success("first-token"), _success("second-token")])
    provider = gh_token_provider(run=run)

    assert provider() == "first-token"
    assert provider() == "second-token"
    assert run.calls == [(_COMMAND, _OPTIONS), (_COMMAND, _OPTIONS)]


@pytest.mark.parametrize(
    "outcome",
    [
        pytest.param(
            FileNotFoundError("gh executable is unavailable"),
            id="missing-gh",
        ),
        pytest.param(
            subprocess.CalledProcessError(
                1,
                _COMMAND,
                output=_STDOUT_SECRET,
                stderr=_STDERR_SECRET,
            ),
            id="nonzero-exit",
        ),
        pytest.param(
            subprocess.TimeoutExpired(
                _COMMAND,
                10,
                output=_STDOUT_SECRET,
                stderr=_STDERR_SECRET,
            ),
            id="timeout",
        ),
        pytest.param(_success(""), id="empty-stdout"),
        pytest.param(_success(" \n\t"), id="whitespace-stdout"),
    ],
)
def test_provider_raises_redacted_authorization_error_for_every_failure(
    outcome: object,
) -> None:
    run = FakeRun([outcome])

    with pytest.raises(GitHubAuthorizationError) as raised:
        gh_token_provider(run=run)()

    error = raised.value
    assert error.category is ErrorCategory.github_authorization
    assert str(error) == "GitHub authorization failed."
    assert _STDOUT_SECRET not in repr(error)
    assert _STDERR_SECRET not in repr(error)
    assert error.__cause__ is None
    assert error.__context__ is None


_GH_USER = ["gh", "api", "user", "--jq", ".login"]
_GH_LOGOUT = ["gh", "auth", "logout", "--hostname", "github.com"]
_EMPTY_CATALOG = SimpleNamespace(models=(), error="")


def test_account_reads_the_cli_login_without_echoing_cli_output() -> None:
    run = FakeRun([_success("  Octo-Dev \n", stderr=_STDERR_SECRET)])

    assert gh_account(run=run) == "Octo-Dev"
    assert run.calls[0][0] == _GH_USER
    assert run.calls[0][1]["shell"] is False
    assert _STDERR_SECRET not in repr(run.calls)


def test_account_accepts_a_quoted_login_and_rejects_garbage() -> None:
    assert gh_account(run=FakeRun([_success('"Octo-Dev"\n')])) == "Octo-Dev"
    with pytest.raises(GitHubAuthorizationError):
        gh_account(run=FakeRun([_success("not a login!")]))


def test_account_separates_a_missing_cli_from_an_expired_token() -> None:
    with pytest.raises(GitHubCliMissing) as missing:
        gh_account(run=FakeRun([FileNotFoundError("gh")]))
    assert "not installed" in str(missing.value)

    failed = subprocess.CalledProcessError(1, _GH_USER, stderr=_STDERR_SECRET)
    with pytest.raises(GitHubAuthorizationError) as expired:
        gh_account(run=FakeRun([failed]))
    assert _STDERR_SECRET not in str(expired.value)


def test_sign_out_invokes_gh_auth_logout_and_supports_injection() -> None:
    run = FakeRun([_success("")])

    gh_sign_out(run=run)

    assert run.calls[0][0] == _GH_LOGOUT


def test_sign_out_reports_a_missing_cli_and_a_failure_separately() -> None:
    with pytest.raises(GitHubCliMissing):
        gh_sign_out(run=FakeRun([FileNotFoundError("gh")]))
    with pytest.raises(GitHubAuthorizationError):
        gh_sign_out(run=FakeRun([_success("", stderr=_STDERR_SECRET)]))


def test_status_keeps_the_cli_account_and_opencode_errors_apart() -> None:
    signed_in = connection_status(
        account=lambda: "Octo-Dev", token=lambda: "token", catalog=lambda: _EMPTY_CATALOG
    )
    assert signed_in["github"] == "signed in"
    assert signed_in["account"] == "Octo-Dev"
    assert signed_in["github_error"] == ""
    assert signed_in["opencode_error"] == ""

    def no_opencode():
        raise FileNotFoundError("[WinError 2] opencode")

    mixed = connection_status(
        account=lambda: "Octo-Dev",
        token=lambda: "token",
        catalog=no_opencode,
    )
    assert mixed["github"] == "signed in"
    assert mixed["github_error"] == ""
    assert mixed["opencode_error"] == "OpenCode is not installed."

    def expired():
        raise GitHubAuthorizationError()

    expired_status = connection_status(
        account=expired, token=lambda: "token", catalog=lambda: _EMPTY_CATALOG
    )
    assert "expired" in expired_status["github_error"]
    assert expired_status["account"] == ""

    def no_cli():
        raise GitHubCliMissing("GitHub CLI is not installed.")

    missing_cli = connection_status(
        account=no_cli, token=lambda: "token", catalog=lambda: _EMPTY_CATALOG
    )
    assert missing_cli["github_error"] == "GitHub CLI is not installed."
    assert "expired" not in missing_cli["github_error"]
