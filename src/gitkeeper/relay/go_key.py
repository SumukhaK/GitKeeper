"""The OpenCode Go API key, kept in Windows Credential Manager instead of the database.

Older versions saved it as plain text in the store's settings table. On start,
``migrate`` moves such a key to Credential Manager and wipes it from the store.
"""

from __future__ import annotations

import logging

from gitkeeper.relay.credentials import (
    CredentialStoreUnavailable,
    default_backend,
    delete_secret,
    read_secret,
    write_secret,
)
from gitkeeper.relay.diagnostics import add_secret

GO_KEY_TARGET = "GitKeeper/opencode-go-key"
LEGACY_SETTING = "opencode_go_key"

_log = logging.getLogger(__name__)


class GoKey:
    """Reads the key once, then keeps it in memory; save and clear write through."""

    def __init__(self, backend=None) -> None:
        if backend is None:
            try:
                backend = default_backend()
            except CredentialStoreUnavailable:
                backend = None
        self._backend = backend
        self._value: str | None = None

    def read(self) -> str:
        if self._value is None:
            self._value = ""
            if self._backend is not None:
                try:
                    self._value = read_secret(GO_KEY_TARGET, self._backend) or ""
                except CredentialStoreUnavailable as error:
                    _log.warning("Could not read the OpenCode Go key: %s", error)
        return self._value

    def save(self, key: str) -> bool:
        add_secret(key)
        if self._backend is None:
            return False
        try:
            write_secret(GO_KEY_TARGET, key, self._backend)
        except CredentialStoreUnavailable as error:
            _log.warning("Could not save the OpenCode Go key: %s", error)
            return False
        self._value = key
        return True

    def clear(self) -> bool:
        if self._backend is None:
            return False
        try:
            delete_secret(GO_KEY_TARGET, self._backend)
        except CredentialStoreUnavailable as error:
            _log.warning("Could not remove the OpenCode Go key: %s", error)
            return False
        self._value = ""
        return True

    def migrate(self, store) -> None:
        """Move a plaintext key from the store; keep it there if the move fails.

        An empty row is wiped too: clearing the key used to leave its old bytes
        in the database's free pages.
        """
        legacy = store.get_setting(LEGACY_SETTING, None)
        if legacy is None:
            return
        legacy = legacy.strip()
        if legacy and not self.read() and not self.save(legacy):
            return
        store.forget_setting(LEGACY_SETTING)
