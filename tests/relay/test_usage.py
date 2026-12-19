from gitkeeper.relay.usage import (
    SERVER_URL,
    USAGE_URL,
    HttpResponse,
    UsageProvider,
    tracks_go,
)

OFFICIAL = (
    '{"usage": {'
    '"rolling": {"percent": 12.5, "status": "ok"}, '
    '"weekly": {"percent": 40, "status": "limited"}, '
    '"monthly": {"percent": 91, "status": "rate-limited", "resetsAt": "2027-01-01T00:00:00Z"}}}'
)
SERVER = '{"go": {"rolling": {"percent": 5}, "monthly": {"percent": 20, "limited": true}}}'
AUTH = {
    "Authorization": "Bearer secret",
    "Accept": "application/json",
    "User-Agent": "GitKeeper",
}


def routed(routes):
    calls = []

    def http(url, headers):
        calls.append((url, dict(headers)))
        return routes.get(url, HttpResponse(0, ""))

    return http, calls


def test_official_usage_reads_the_meters_in_one_request():
    http, calls = routed({USAGE_URL: HttpResponse(200, OFFICIAL)})
    snapshot = UsageProvider(key=lambda: "secret", http=http).snapshot()
    assert (snapshot.error, snapshot.source) == ("", "official")
    assert (snapshot.meters[0].percent, [m.limited for m in snapshot.meters]) == (
        12.5,
        [False, True, True],
    )
    assert calls == [(USAGE_URL, AUTH)]


def test_the_local_server_is_read_without_a_key():
    http, _ = routed({SERVER_URL: HttpResponse(200, SERVER)})
    snapshot = UsageProvider(key=lambda: "", http=http).snapshot()
    assert (snapshot.error, snapshot.source) == ("", "server")
    assert [m.limited for m in snapshot.meters] == [False, True]


def test_errors_and_fallbacks_are_explicit():
    for status in (401, 403):
        http, calls = routed({USAGE_URL: HttpResponse(status, "")})
        assert UsageProvider(key=lambda: "secret", http=http).snapshot().error == "unauthorized"
        assert calls == [(USAGE_URL, AUTH)]
    http, _ = routed({USAGE_URL: HttpResponse(200, "not json")})
    assert UsageProvider(key=lambda: "secret", http=http).snapshot().error == "malformed response"
    http, _ = routed(
        {USAGE_URL: HttpResponse(200, '{"usage": {}}'), SERVER_URL: HttpResponse(200, SERVER)}
    )
    assert UsageProvider(key=lambda: "secret", http=http).snapshot().source == "server"
    http, _ = routed({})
    assert UsageProvider(key=lambda: "", http=http).snapshot().error == "missing key"


def test_cache_ttl_and_manual_refresh():
    http, calls = routed({SERVER_URL: HttpResponse(200, '{"go": {}}')})
    now = [1000.0]
    provider = UsageProvider(key=lambda: "", http=http, clock=lambda: now[0], ttl_s=180)
    provider.snapshot()
    now[0] += 179
    assert provider.snapshot().source == "server" and len(calls) == 1
    now[0] += 2
    provider.snapshot()
    provider.snapshot(refresh=True)
    assert len(calls) == 3


def test_missing_key_is_not_masked_by_an_invalid_local_server():
    http, _ = routed({SERVER_URL: HttpResponse(200, "<html>not json</html>")})
    assert UsageProvider(key=lambda: "", http=http).snapshot().error == "missing key"


def test_explicit_key_overrides_the_provider_key():
    http, calls = routed({USAGE_URL: HttpResponse(200, OFFICIAL)})
    UsageProvider(key=lambda: "", http=http).snapshot(key="secret")
    assert calls[0][1]["Authorization"] == "Bearer secret"


def test_tracks_go_needs_a_go_model_in_a_ladder_or_a_saved_key():
    assert tracks_go((("opencode-go/kimi",), ("anthropic/claude",)), False) is True
    assert tracks_go((("anthropic/claude",), ("ollama/qwen",)), False) is False
    assert tracks_go((("anthropic/claude",), ()), True) is True
    assert tracks_go(((), ()), False) is False
