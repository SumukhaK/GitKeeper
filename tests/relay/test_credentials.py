import sys
import uuid

import pytest

from gitkeeper.relay import credentials
from gitkeeper.relay.credentials import (
    CredentialStoreUnavailable,
    decode_secret,
    read_secret,
)


class DictBackend:
    def __init__(self, **entries):
        self.entries = entries

    def read(self, target):
        return self.entries.get(target)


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


@pytest.mark.skipif(sys.platform == "win32", reason="checks the non-Windows path")
def test_the_store_is_unavailable_off_windows():
    with pytest.raises(CredentialStoreUnavailable):
        credentials.default_backend()


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows Credential Manager")
def test_a_missing_windows_entry_reads_as_none():
    target = f"GitKeeper/test-{uuid.uuid4()}"
    assert credentials.WindowsCredentialBackend().read(target) is None
