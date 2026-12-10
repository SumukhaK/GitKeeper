import pytest


@pytest.fixture(autouse=True)
def _no_real_credential_store(monkeypatch):
    """Tests never read the developer's real Windows Credential Manager."""
    from gitkeeper.relay import worker_token

    monkeypatch.setattr(worker_token, "default_backend", lambda: _EmptyBackend())


class _EmptyBackend:
    def read(self, target):
        return None
