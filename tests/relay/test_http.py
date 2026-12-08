import ssl

import pytest

from gitkeeper.relay import http


def test_ssl_context_trusts_certifi_and_the_os_store():
    context = http.ssl_context()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert len(context.get_ca_certs()) > 100


def test_ssl_context_is_cached():
    assert http.ssl_context() is http.ssl_context()


def test_https_open_passes_the_shared_context(monkeypatch):
    seen = {}

    def fake_open(request, *, timeout, context):
        seen["request"], seen["timeout"], seen["context"] = request, timeout, context
        return "response"

    monkeypatch.setattr(http, "urlopen", fake_open)
    request = object()

    assert http.https_open(request, 12) == "response"
    assert seen == {"request": request, "timeout": 12, "context": http.ssl_context()}


@pytest.mark.parametrize(
    "module",
    ["gitkeeper.queue.github", "gitkeeper.relay.usage", "gitkeeper.relay.update_check"],
)
def test_network_layers_use_the_shared_opener(module):
    loaded = __import__(module, fromlist=["x"])
    assert loaded.https_open is http.https_open
