import os

import pytest

from gitkeeper.relay import worker_token
from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.worker_token import WORKER_TOKEN_TARGET, worker_environment

TOKEN = "github_pat_workeronly123"


class Backend:
    def __init__(self, value=None, raises=None):
        self.value, self.raises, self.targets = value, raises, []

    def read(self, target):
        self.targets.append(target)
        if self.raises:
            raise self.raises
        return self.value


def git_config(env):
    count = int(env["GIT_CONFIG_COUNT"])
    return [(env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"]) for i in range(count)]


def test_no_saved_token_means_no_worker_environment():
    assert worker_environment(backend=Backend()) is None


def test_the_worker_token_is_read_from_its_own_entry():
    backend = Backend(TOKEN.encode())
    worker_environment(backend=backend)
    assert backend.targets == [WORKER_TOKEN_TARGET] == ["GitKeeper/worker-github-token"]


def test_a_saved_token_becomes_gh_token_for_the_worker_only():
    env = worker_environment(
        backend=Backend(TOKEN.encode()), base={"PATH": "x", "GITHUB_TOKEN": "owner"}
    )
    assert env["GH_TOKEN"] == TOKEN
    assert "GITHUB_TOKEN" not in env
    assert env["PATH"] == "x"
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert "GH_TOKEN" not in os.environ or os.environ["GH_TOKEN"] != TOKEN


def test_git_pushes_through_gh_so_they_use_the_worker_token():
    env = worker_environment(backend=Backend(TOKEN.encode()), base={})
    assert git_config(env) == [
        ("credential.helper", ""),
        ("credential.https://github.com.helper", ""),
        ("credential.https://github.com.helper", "!gh auth git-credential"),
    ]


def test_no_credential_store_off_windows_means_no_worker_environment(monkeypatch):
    def unavailable():
        raise CredentialStoreUnavailable("no store")

    monkeypatch.setattr(worker_token, "default_backend", unavailable)
    assert worker_environment() is None


def test_a_failing_credential_store_is_not_a_silent_fallback():
    with pytest.raises(CredentialStoreUnavailable):
        worker_environment(backend=Backend(raises=CredentialStoreUnavailable("error 5")))
