import pytest

from gitkeeper.relay.credentials import CredentialStoreUnavailable
from gitkeeper.relay.go_key import GO_KEY_TARGET, LEGACY_SETTING, GoKey
from gitkeeper.relay.store import RelayStore

SECRET = "sk-go-plaintext-0123456789"


class FakeBackend:
    def __init__(self, entries=None, fail=False):
        self.entries = dict(entries or {})
        self.fail = fail
        self.reads = 0

    def read(self, target):
        self.reads += 1
        if self.fail:
            raise CredentialStoreUnavailable("Windows Credential Manager error 5.")
        return self.entries.get(target)

    def write(self, target, blob):
        if self.fail:
            raise CredentialStoreUnavailable("Windows Credential Manager error 5.")
        self.entries[target] = blob

    def delete(self, target):
        if self.fail:
            raise CredentialStoreUnavailable("Windows Credential Manager error 5.")
        self.entries.pop(target, None)


@pytest.fixture
def store(tmp_path):
    relay = RelayStore(tmp_path / "relay.sqlite3")
    yield relay
    relay.close()


def raw_bytes(store):
    files = [store.path, store.path.with_name(store.path.name + "-wal")]
    return b"".join(path.read_bytes() for path in files if path.exists())


def test_save_and_clear_write_through_to_credential_manager():
    backend = FakeBackend()
    key = GoKey(backend)
    assert key.read() == ""
    assert key.save(SECRET) is True
    assert backend.entries[GO_KEY_TARGET] == SECRET.encode("utf-16-le")
    assert GoKey(backend).read() == SECRET
    assert key.clear() is True
    assert (key.read(), GO_KEY_TARGET in backend.entries) == ("", False)


def test_the_key_is_read_once_then_kept_in_memory():
    backend = FakeBackend({GO_KEY_TARGET: SECRET.encode("utf-16-le")})
    key = GoKey(backend)
    assert (key.read(), key.read(), backend.reads) == (SECRET, SECRET, 1)


def test_a_failing_store_reads_empty_and_refuses_to_save(caplog):
    key = GoKey(FakeBackend(fail=True))
    assert (key.read(), key.save(SECRET), key.clear()) == ("", False, False)
    assert SECRET not in caplog.text


def test_without_credential_manager_nothing_is_saved(monkeypatch):
    def unavailable():
        raise CredentialStoreUnavailable("Windows Credential Manager is only on Windows.")

    monkeypatch.setattr("gitkeeper.relay.go_key.default_backend", unavailable)
    key = GoKey()
    assert (key.read(), key.save(SECRET), key.clear()) == ("", False, False)


def test_a_plaintext_key_moves_to_credential_manager_and_leaves_no_trace(store):
    store.set_setting(LEGACY_SETTING, SECRET)
    store.set_setting("language", "en")
    assert SECRET.encode() in raw_bytes(store)

    backend = FakeBackend()
    GoKey(backend).migrate(store)

    assert backend.entries[GO_KEY_TARGET] == SECRET.encode("utf-16-le")
    assert store.get_setting(LEGACY_SETTING, None) is None
    assert store.get_setting("language", "") == "en"
    assert SECRET.encode() not in raw_bytes(store)


def test_a_failed_move_keeps_the_plaintext_key_for_the_next_start(store):
    store.set_setting(LEGACY_SETTING, SECRET)
    GoKey(FakeBackend(fail=True)).migrate(store)
    assert store.get_setting(LEGACY_SETTING, "") == SECRET


def test_a_key_already_in_credential_manager_wins_over_the_old_one(store):
    store.set_setting(LEGACY_SETTING, "sk-old")
    backend = FakeBackend({GO_KEY_TARGET: SECRET.encode("utf-16-le")})
    GoKey(backend).migrate(store)
    assert backend.entries[GO_KEY_TARGET] == SECRET.encode("utf-16-le")
    assert store.get_setting(LEGACY_SETTING, None) is None


def test_a_cleared_key_row_is_wiped_with_its_old_bytes(store):
    store.set_setting(LEGACY_SETTING, SECRET)
    store.set_setting(LEGACY_SETTING, "")
    backend = FakeBackend()
    GoKey(backend).migrate(store)
    assert backend.entries == {}
    assert store.get_setting(LEGACY_SETTING, None) is None
    assert SECRET.encode() not in raw_bytes(store)


def test_nothing_to_migrate_leaves_the_store_alone(store):
    backend = FakeBackend()
    GoKey(backend).migrate(store)
    assert (backend.entries, backend.reads) == ({}, 0)
