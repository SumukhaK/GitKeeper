"""The worker-only GitHub token: workers push and open PRs, but cannot merge.

The token belongs to a separate GitHub account that the owner's rulesets stop
from updating develop and main. It reaches worker processes only, as GH_TOKEN,
with git told to ask gh for credentials. GitKeeper's own GitHub calls and the
owner's merges keep the owner's gh login. See docs/worker-token.md.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from gitkeeper.relay.credentials import CredentialStoreUnavailable, default_backend, read_secret

WORKER_TOKEN_TARGET = "GitKeeper/worker-github-token"

_GIT_CONFIG = (
    ("credential.helper", ""),
    ("credential.https://github.com.helper", ""),
    ("credential.https://github.com.helper", "!gh auth git-credential"),
)


def worker_environment(
    backend=None, base: Mapping[str, str] | None = None
) -> dict[str, str] | None:
    """The environment for a worker process, or None when no worker token is saved."""
    try:
        store = backend or default_backend()
    except CredentialStoreUnavailable:
        return None
    # A failing read raises: workers must not silently fall back to the owner's login.
    token = read_secret(WORKER_TOKEN_TARGET, store)
    if token is None:
        return None
    env = dict(os.environ if base is None else base)
    env.pop("GITHUB_TOKEN", None)
    env["GH_TOKEN"] = token
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_COUNT"] = str(len(_GIT_CONFIG))
    for index, (key, value) in enumerate(_GIT_CONFIG):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
