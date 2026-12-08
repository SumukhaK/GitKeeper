import json

from gitkeeper.relay.usage import (
    MODELS_URL,
    SERVER_URL,
    USAGE_URL,
    HttpResponse,
    UsageProvider,
    ladder_rows,
)

OFFICIAL = json.dumps(
    {
        "usage": {
            "rolling": {"percent": 12.5, "status": "ok", "resetsAt": "2026-12-08T18:00:00Z"},
            "weekly": {"percent": 40, "status": "ok"},
            "monthly": {"percent": 91, "status": "limited", "resetsAt": "2027-01-01T00:00:00Z"},
        }
    }
)
SERVER = json.dumps(
    {
        "go": {"rolling": {"percent": 5}, "monthly": {"percent": 20, "limited": True}},
        "budgets": [
            {"per": "model", "limit": 100, "models": [{"model": "kimi-k3.1-pro", "spent": 42.5}]}
        ],
    }
)
MODELS = json.dumps(
    {
        "data": [
            {"id": "opencode-go/kimi-k3.1-pro", "go": {"monthly_usage": 200}},
            {"id": "opencode-go/glm-5.3", "go": {"monthly_usage": 50}},
        ]
    }
)
AUTH = {"Authorization": "Bearer secret", "Accept": "application/json"}


def routed(routes):
    calls = []

    def http(url, headers):
        calls.append((url, dict(headers)))
        return routes.get(url, HttpResponse(0, ""))

    return http, calls


def test_official_usage_and_static_model_limits():
    http, calls = routed(
        {USAGE_URL: HttpResponse(200, OFFICIAL), MODELS_URL: HttpResponse(200, MODELS)}
    )
    snapshot = UsageProvider(key=lambda: "secret", http=http).snapshot()

    assert (snapshot.error, snapshot.source) == ("", "official")
    assert (snapshot.meters[0].percent, snapshot.meters[2].limited) == (12.5, True)
    assert calls[0] == (USAGE_URL, AUTH)
    kimi = next(model for model in snapshot.models if model.model == "opencode-go/kimi-k3.1-pro")
    assert (kimi.spent, kimi.limit, kimi.source) == (None, 200, "static")


def test_server_limits_supply_per_model_spend_and_ladder_rows():
    http, _ = routed({SERVER_URL: HttpResponse(200, SERVER)})
    snapshot = UsageProvider(key=lambda: "", http=http).snapshot()
    rows = ladder_rows(snapshot, ["opencode-go/kimi-k3.1-pro"], ["opencode-go/glm-5.3"])

    assert (snapshot.error, snapshot.source) == ("", "server")
    assert [meter.limited for meter in snapshot.meters] == [False, True]
    assert rows[0]["spent"] == 42.5 and rows[0]["known"] is True
    assert (rows[1]["spent"], rows[1]["limit"], rows[1]["source"]) == (None, None, "unknown")


def test_rejected_malformed_and_missing_sources_are_explicit():
    for status in (401, 403):
        http, calls = routed({USAGE_URL: HttpResponse(status, "")})
        snapshot = UsageProvider(key=lambda: "secret", http=http).snapshot()
        assert (snapshot.error, calls) == ("unauthorized", [(USAGE_URL, AUTH)])

    http, _ = routed({USAGE_URL: HttpResponse(200, "not json")})
    assert UsageProvider(key=lambda: "secret", http=http).snapshot().error == "malformed response"

    http, calls = routed({})
    assert UsageProvider(key=lambda: "", http=http).snapshot().error == "missing key"
    assert [url for url, _ in calls] == [SERVER_URL]


def test_snapshots_are_cached_until_the_ttl_or_a_manual_refresh():
    http, calls = routed({SERVER_URL: HttpResponse(200, json.dumps({"go": {}}))})
    now = [1000.0]
    provider = UsageProvider(key=lambda: "", http=http, clock=lambda: now[0], ttl_s=180)

    provider.snapshot()
    provider.snapshot()
    now[0] += 179
    provider.snapshot()
    assert len(calls) == 1
    now[0] += 2
    provider.snapshot()
    provider.snapshot(refresh=True)
    assert len(calls) == 3
