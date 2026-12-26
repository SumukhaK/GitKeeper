"""Acquire GitHub identity and tokens from the local GitHub CLI."""

import subprocess
from collections.abc import Callable

from gitkeeper.queue.errors import GitHubAuthorizationError, GitHubUnavailable, QueueError
from gitkeeper.relay import model_catalog

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class GitHubCliMissing(OSError):
    """The GitHub CLI binary is not installed on this machine."""


def gh_token_provider(
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> Callable[[], str]:
    def token() -> str:
        failure = GitHubAuthorizationError("no token")
        completed = None
        try:
            completed = run(
                ["gh", "auth", "token"],
                capture_output=True,
                text=True,
                check=True,
                shell=False,
                timeout=10,
                creationflags=_NO_WINDOW,
            )
        except FileNotFoundError:
            failure = GitHubAuthorizationError("gh not found")
        except subprocess.CalledProcessError:
            failure = GitHubAuthorizationError("gh failed")
        except subprocess.TimeoutExpired:
            failure = GitHubUnavailable("gh timed out")
        if completed is None or not completed.stdout.strip():
            raise failure
        return completed.stdout.strip()

    return token


def _gh(argv: list[str], run: Callable[..., subprocess.CompletedProcess[str]]):
    try:
        return run(
            argv,
            capture_output=True,
            text=True,
            shell=False,
            timeout=10,
            creationflags=_NO_WINDOW,
        )
    except FileNotFoundError:
        raise GitHubCliMissing("GitHub CLI is not installed.") from None
    except subprocess.TimeoutExpired:
        raise GitHubAuthorizationError() from None


def gh_account(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> str:
    completed = _gh(["gh", "api", "user", "--jq", ".login"], run)
    login = (completed.stdout or "").strip().strip('"')
    if completed.returncode != 0 or not login:
        raise GitHubAuthorizationError()
    return login


def gh_sign_out(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> None:
    completed = _gh(["gh", "auth", "logout", "--hostname", "github.com"], run)
    if completed.returncode != 0:
        raise GitHubAuthorizationError()


def connection_status(*, account=None, catalog=None) -> dict[str, str]:
    """One refresh of the CLI account and OpenCode state, with injected runners."""
    status = {
        "github": "not signed in",
        "account": "",
        "github_error": "",
        "opencode": "not signed in",
        "opencode_error": "",
    }
    try:
        login = (account or gh_account)()
    except GitHubCliMissing as error:
        status["github_error"] = str(error)
    except (QueueError, OSError):
        status["github_error"] = "GitHub token is missing or expired."
    else:
        status["github"], status["account"] = "signed in", login
    try:
        result = (catalog or model_catalog.list_models)()
    except FileNotFoundError:
        status["opencode_error"] = "OpenCode is not installed."
    except (OSError, ValueError):
        status["opencode_error"] = "OpenCode is unavailable."
    else:
        status["opencode_error"] = result.error
        status["opencode"] = "signed in" if not result.error and result.models else "not signed in"
    return status
