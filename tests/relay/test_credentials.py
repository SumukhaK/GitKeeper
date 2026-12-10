import sys
import uuid

import pytest

from gitkeeper.relay import credentials
from gitkeeper.relay.credentials import (
    CredentialStoreUnavailable,
    decode_secret,
    delete_secret,
    read_secret,
    write_secret,
)


class DictBackend:
    def __init__(self, **entries):
        self.entries = entries

    def read(self, target):
        return self.entries.get(target)

    def write(self, target, blob):
        self.entries[target] = blob

    def delete(self, target):
        self.entries.pop(target, None)


def test_a_cmdkey_secret_is_utf16_and_is_decoded():
    assert decode_secret("ghp_abc123".encode("utf-16-le")) == "ghp_abc123"


def test_a_utf8_secret_is_decoded():
    assert decode_secret(b"github_pat_abc") == "github_pat_abc"


def test_surrounding_whitespace_is_dropped():
    assert decode_secret(b"  ghp_abc\r\n") == "ghp_abc"


def test_read_secret_returns_none_when_missing():
    assert read_secret("GitKeeper/missing", backend=DictBackend()) is None


def test_read_secret_returns_none_for_an_empty_entry():
    assert read_secret("t", backend=DictBackend(t=b"   ")) is None


def test_read_secret_decodes_a_stored_entry():
    backend = DictBackend(t="ghp_x".encode("utf-16-le"))
    assert read_secret("t", backend=backend) == "ghp_x"


def test_a_written_secret_is_utf16_like_cmdkey_and_reads_back():
    backend = DictBackend()
    write_secret("t", "sk-go", backend=backend)
    assert backend.entries["t"] == "sk-go".encode("utf-16-le")
    assert read_secret("t", backend=backend) == "sk-go"


def test_delete_secret_removes_an_entry_and_ignores_a_missing_one():
    backend = DictBackend(t=b"x")
    delete_secret("t", backend=backend)
    delete_secret("t", backend=backend)
    assert read_secret("t", backend=backend) is None


@pytest.mark.skipif(sys.platform == "win32", reason="checks the non-Windows path")
def test_the_store_is_unavailable_off_windows():
    with pytest.raises(CredentialStoreUnavailable):
        credentials.default_backend()


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows Credential Manager")
def test_a_missing_windows_entry_reads_as_none():
    target = f"GitKeeper/test-{uuid.uuid4()}"
    assert credentials.WindowsCredentialBackend().read(target) is None


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows Credential Manager")
def test_a_windows_entry_is_written_read_and_deleted():
    target = f"GitKeeper/test-{uuid.uuid4()}"
    backend = credentials.WindowsCredentialBackend()
    try:
        write_secret(target, "sk-go-test", backend=backend)
        assert read_secret(target, backend=backend) == "sk-go-test"
    finally:
        delete_secret(target, backend=backend)
    assert backend.read(target) is None
    delete_secret(target, backend=backend)
