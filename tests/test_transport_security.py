"""NFR-14 checks for outbound TLS settings and the OAuth callback listener."""

from ssl import CERT_REQUIRED, TLSVersion
from threading import Thread
from urllib.parse import urlsplit

import httpx
import pytest

from youtube_mcp.auth import GoogleOAuth, _loopback
from youtube_mcp.provider import YouTubeDataProvider
from youtube_mcp.quota import QuotaLedger
from youtube_mcp.storage import ApiCache, Storage


@pytest.mark.parametrize("boundary", ["oauth", "youtube"])
def test_google_clients_require_verified_tls_1_2_without_redirects(tmp_path, monkeypatch, boundary):
    settings = []
    client_class = httpx.Client

    def client(**kwargs):
        settings.append(kwargs)
        return client_class(**kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    if boundary == "oauth":
        google = GoogleOAuth()
    else:
        storage = Storage(tmp_path / "state.sqlite")
        google = YouTubeDataProvider(
            lambda: pytest.fail("Unexpected session"), quota=QuotaLedger(storage), cache=ApiCache(storage),
        )
    google.close()

    configured, = settings
    context = configured["verify"]
    assert context.minimum_version == TLSVersion.TLSv1_2
    assert context.verify_mode == CERT_REQUIRED
    assert context.check_hostname
    assert configured["follow_redirects"] is False
    # Ignore environment proxies and credentials.
    assert configured["trust_env"] is False


def test_loopback_ignores_wrong_host_and_path_before_valid_callback(monkeypatch):
    responses = []
    threads = []

    def open_browser(redirect):
        assert urlsplit(redirect).hostname == "127.0.0.1"
        valid = f"{redirect}?state=fixture-state&code=fixture-code"

        def visit():
            with httpx.Client(trust_env=False, timeout=4) as browser:
                responses.append(browser.get(valid, headers={"Host": "attacker.example"}))
                responses.append(browser.get(valid.replace("/oauth/callback", "/other")))
                responses.append(browser.get(valid))

        thread = Thread(target=visit)
        threads.append(thread)
        thread.start()
        return True

    monkeypatch.setattr("youtube_mcp.auth.webbrowser.open", open_browser)
    try:
        code, redirect = _loopback(lambda url: url, "fixture-state", timeout=10)
    finally:
        for thread in threads:
            thread.join(timeout=15)
    assert code == "fixture-code"
    assert urlsplit(redirect).hostname == "127.0.0.1"
    assert [response.status_code for response in responses] == [404, 404, 200]
    assert responses[-1].headers["Cache-Control"] == "no-store"
    assert responses[-1].headers["Referrer-Policy"] == "no-referrer"
    assert "fixture-code" not in responses[-1].text
