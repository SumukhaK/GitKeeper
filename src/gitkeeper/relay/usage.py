"""OpenCode Go plan quota and per-model usage, with a cache and injected I/O."""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

USAGE_URL = "https://opencode.ai/inference/go/v1/usage"
MODELS_URL = "https://opencode.ai/inference/go/v1/models"
SERVER_URL = "http://127.0.0.1:4096/api/experimental/usage/limits"
KEY_SETTING = "opencode_go_key"
DEFAULT_TTL_S = 180
TIMEOUT_S = 20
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


class ModelUsage(NamedTuple):
    model: str
    spent: float | None = None
    limit: float | None = None
    source: str = "official"


class UsageSnapshot(NamedTuple):
    meters: tuple[Meter, ...] = ()
    models: tuple[ModelUsage, ...] = ()
    source: str = ""
    fetched_at: float = 0.0
    error: str = ""


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _meter(name: str, raw: object) -> Meter | None:
    if not isinstance(raw, dict):
        return None
    limited = bool(raw.get("limited")) or str(raw.get("status") or "").lower() == "limited"
    return Meter(name, _number(raw.get("percent")), limited, raw.get("resetsAt") or "")


def _meters(section: Mapping) -> tuple[Meter, ...]:
    return tuple(m for name in _METERS if (m := _meter(name, section.get(name))) is not None)


def parse_official(text: str) -> UsageSnapshot:
    data = json.loads(text)
    usage = data.get("usage") if isinstance(data, dict) else None
    if not isinstance(usage, dict):
        raise ValueError("usage is missing")
    return UsageSnapshot(meters=_meters(usage), source="official")


def parse_server(text: str) -> UsageSnapshot:
    data = json.loads(text)
    go = data.get("go") if isinstance(data, dict) else None
    if not isinstance(go, dict):
        raise ValueError("go is missing")
    models: dict[str, ModelUsage] = {}
    for budget in data.get("budgets") or ():
        if not isinstance(budget, dict) or budget.get("per") != "model":
            continue
        limit = _number(budget.get("limit"))
        for entry in budget.get("models") or ():
            name = entry.get("model") if isinstance(entry, dict) else None
            if isinstance(name, str):
                models[name] = ModelUsage(name, _number(entry.get("spent")), limit, "server")
    return UsageSnapshot(meters=_meters(go), models=tuple(models.values()), source="server")


def _parse_limits(text: str) -> dict[str, float]:
    data = json.loads(text)
    rows = data.get("data", data.get("models")) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("models are missing")
    limits = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        go = row.get("go") if isinstance(row.get("go"), dict) else {}
        name, limit = row.get("id") or row.get("name"), _number(go.get("monthly_usage"))
        if isinstance(name, str) and limit is not None:
            limits[name] = limit
    return limits


def _parse_estimates(stdout: str) -> tuple[ModelUsage, ...]:
    models = {}
    for line in stdout.splitlines():
        name = next((part for part in line.split() if part.startswith(_GO_PREFIX)), "")
        cost = re.search(r"\$?\s*(\d+(?:\.\d+)?)\s*$", line)
        if name and cost:
            models[name] = ModelUsage(name, float(cost.group(1)), None, "estimate")
    return tuple(models.values())


def _default_http(url: str, headers: Mapping[str, str]) -> HttpResponse:
    request = urllib.request.Request(url, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return HttpResponse(response.status, response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as error:
        return HttpResponse(error.code, "")
    except (urllib.error.URLError, OSError):
        return HttpResponse(0, "")


class UsageProvider:
    """Fetch a snapshot, falling back from the official API to the local server."""

    def __init__(
        self,
        key: Callable[[], str] | None = None,
        *,
        http: Callable[[str, Mapping[str, str]], HttpResponse] | None = None,
        run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        clock: Callable[[], float] = time.monotonic,
        ttl_s: int = DEFAULT_TTL_S,
    ) -> None:
        self._key, self._http, self._run = key or (lambda: ""), http or _default_http, run
        self._clock, self._ttl_s, self._cache, self._cached_at = clock, ttl_s, None, 0.0

    def snapshot(self, *, refresh: bool = False) -> UsageSnapshot:
        now = self._clock()
        if not refresh and self._cache is not None and now - self._cached_at < self._ttl_s:
            return self._cache
        snapshot = self._fetch()._replace(fetched_at=now)
        self._cache, self._cached_at = snapshot, now
        return snapshot

    def _fetch(self) -> UsageSnapshot:
        key = (self._key() or "").strip()
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
        error = "missing key" if not key else "unreachable"
        if key:
            response = self._http(USAGE_URL, headers)
            if response.status in (401, 403):
                return UsageSnapshot(error="unauthorized")
            if response.status == 200:
                try:
                    return self._with_limits(parse_official(response.text), headers, key)
                except ValueError:
                    error = "malformed response"
        response = self._http(SERVER_URL, {})
        if response.status == 200:
            try:
                return self._with_limits(parse_server(response.text), headers, key)
            except ValueError:
                error = "malformed response"
        if self._run is not None and (models := self._estimates()):
            return UsageSnapshot(models=models, source="estimate")
        return UsageSnapshot(error=error)

    def _with_limits(self, snapshot, headers, key) -> UsageSnapshot:
        limits = {}
        if key:
            response = self._http(MODELS_URL, headers)
            if response.status == 200:
                try:
                    limits = _parse_limits(response.text)
                except ValueError:
                    limits = {}
        if not limits:
            return snapshot
        named = {model.model: model for model in snapshot.models}
        models = []
        for name, limit in limits.items():
            existing = named.pop(name, None)
            source = existing.source if existing else "static"
            models.append(ModelUsage(name, existing.spent if existing else None, limit, source))
        return snapshot._replace(models=tuple(models + list(named.values())))

    def _estimates(self) -> tuple[ModelUsage, ...]:
        try:
            completed = self._run(
                ["opencode", "stats", "--models", "--days", "7"],
                capture_output=True,
                text=True,
                shell=False,
                timeout=TIMEOUT_S,
            )
        except (OSError, subprocess.SubprocessError):
            return ()
        return _parse_estimates(completed.stdout or "")


def ladder_rows(snapshot, review: Sequence[str], worker: Sequence[str]) -> list[dict]:
    """Map the configured ladders to per-model rows; unknown values stay explicit."""
    found = {model.model.removeprefix(_GO_PREFIX): model for model in snapshot.models}
    rows = []
    for role, models in (("review", review), ("worker", worker)):
        for model in models:
            usage = found.get(model.removeprefix(_GO_PREFIX))
            rows.append(
                {
                    "role": role,
                    "model": model,
                    "spent": usage.spent if usage else None,
                    "limit": usage.limit if usage else None,
                    "source": usage.source if usage else "unknown",
                    "known": usage is not None,
                }
            )
    return rows
