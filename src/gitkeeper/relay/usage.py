"""OpenCode Go plan quota, with a cache and injected I/O."""

from __future__ import annotations

import json
import time
import urllib.error
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from gitkeeper.relay.http import https_open

USAGE_URL = "https://opencode.ai/inference/go/v1/usage"
SERVER_URL = "http://127.0.0.1:4096/api/experimental/usage/limits"
USER_AGENT = "GitKeeper"
_METERS = ("rolling", "weekly", "monthly")
_GO_PREFIX = "opencode-go/"


class HttpResponse(NamedTuple):
    status: int
    text: str


class Meter(NamedTuple):
    name: str
    percent: float | None
    limited: bool
    resets_at: str = ""


class UsageSnapshot(NamedTuple):
    meters: tuple[Meter, ...] = ()
    source: str = ""
    fetched_at: float = 0.0
    error: str = ""


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _meter(name: str, raw: object) -> Meter | None:
    if not isinstance(raw, dict):
        return None
    status = str(raw.get("status") or "").lower()
    limited = bool(raw.get("limited")) or status in ("limited", "rate-limited")
    return Meter(name, _number(raw.get("percent")), limited, raw.get("resetsAt") or "")


def _meters(section: Mapping) -> tuple[Meter, ...]:
    return tuple(m for name in _METERS if (m := _meter(name, section.get(name))) is not None)


def parse_official(text: str) -> UsageSnapshot:
    data = json.loads(text)
    usage = data.get("usage") if isinstance(data, dict) else None
    meters = _meters(usage) if isinstance(usage, dict) else ()
    if not meters:
        raise ValueError("usage meters are missing")
    return UsageSnapshot(meters=meters, source="official")


def parse_server(text: str) -> UsageSnapshot:
    data = json.loads(text)
    go = data.get("go") if isinstance(data, dict) else None
    if not isinstance(go, dict):
        raise ValueError("go is missing")
    return UsageSnapshot(meters=_meters(go), source="server")


def _default_http(url: str, headers: Mapping[str, str]) -> HttpResponse:
    request = urllib.request.Request(url, headers=dict(headers))
    try:
        with https_open(request, timeout=20) as response:
            return HttpResponse(response.status, response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as error:
        return HttpResponse(error.code, "")
    except OSError:
        return HttpResponse(0, "")


class UsageProvider:
    def __init__(self, key=None, *, http=None, clock=time.monotonic, ttl_s=180) -> None:
        self._key, self._http = key or (lambda: ""), http or _default_http
        self._clock, self._ttl_s, self._cache, self._cached_at = clock, ttl_s, None, 0.0

    def snapshot(self, *, refresh: bool = False, key: str | None = None) -> UsageSnapshot:
        now = self._clock()
        if not refresh and self._cache is not None and now - self._cached_at < self._ttl_s:
            return self._cache
        snapshot = self._fetch(key)._replace(fetched_at=now)
        self._cache, self._cached_at = snapshot, now
        return snapshot

    def _fetch(self, key: str | None = None) -> UsageSnapshot:
        key = (self._key() if key is None else key) or ""
        key = key.strip()
        headers = {
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        error = "missing key" if not key else "unreachable"
        if key:
            response = self._http(USAGE_URL, headers)
            if response.status in (401, 403):
                return UsageSnapshot(error="unauthorized")
            if response.status == 200:
                try:
                    return parse_official(response.text)
                except ValueError:
                    error = "malformed response"
        response = self._http(SERVER_URL, {})
        if response.status == 200:
            try:
                return parse_server(response.text)
            except ValueError:
                if key:
                    error = "malformed response"
        return UsageSnapshot(error=error)


def tracks_go(ladders: Sequence[Sequence[str]], has_key: bool) -> bool:
    """Whether to read the Go plan at all: a Go model in a ladder, or a saved Go key."""
    return has_key or any(model.startswith(_GO_PREFIX) for models in ladders for model in models)
