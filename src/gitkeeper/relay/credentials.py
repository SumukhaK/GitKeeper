"""Read secrets from Windows Credential Manager with ctypes (no new dependency).

Entries are generic credentials, per Windows user and encrypted by the OS. A
secret saved with ``cmdkey`` is stored as UTF-16; one saved by a program may be
UTF-8. Errors carry a fixed message and the Windows error number only.
"""

from __future__ import annotations

import ctypes
import sys

CRED_TYPE_GENERIC = 1
ERROR_NOT_FOUND = 1168


class CredentialStoreUnavailable(Exception):
    """Windows Credential Manager cannot be used here."""


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TargetName", ctypes.c_wchar_p),
        ("Comment", ctypes.c_wchar_p),
        ("LastWrittenLow", ctypes.c_uint32),
        ("LastWrittenHigh", ctypes.c_uint32),
        ("CredentialBlobSize", ctypes.c_uint32),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", ctypes.c_uint32),
        ("AttributeCount", ctypes.c_uint32),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    ]


class WindowsCredentialBackend:
    def __init__(self) -> None:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        self._read = advapi32.CredReadW
        self._read.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.POINTER(_Credential)),
        ]
        self._read.restype = ctypes.c_int
        self._free = advapi32.CredFree
        self._free.argtypes = [ctypes.c_void_p]
        self._free.restype = None

    def read(self, target: str) -> bytes | None:
        found = ctypes.POINTER(_Credential)()
        if not self._read(target, CRED_TYPE_GENERIC, 0, ctypes.byref(found)):
            code = ctypes.get_last_error()
            if code == ERROR_NOT_FOUND:
                return None
            raise CredentialStoreUnavailable(f"Windows Credential Manager error {code}.")
        try:
            entry = found.contents
            return ctypes.string_at(entry.CredentialBlob, entry.CredentialBlobSize)
        finally:
            self._free(found)


def default_backend() -> WindowsCredentialBackend:
    if sys.platform != "win32":
        raise CredentialStoreUnavailable("Windows Credential Manager is only on Windows.")
    return WindowsCredentialBackend()


def decode_secret(blob: bytes) -> str:
    encoding = "utf-16-le" if b"\x00" in blob else "utf-8"
    return blob.decode(encoding, errors="replace").strip()


def read_secret(target: str, backend=None) -> str | None:
    blob = (backend or default_backend()).read(target)
    secret = decode_secret(blob) if blob else ""
    return secret or None
