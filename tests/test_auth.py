"""FR-6 and IR-3 tests using synthetic OAuth responses."""

import base64
import hashlib
from dataclasses import replace
from threading import Thread
from time import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest

from youtube_mcp.approval import verify_write_approval
from youtube_mcp.auth import (
    REVOKE_URL,
    SCOPES,
    TOKEN_URL,
    USERINFO_URL,
    WRITE_SCOPES,
    AuthService,
    Credentials,
    DesktopClient,
    GoogleOAuth,
    KeyringStore,
    _loopback,
)
from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.provider import YouTubeDataProvider
from youtube_mcp.quota import QuotaLedger
from youtube_mcp.schemas import PlaylistConstraints, PlaylistProposal, ToolError, Video
from youtube_mcp.storage import ApiCache, Storage

CLIENT = DesktopClient("fixture-client", "fixture-client-value")
CHANNEL = "UC" + "a" * 22


class MemoryStore:
    creds = None

    def load(self):
        return self.creds

    def save(self, credentials):
        self.creds = replace(credentials, access_token="")

    def delete(self):
        self.creds = None


def token_response(**fields):
    return httpx.Response(200, json={
        "access_token": "fixture-access", "refresh_token": "fixture-refresh",
        "scope": " ".join(SCOPES), "token_type": "Bearer", "expires_in": 3600,
    } | fields)


def browser_callback(monkeypatch, *, mismatch=False):
    requests = []
    threads = []

    def open_browser(url):
        query = parse_qs(urlsplit(url).query)
        redirect = query["redirect_uri"][0]
        assert urlsplit(redirect).hostname == "127.0.0.1"
        requests.append(query)
        callback_query = urlencode({"state": "wrong" if mismatch else query["state"][0], "code": "fixture-code"})
        thread = Thread(target=lambda: httpx.get(f"{redirect}?{callback_query}", trust_env=False, timeout=4))
        threads.append(thread)
        thread.start()
        return True

    monkeypatch.setattr("youtube_mcp.auth.webbrowser.open", open_browser)
    return requests, threads


@pytest.mark.parametrize("mismatch", [False, True])
def test_loopback_pkce_state_and_identity(tmp_path, monkeypatch, mismatch):
    browser, threads = browser_callback(monkeypatch, mismatch=mismatch)
    outbound = []

    def google(request):
        outbound.append(str(request.url))
        if str(request.url) == TOKEN_URL:
            form = parse_qs(request.content.decode())
            verifier = form["code_verifier"][0]
            expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            assert browser[0]["code_challenge"] == [expected]
            assert browser[0]["code_challenge_method"] == ["S256"]
            assert set(browser[0]["scope"][0].split()) == SCOPES
            assert form["redirect_uri"] == browser[0]["redirect_uri"]
            return token_response()
        assert str(request.url) == USERINFO_URL
        return httpx.Response(200, json={"sub": "fixture-account"})

    def youtube(request):
        outbound.append(str(request.url))
        assert request.url.params["mine"] == "true"
        assert request.headers["Authorization"] == "Bearer fixture-access"
        return httpx.Response(200, json={"items": [{"id": CHANNEL}]})

    store = MemoryStore()
    oauth = GoogleOAuth(httpx.MockTransport(google))
    auth = AuthService(store, lambda: CLIENT, oauth, purge=lambda _: None, callback=lambda f, s: _loopback(f, s, timeout=4))
    storage = Storage(tmp_path / "state.sqlite")
    quota = QuotaLedger(storage)
    provider = YouTubeDataProvider(auth.session, quota=quota, cache=ApiCache(storage), transport=httpx.MockTransport(youtube))
    try:
        if mismatch:
            with pytest.raises(ToolError) as exc:
                auth.login(provider.authorized_channel_id)
            assert exc.value.code == "OAUTH_STATE_MISMATCH"
            assert not outbound
            assert store.load() is None
        else:
            assert auth.login(provider.authorized_channel_id) == {
                "authenticated": True, "has_channel": True, "can_write": False,
            }
            assert provider.account().id == "fixture-account"
            assert provider.account().channel_id == CHANNEL
            assert len(outbound) == 3
            assert quota.status()["used"]["general_units"] == 1
            assert store.load().access_token == ""
            status = auth.status()
            assert not any(value in str(status) for value in ("fixture-account", CHANNEL, "fixture-refresh", "fixture-access"))
    finally:
        for thread in threads:
            thread.join(timeout=5)
        provider.close()
        oauth.close()


@pytest.mark.parametrize("failure", [None, "invalid_grant", "unexpected_scope", "missing"])
def test_refresh_before_youtube_access(tmp_path, failure):
    store = MemoryStore()
    if failure != "missing":
        store.save(Credentials(CLIENT.client_id, "fixture-account", CHANNEL, "", "fixture-refresh", 10))
    requests = []

    def refresh(request):
        assert str(request.url) == TOKEN_URL
        requests.append("refresh")
        if failure == "invalid_grant":
            return httpx.Response(400, json={"error": failure, "error_description": "fixture-refresh"})
        if failure == "unexpected_scope":
            return token_response(scope="https://www.googleapis.com/auth/youtube")
        return httpx.Response(200, json={"access_token": "fixture-new", "token_type": "Bearer", "expires_in": 600})

    def youtube(request):
        assert request.headers["Authorization"] == "Bearer fixture-new"
        requests.append("youtube")
        return httpx.Response(200, json={"items": []})

    oauth = GoogleOAuth(httpx.MockTransport(refresh))
    auth = AuthService(store, lambda: CLIENT, oauth, purge=lambda _: None, clock=lambda: 20)
    storage = Storage(tmp_path / "state.sqlite")
    provider = YouTubeDataProvider(
        auth.session, quota=QuotaLedger(storage), cache=ApiCache(storage), transport=httpx.MockTransport(youtube),
    )
    try:
        if failure:
            with pytest.raises(ToolError) as exc:
                provider.videos(["00000000001"])
            assert exc.value.code == "REAUTH_REQUIRED"
            assert "fixture-refresh" not in str(exc.value)
            assert requests == ([] if failure == "missing" else ["refresh"])
        else:
            assert provider.videos(["00000000001"]) == []
            assert auth.session().access_token == "fixture-new"
            assert requests == ["refresh", "youtube"]
            assert store.load().refresh_token == "fixture-refresh"
    finally:
        provider.close()
        oauth.close()


def test_logout_cleans_local_state_when_revocation_fails():
    store = MemoryStore()
    store.save(Credentials(CLIENT.client_id, "fixture-account", CHANNEL, "", "fixture-refresh", 10))
    purged = []

    def revoke(request):
        assert str(request.url) == REVOKE_URL
        assert parse_qs(request.content.decode()) == {"token": ["fixture-refresh"]}
        raise httpx.ConnectError("fixture-refresh")

    oauth = GoogleOAuth(httpx.MockTransport(revoke))
    try:
        auth = AuthService(store, lambda: CLIENT, oauth, purge=purged.append)
        assert auth.logout() == {"logged_out": True, "revoked": False}
        assert purged == ["fixture-account"]
        assert store.load() is None
        assert auth.logout() == {"logged_out": True, "revoked": None}
    finally:
        oauth.close()


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        ("exchange", "OAUTH_EXCHANGE_REJECTED"),
        ("identity", "OAUTH_IDENTITY_REJECTED"),
        ("missing_scope", "OAUTH_SCOPE_MISSING"),
        ("extra_scope", "OAUTH_SCOPE_UNEXPECTED"),
        ("refresh_token", "OAUTH_REFRESH_TOKEN_MISSING"),
        ("metadata", "OAUTH_TOKEN_RESPONSE_INVALID"),
    ],
)
def test_login_reports_failure_stage_without_disclosing_google_payload(failure, code):
    def google(request):
        if str(request.url) == USERINFO_URL:
            assert failure == "identity"
            return httpx.Response(403, json={"error": "fixture-sensitive"})
        if failure == "exchange":
            return httpx.Response(400, json={"error_description": "fixture-sensitive"})
        return token_response(**{
            "missing_scope": {"scope": "openid"},
            "extra_scope": {"scope": " ".join(SCOPES | {"fixture-sensitive"})},
            "refresh_token": {"refresh_token": None},
            "metadata": {"expires_in": "fixture-sensitive"},
        }.get(failure, {}))

    store = MemoryStore()
    oauth = GoogleOAuth(httpx.MockTransport(google))
    auth = AuthService(
        store, lambda: CLIENT, oauth, purge=lambda _: None,
        callback=lambda *_: ("fixture-code", "http://127.0.0.1:5678/oauth/callback"),
    )
    try:
        with pytest.raises(ToolError) as exc:
            auth.login(lambda _: pytest.fail("Unexpected YouTube call"))
        assert exc.value.code == code
        assert "fixture-sensitive" not in str(exc.value.as_dict())
        assert store.load() is None
    finally:
        oauth.close()


def test_keyring_fails_closed_and_persists_only_refresh_token(monkeypatch):
    class Backend:
        value = None

        def set_password(self, _service, _entry, value):
            self.value = value

        def get_password(self, _service, _entry):
            return self.value

    backend = Backend()
    store = KeyringStore()
    monkeypatch.setattr(store, "_backend", lambda: backend)
    store.save(Credentials(CLIENT.client_id, "fixture-account", CHANNEL, "fixture-access", "fixture-refresh", 10))
    assert "fixture-access" not in backend.value
    assert store.load().refresh_token == "fixture-refresh"
    monkeypatch.setattr("youtube_mcp.auth.sys.platform", "unsupported")
    with pytest.raises(ToolError) as exc:
        KeyringStore().load()
    assert exc.value.code == "CREDENTIAL_STORE_UNAVAILABLE"


@pytest.mark.parametrize(
    ("scenario", "error_code"),
    [
        ("success", None),
        ("unapproved", "CONFIRMATION_REQUIRED"),
        ("declined", "OAUTH_DECLINED"),
        ("wrong_account", "ACCOUNT_CHANGED"),
        ("wrong_channel", "ACCOUNT_CHANGED"),
        ("no_channel", "NO_YOUTUBE_CHANNEL"),
        ("read_scope_only", "OAUTH_SCOPE_MISSING"),
        ("approval_removed", "CONFIRMATION_REQUIRED"),
    ],
)
def test_write_consent_and_creation_are_separate_and_account_bound(tmp_path, scenario, error_code):
    storage = Storage(tmp_path / "state.sqlite")
    proposals = ProposalStore(storage.path)
    quota = QuotaLedger(storage)
    store = MemoryStore()
    original = Credentials(CLIENT.client_id, "fixture-account", CHANNEL, "", "fixture-read-refresh", 300)
    store.save(original)
    proposal = PlaylistProposal(
        id="a" * 32, account_id="fixture-account", channel_id=CHANNEL, expires_at=int(time()) + 3600,
        constraints=PlaylistConstraints(topic="fixture", max_seconds=30),
        videos=(Video(
            id="00000000001", title="Fixture", channel_id=CHANNEL, channel_title="Fixture", duration_seconds=15,
        ),),
        failures=(),
    )
    proposals.save(proposal)
    if scenario != "unapproved":
        assert proposals.approve(proposals.get(proposal.id))
    reviewed = proposals.get(proposal.id)

    browser = []
    oauth_calls = []
    youtube_calls = []

    def callback(factory, state):
        url = "http://127.0.0.1:5678/oauth/callback"
        query = parse_qs(urlsplit(factory(url)).query)
        browser.append(query)
        assert query["state"] == [state]
        assert query["prompt"] == ["consent"]
        assert query["login_hint"] == ["fixture-account"]
        assert set(query["scope"][0].split()) == WRITE_SCOPES
        assert "include_granted_scopes" not in query
        if scenario == "declined":
            raise ToolError("OAUTH_DECLINED", "Consent declined.", "Continue with read-only access.")
        if scenario == "approval_removed":
            with storage.transaction() as db:
                db.execute("UPDATE playlist_proposals SET approved_digest=NULL WHERE id=?", (proposal.id,))
        return "fixture-code", url

    def google(request):
        oauth_calls.append(str(request.url))
        if str(request.url) == TOKEN_URL:
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["refresh_token"]:
                assert form["refresh_token"] == ["fixture-write-refresh"]
                return httpx.Response(200, json={
                    "access_token": "fixture-refreshed-write", "token_type": "Bearer", "expires_in": 3600,
                })
            scope = SCOPES if scenario == "read_scope_only" else WRITE_SCOPES
            return token_response(
                access_token="fixture-write-access", refresh_token="fixture-write-refresh", scope=" ".join(scope),
            )
        assert str(request.url) == USERINFO_URL
        return httpx.Response(200, json={"sub": "wrong" if scenario == "wrong_account" else "fixture-account"})

    def youtube(request):
        youtube_calls.append(request)
        if request.method == "GET":
            assert request.url.path.endswith("/channels")
            assert request.headers["Authorization"] == "Bearer fixture-write-access"
            channel = "UC" + "b" * 22 if scenario == "wrong_channel" else CHANNEL
            return httpx.Response(200, json={"items": [] if scenario == "no_channel" else [{"id": channel}]})
        assert request.headers["Authorization"] == "Bearer fixture-refreshed-write"
        return httpx.Response(200, json={"id": "PLfixture"})

    oauth = GoogleOAuth(httpx.MockTransport(google))
    auth = AuthService(store, lambda: CLIENT, oauth, purge=lambda _: None, clock=lambda: 100, callback=callback)
    provider = YouTubeDataProvider(
        auth.session, quota=quota, cache=ApiCache(storage), transport=httpx.MockTransport(youtube),
    )

    def authorize():
        return auth.authorize_write(
            lambda account: verify_write_approval(proposals, reviewed, account), provider.authorized_channel_id,
        )

    try:
        if error_code:
            with pytest.raises(ToolError) as exc:
                authorize()
            assert exc.value.code == error_code
            assert store.load() == original
            assert not auth.status()["can_write"]
            assert all(request.method == "GET" for request in youtube_calls)
            assert proposals.get(proposal.id).state == "pending"
            if scenario in {"unapproved", "declined"}:
                assert not oauth_calls and not youtube_calls
            if scenario == "unapproved":
                assert not browser
            if scenario == "wrong_account":
                assert not youtube_calls
        else:
            assert authorize() == {"can_write": True}
            assert [request.method for request in youtube_calls] == ["GET"]
            assert proposals.get(proposal.id).state == "pending"
            assert auth.status()["can_write"]
            # A new MCP process picks up the stored grant by refreshing it.
            provider.get_session = AuthService(store, lambda: CLIENT, oauth, purge=lambda _: None).session
            service = PlaylistService(provider, quota, proposals)
            assert service.create(proposal.id)["state"] == "complete"
            assert service.create(proposal.id)["state"] == "complete"
            assert [request.method for request in youtube_calls] == ["GET", "POST", "POST"]
            assert quota.status()["used"]["general_units"] == 101
    finally:
        provider.close()
        oauth.close()
