from threading import Thread

import httpx
import pytest
from team_fixture import fixture_services

from youtube_mcp.server import build_tools, tool_dispatcher
from youtube_mcp.web import TOKEN_HEADER, launch_url, web_server


@pytest.fixture
def browser(tmp_path):
    database = tmp_path / "demo.sqlite"
    playlists, features = fixture_services(database)
    dispatch = tool_dispatcher(build_tools(playlists, features), lambda: None)
    with web_server(dispatch, database, 0, demo=True) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            headers = {"Origin": url, TOKEN_HEADER: server.token}
            with httpx.Client(base_url=url, headers=headers, trust_env=False) as client:
                yield client, playlists.store, database, server
        finally:
            server.shutdown()
            thread.join()


def call(client, tool, **arguments):
    return client.post("/api/tool", json={"tool": tool, "arguments": arguments})


def test_browser_serves_assets_and_only_accepts_same_origin(browser):
    client, _, database, _ = browser
    page = client.get("/")
    assert page.status_code == 200
    assert "<title>YouTube Explorer" in page.text
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    for path in ("/style.css", "/app.js"):
        assert client.get(path).status_code == 200
    assert client.get("/api/settings").json() == {"demo": True, "database": str(database.resolve())}
    assert client.get("/api/settings", headers={"Host": "other.test"}).status_code == 403
    assert client.post("/api/tool", headers={"Origin": "http://other.test"}, json={}).status_code == 403
    assert client.post("/api/tool", json={}).status_code == 400
    assert call(client, "find_similar_videos", video="vidsrc00001", max_results=0).json()["error"]["code"] == "INVALID_INPUT"


def test_browser_uses_existing_tools_and_requires_playlist_approval(browser):
    client, store, _, _ = browser
    similar = call(client, "find_similar_videos", video="vidsrc00001", max_results=5)
    assert similar.status_code == 200
    assert similar.json()["data"]["results"][0]["video_id"] == "vidsrch0001"

    preview = call(
        client, "propose_playlist", topic="Laser interferometry", count=1,
        max_seconds=600, target_seconds=590, language="en", seed_video_ids=["vidsrch0001"],
    )
    assert preview.status_code == 200
    proposal = preview.json()["data"]
    assert proposal["total_seconds"] == 590
    assert not proposal["failed_constraints"]
    proposal_id = proposal["proposal_id"]
    creation = call(client, "create_playlist", proposal_id=proposal_id)
    assert creation.status_code == 422
    assert creation.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    # Record approval separately from the browser, as the interactive CLI does.
    assert store.approve(store.get(proposal_id))
    created = call(client, "create_playlist", proposal_id=proposal_id).json()["data"]
    assert created["state"] == "complete"
    assert created["outcomes"] == [{"video_id": "vidsrch0001", "status": "added"}]
    assert call(client, "create_playlist", proposal_id=proposal_id).json()["data"] == created


def test_browser_api_requires_the_session_token(tmp_path):
    """SRS 3.4: a local HTTP transport must require authentication, not just a matching Origin."""
    calls = []

    def dispatch(name, arguments):
        calls.append(name)
        return {"summary": "ok", "data": {}}

    with web_server(dispatch, tmp_path / "t.sqlite", 0) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            assert launch_url(server) == f"{url}/#token={server.token}"
            assert len(server.token) >= 32
            with httpx.Client(base_url=url, trust_env=False) as client:
                # Static assets hold no data and stay public so the page can load and read its token.
                assert client.get("/").status_code == 200
                assert client.get("/api/settings").status_code == 401
                body = {"tool": "quota_status", "arguments": {}}
                for token in (None, "", "wrong-token", server.token[:-1]):
                    headers = {"Origin": url} if token is None else {"Origin": url, TOKEN_HEADER: token}
                    assert client.post("/api/tool", headers=headers, json=body).status_code == 401
                assert calls == []
                ok = client.post("/api/tool", headers={"Origin": url, TOKEN_HEADER: server.token}, json=body)
                assert ok.status_code == 200
                assert calls == ["quota_status"]
        finally:
            server.shutdown()
            thread.join()


def test_each_server_gets_a_distinct_token(tmp_path):
    with web_server(lambda *_: {}, tmp_path / "a.sqlite", 0) as first,             web_server(lambda *_: {}, tmp_path / "b.sqlite", 0) as second:
        assert first.token != second.token
