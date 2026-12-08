"""HTTPS requests with a CA bundle that survives Qt loading its own OpenSSL."""

from __future__ import annotations

import ssl
from functools import lru_cache
from typing import Any
from urllib.request import Request, urlopen

import certifi


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    """Trust certifi plus OS roots; Qt breaks Python's default store in-process."""
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_default_certs()
    return context


def https_open(request: Request, timeout: float) -> Any:
    return urlopen(request, timeout=timeout, context=ssl_context())
