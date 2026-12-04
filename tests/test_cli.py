import asyncio
import json
import sys
from time import time

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from youtube_mcp import cli
from youtube_mcp.auth import SCOPES, TOKEN_URL, Credentials, DesktopClient
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.provider import YouTubeDataProvider
from youtube_mcp.quota import QuotaLedger
from youtube_mcp.schemas import (
    Account,
    PlaylistConstraints,
    PlaylistProposal,
    ToolError,
)
from youtube_mcp.storage import ApiCache, Storage


def test_login_cli_requires_terminal_then_delegates_to_login(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_state_path", lambda: tmp_path / "state.sqlite")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert cli.main(["login"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "INTERACTIVE_LOGIN_REQUIRED"

    def login(_auth, resolve_channel):
        assert resolve_channel.__name__ == "authorized_channel_id"
        return {"authenticated": True}

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(cli.AuthService, "login", login)
    assert cli.main(["login"]) == 0
    assert json.loads(capsys.readouterr().out) == {"authenticated": True}


def test_authorize_write_cli_requires_terminal_and_exact_approval(tmp_path, monkeypatch, capsys):
    path = tmp_path / "state.sqlite"
    store = ProposalStore(path)
    account = Account("fixture-account", "UC" + "a" * 22, False)
    proposal_id = "a" * 32
    store.save(PlaylistProposal(
        id=proposal_id, account_id=account.id, channel_id=account.channel_id, expires_at=int(time()) + 3600,
        constraints=PlaylistConstraints(topic="fixture", max_seconds=30), videos=(), failures=(),
    ))
    invoked = []

    def authorize(_auth, verify, resolve_channel):
        invoked.append(True)
        verify(account)
        assert resolve_channel.__name__ == "authorized_channel_id"
        return {"can_write": True}

    monkeypatch.setattr(cli, "_state_path", lambda: path)
    monkeypatch.setattr(cli.AuthService, "authorize_write", authorize)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    args = ["authorize-write", proposal_id]
    assert cli.main(args) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "INTERACTIVE_LOGIN_REQUIRED"
    assert not invoked
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert cli.main(args) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert store.approve(store.get(proposal_id))
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out) == {"can_write": True}
    assert store.get(proposal_id).state == "pending"


def test_status_and_logout_cli_purge_only_account_state(tmp_path, monkeypatch, capsys):
    path = tmp_path / "state.sqlite"
    storage = Storage(path)
    cache = ApiCache(storage)
    proposals = ProposalStore(path)
    quota = QuotaLedger(storage)
    quota.debit("videos.list")
    for account in ("fixture-account", "other-account"):
        cache.put(account, "library", "sample", {"value": []})
        proposals.save(PlaylistProposal(
            id=account, account_id=account, channel_id=None, expires_at=1000,
            constraints=PlaylistConstraints(topic="fixture", max_seconds=30), videos=(), failures=(),
        ))

    class Store:
        creds = Credentials("fixture-client", "fixture-account", None, "", "fixture-refresh", 0)

        def load(self):
            return self.creds

        def delete(self):
            self.creds = None

    store = Store()
    oauth_class = cli.GoogleOAuth
    monkeypatch.setattr(cli, "_state_path", lambda: path)
    monkeypatch.setattr(cli, "KeyringStore", lambda: store)
    monkeypatch.setattr(cli, "GoogleOAuth", lambda: oauth_class(httpx.MockTransport(lambda _: httpx.Response(503))))
    assert cli.main(["status"]) == 0
    status = capsys.readouterr().out
    assert json.loads(status)["auth"]["stored_credentials"] is True
    assert "fixture-account" not in status and "fixture-refresh" not in status
    assert cli.main(["logout"]) == 0
    assert json.loads(capsys.readouterr().out) == {"logged_out": True, "revoked": False}
    assert store.load() is None
    assert cache.get("fixture-account", "library", "sample") is None
    assert cache.get("other-account", "library", "sample") == {"value": []}
    with pytest.raises(ToolError) as exc:
        proposals.get("fixture-account")
    assert exc.value.code == "UNKNOWN_PROPOSAL"
    assert proposals.get("other-account").proposal.account_id == "other-account"
    assert quota.status()["used"]["general_units"] == 1


@pytest.fixture
def signed_out_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_state_path", lambda: tmp_path / "state.sqlite")
    monkeypatch.setattr(cli.KeyringStore, "load", lambda _store: None)


def test_status_uses_configured_budget_and_keeps_google_limits(signed_out_cli, monkeypatch, capsys):
    monkeypatch.setenv("YOUTUBE_MCP_DAILY_BUDGET", "3000")
    monkeypatch.setenv("YOUTUBE_MCP_QUOTA_RESERVE", "250")
    assert cli.main(["status"]) == 0
    quota = json.loads(capsys.readouterr().out)["quota"]
    assert quota["limits"] == {"course_units": 3000, "search_calls": 100, "general_units": 10000}
    assert quota["course_reserve"] == 250
    assert quota["remaining"]["course_units"] == 2750


@pytest.mark.parametrize(("budget", "reserve"), [
    ("plenty", "0"), ("-1", "0"), ("1.5", "0"), ("100", "101"), ("100", ""),
])
def test_invalid_quota_settings_stop_status_but_not_logout(signed_out_cli, monkeypatch, capsys, budget, reserve):
    monkeypatch.setenv("YOUTUBE_MCP_DAILY_BUDGET", budget)
    monkeypatch.setenv("YOUTUBE_MCP_QUOTA_RESERVE", reserve)
    assert cli.main(["status"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "QUOTA_CONFIG_INVALID"
    assert cli.main(["logout"]) == 0
    assert json.loads(capsys.readouterr().out)["logged_out"] is True


def test_run_cli_serves_redacted_status_over_stdio(tmp_path):
    program = (
        "import sys; from pathlib import Path; from youtube_mcp import cli; "
        "cli._state_path = lambda: Path(sys.argv[1]); "
        "cli.KeyringStore.load = lambda self: None; "
        "raise SystemExit(cli.main(['run']))"
    )
    params = StdioServerParameters(command=sys.executable, args=["-c", program, str(tmp_path / "state.sqlite")])

    async def exercise():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert set(tools) == {
                "auth_status", "quota_status", "get_video_details", "find_similar_videos",
                "find_similar_channels", "recommend_videos", "analyze_engagement",
                "propose_playlist", "create_playlist",
            }
            assert {name for name, tool in tools.items() if not tool.annotations.readOnlyHint} == {"create_playlist"}
            status = await session.call_tool("auth_status", {})
            assert not status.isError
            assert status.structuredContent["data"]["stored_credentials"] is False
            assert status.structuredContent["summary"] == "Not signed in. Run youtube-mcp login."
            proposal = await session.call_tool("propose_playlist", {"topic": "fixture", "max_seconds": 30})
            assert proposal.isError
            assert proposal.structuredContent["error"]["code"] == "REAUTH_REQUIRED"
            quota = await session.call_tool("quota_status", {})
            assert quota.structuredContent["data"]["used"]["course_units"] == 0
            assert quota.structuredContent["summary"].startswith("9500 of 10000 quota units remain today")

    asyncio.run(exercise())


@pytest.mark.parametrize("matches", [True, False])
def test_live_check_refreshes_and_only_attempts_one_bounded_channel_read(tmp_path, monkeypatch, capsys, matches):
    channel = "UC" + "a" * 22

    class Store:
        creds = Credentials("fixture-client", "fixture-account", channel, "", "fixture-refresh", 0)

        def load(self):
            return self.creds

        def save(self, creds):
            self.creds = creds

    def google(request):
        assert str(request.url) == TOKEN_URL
        return httpx.Response(200, json={
            "access_token": "fixture-access", "scope": " ".join(SCOPES),
            "token_type": "Bearer", "expires_in": 600,
        })

    calls = []

    def youtube(request):
        assert request.method == "GET" and request.url.path.endswith("/channels")
        assert request.url.params["mine"] == "true"
        calls.append(request.method)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"items": [{"id": channel if matches else "UC" + "b" * 22}]})

    oauth_class = cli.GoogleOAuth
    monkeypatch.setattr(cli, "_state_path", lambda: tmp_path / "state.sqlite")
    monkeypatch.setattr(cli, "_config", lambda: DesktopClient("fixture-client", "fixture-secret"))
    monkeypatch.setattr(cli, "KeyringStore", Store)
    monkeypatch.setattr(cli, "GoogleOAuth", lambda: oauth_class(httpx.MockTransport(google)))
    monkeypatch.setattr(cli, "YouTubeDataProvider", lambda *args, **kwargs: YouTubeDataProvider(
        *args, **kwargs, transport=httpx.MockTransport(youtube), wait=lambda _: None,
    ))
    assert cli.main(["live-check"]) == (0 if matches else 1)
    out, err = capsys.readouterr()
    if matches:
        assert json.loads(out) == {"live_check": "passed", "channel_verified": True, "max_youtube_attempts": 2}
    else:
        assert json.loads(err)["error"]["code"] == "ACCOUNT_CHANGED"
    assert "fixture-access" not in out + err
    assert channel not in out + err
    assert calls == ["GET", "GET"]
    assert QuotaLedger(Storage(tmp_path / "state.sqlite")).status()["used"]["general_units"] == 2
