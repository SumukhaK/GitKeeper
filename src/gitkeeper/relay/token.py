"""Acquire GitHub identity and tokens from the local GitHub CLI."""

import re
import subprocess
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path

from gitkeeper.queue.errors import GitHubAuthorizationError, GitHubUnavailable, QueueError
from gitkeeper.relay import engines, ladder, model_catalog
from gitkeeper.relay.config import Config
from gitkeeper.relay.store import RelayStore

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# What gh prints when no answer came: for a name it can't look up, and for any other failure.
_UNREACHABLE = re.compile(r'^(error connecting to |Get "https?://)', re.MULTILINE)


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
        raise GitHubUnavailable("gh timed out") from None


def gh_account(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> str:
    completed = _gh(["gh", "api", "user", "--jq", ".login"], run)
    login = (completed.stdout or "").strip().strip('"')
    if completed.returncode != 0 and _UNREACHABLE.search(completed.stderr or ""):
        raise GitHubUnavailable()
    if completed.returncode != 0 or not login:
        raise GitHubAuthorizationError()
    return login


def gh_sign_out(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> None:
    completed = _gh(["gh", "auth", "logout", "--hostname", "github.com"], run)
    if completed.returncode != 0:
        raise GitHubAuthorizationError()


def connection_status(
    *, account=None, catalog=None, used: Sequence[str] = ("opencode",)
) -> dict[str, object]:
    """One refresh of the CLI account and the used engines, with injected runners."""
    status = {
        "github": "not signed in",
        "account": "",
        "github_error": "",
        "github_offline": False,
        "opencode": "",
        "opencode_error": "",
        "engines": [_engine_status(name) for name in used],
    }
    try:
        login = (account or gh_account)()
    except GitHubCliMissing as error:
        status["github_error"] = str(error)
    except GitHubUnavailable as error:
        status["github_error"], status["github_offline"] = str(error), True
    except (QueueError, OSError):
        status["github_error"] = "GitHub token is missing or expired."
    else:
        status["github"], status["account"] = "signed in", login
    if "opencode" not in used:
        return status
    status["opencode"] = "not signed in"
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


def _engine_status(name: str) -> dict[str, object]:
    engine = engines.REGISTRY[name]()
    found = engine.detect()
    return {
        "name": name,
        "label": engine.label,
        "installed": found.installed,
        "version": found.version,
        "state": found.state,
        "error": found.error,
        "login_hint": engine.login_hint,
    }


def _engines_off(status: dict) -> dict[str, str]:
    """Why each engine can't run; a check that failed says nothing about it."""
    off = {engine["name"]: "missing" for engine in status["engines"] if not engine["installed"]}
    if status["opencode"] == "not signed in" and not status["opencode_error"]:
        off["opencode"] = "signedOut"
    return off


def status_reader(config: Config, database: Path) -> Callable[[], dict[str, object]]:
    """Reads the status of the engines in today's model lists; call it off the UI thread.

    `reviewing` names those that reviews need, and the store keeps those that can't run.
    """

    def read() -> dict[str, object]:
        with closing(RelayStore(database)) as store:
            review = ladder.review_models(config, store)
            used = engines.used(review, ladder.worker_models(config, store))
        status = connection_status(used=used) | {"reviewing": engines.used(review, ())}
        with closing(RelayStore(database)) as store:
            ladder.save_engines_off(store, _engines_off(status))
        return status

    return read
