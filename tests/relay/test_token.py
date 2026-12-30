import subprocess
from contextlib import closing
from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from gitkeeper.queue.errors import ErrorCategory, GitHubAuthorizationError, GitHubUnavailable
from gitkeeper.relay import engines, ladder, model_catalog
from gitkeeper.relay.engine import EngineStatus
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.store import RelayStore
from gitkeeper.relay.token import (
    GitHubCliMissing,
    connection_status,
    gh_account,
    gh_sign_out,
    gh_token_provider,
    status_reader,
)

_COMMAND = ["gh", "auth", "token"]
_OPTIONS = {
    "capture_output": True,
    "text": True,
    "check": True,
    "shell": False,
    "timeout": 10,
    "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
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


def test_a_gh_timeout_is_unavailable_and_leaks_nothing() -> None:
    timeout = subprocess.TimeoutExpired(_COMMAND, 10, output=_STDOUT_SECRET, stderr=_STDERR_SECRET)

    with pytest.raises(GitHubUnavailable) as raised:
        gh_token_provider(run=FakeRun([timeout]))()

    error = raised.value
    assert (str(error), error.cause) == ("GitHub is unavailable.", "gh timed out")
    assert _STDOUT_SECRET not in repr(vars(error)) and _STDERR_SECRET not in repr(vars(error))
    assert error.__cause__ is None
    assert error.__context__ is None


@pytest.mark.parametrize(
    ("outcome", "cause"),
    [
        (FileNotFoundError("gh"), "gh not found"),
        (subprocess.CalledProcessError(1, _COMMAND, stderr=_STDERR_SECRET), "gh failed"),
        (_success(" \n"), "no token"),
    ],
)
def test_a_missing_token_says_which_way_gh_failed(outcome: object, cause: str) -> None:
    with pytest.raises(GitHubAuthorizationError) as raised:
        gh_token_provider(run=FakeRun([outcome]))()

    assert raised.value.cause == cause


_GH_USER = ["gh", "api", "user", "--jq", ".login"]
_GH_LOGOUT = ["gh", "auth", "logout", "--hostname", "github.com"]
_CATALOG = SimpleNamespace(models=(), error="")


def test_account_and_sign_out_parse_the_cli_without_echoing_output() -> None:
    run = FakeRun([_success('  "Octo-Dev" \n', stderr=_STDERR_SECRET)])
    assert gh_account(run=run) == "Octo-Dev"
    assert run.calls[0][0] == _GH_USER and run.calls[0][1]["shell"] is False
    sign_out = FakeRun([_success("")])
    gh_sign_out(run=sign_out)
    assert sign_out.calls[0][0] == _GH_LOGOUT
    for action, command in ((gh_account, _GH_USER), (gh_sign_out, _GH_LOGOUT)):
        with pytest.raises(GitHubCliMissing):
            action(run=FakeRun([FileNotFoundError("gh")]))
        failed = subprocess.CompletedProcess(command, 1, "", _STDERR_SECRET)
        with pytest.raises(GitHubAuthorizationError) as raised:
            action(run=FakeRun([failed]))
        assert _STDERR_SECRET not in str(raised.value)


@pytest.mark.parametrize(
    "outcome",
    [
        # Both texts are from gh 2.89.0, behind a proxy that isn't there.
        (1, 'Get "https://api.github.com/user": proxyconnect tcp: connect: connection refused\n'),
        (1, "error connecting to api.github.com\ncheck your internet connection or https://x\n"),
        subprocess.TimeoutExpired(_GH_USER, 10),
    ],
)
def test_no_answer_from_github_is_not_a_missing_sign_in(outcome) -> None:
    if isinstance(outcome, tuple):
        outcome = subprocess.CompletedProcess(_GH_USER, outcome[0], "", outcome[1])
    status = connection_status(account=lambda: gh_account(FakeRun([outcome])), used=())
    assert (status["github_offline"], status["github_error"]) == (True, "GitHub is unavailable.")
    assert (status["github"], status["account"]) == ("not signed in", "")


@pytest.mark.parametrize(
    ("code", "said"),
    [
        (4, "To get started with GitHub CLI, please run:  gh auth login\n"),
        (1, "gh: Bad credentials (HTTP 401)\n"),
    ],
)
def test_a_refused_sign_in_is_not_offline(code, said) -> None:
    refused = subprocess.CompletedProcess(_GH_USER, code, "", said)
    status = connection_status(account=lambda: gh_account(FakeRun([refused])), used=())
    assert status["github_offline"] is False
    assert status["github_error"] == "GitHub token is missing or expired."


def test_status_keeps_the_cli_account_and_opencode_errors_apart(monkeypatch) -> None:
    monkeypatch.setattr(OpenCodeEngine, "detect", lambda _self: EngineStatus(True, "1.0.7", ""))
    ok = connection_status(account=lambda: "Octo-Dev", catalog=lambda: _CATALOG)
    assert (ok["github"], ok["account"]) == ("signed in", "Octo-Dev")

    def missing_opencode():
        raise FileNotFoundError("x")

    def expired():
        raise GitHubAuthorizationError()

    mixed = connection_status(account=lambda: "Octo-Dev", catalog=missing_opencode)
    assert (
        mixed["github"] == "signed in" and mixed["opencode_error"] == "OpenCode is not installed."
    )
    bad = connection_status(account=expired, catalog=lambda: _CATALOG)
    assert "expired" in bad["github_error"] and bad["account"] == ""


def missing_catalog():
    raise FileNotFoundError("opencode")


@pytest.fixture
def two_engines(monkeypatch):
    """OpenCode is not on this PC and Sarvam Code is; no real tool or CLI is started."""

    class Missing(OpenCodeEngine):
        def detect(self):
            return EngineStatus(False, "", "OpenCode is not installed.")

    sarvam = SimpleNamespace(
        label="Sarvam Code",
        login_hint="sarvam-code login",
        detect=lambda: EngineStatus(True, "0.69.1", ""),
    )
    monkeypatch.setattr(engines, "REGISTRY", {"opencode": Missing, "sarvam-code": lambda: sarvam})
    monkeypatch.setattr("gitkeeper.relay.token.gh_account", lambda: "Octo-Dev")


SARVAM_ROW = {
    "name": "sarvam-code",
    "label": "Sarvam Code",
    "installed": True,
    "version": "0.69.1",
    "state": "ready",
    "error": "",
    "login_hint": "sarvam-code login",
}
OPENCODE_ROW = {
    "name": "opencode",
    "label": "OpenCode",
    "installed": False,
    "version": "",
    "state": "missing",
    "error": "OpenCode is not installed.",
    "login_hint": "cmd /c opencode auth login",
}


def test_a_list_without_opencode_never_asks_opencode(two_engines) -> None:
    asked = []
    status = connection_status(catalog=lambda: asked.append(1), used=("sarvam-code",))
    assert (status["opencode"], status["opencode_error"]) == ("", "")
    assert status["engines"] == [SARVAM_ROW] and asked == []


def test_a_mixed_list_names_the_missing_opencode(two_engines) -> None:
    status = connection_status(catalog=missing_catalog, used=("sarvam-code", "opencode"))
    assert (status["opencode"], status["opencode_error"]) == (
        "not signed in",
        "OpenCode is not installed.",
    )
    assert status["engines"] == [SARVAM_ROW, OPENCODE_ROW]


def test_the_status_reader_follows_a_list_saved_later(two_engines, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(model_catalog, "list_models", missing_catalog)
    models = SimpleNamespace(review_models=("sarvam-code:a",), worker_models=("sarvam-code:b",))
    database = tmp_path / "relay.sqlite3"
    read = status_reader(SimpleNamespace(autopilot=models), database)
    assert [engine["name"] for engine in read()["engines"]] == ["sarvam-code"]
    with closing(RelayStore(database)) as store:
        ladder.save_ladders(store, ("sarvam-code:a",), ("go/x",), model_catalog.Catalog(("go/x",)))
    assert [engine["name"] for engine in read()["engines"]] == ["sarvam-code", "opencode"]
