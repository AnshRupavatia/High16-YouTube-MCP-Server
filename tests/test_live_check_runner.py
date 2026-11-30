import importlib.util
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from youtube_mcp.auth import (
    SCOPES,
    TOKEN_URL,
    USERINFO_URL,
    WRITE_SCOPES,
    Credentials,
    GoogleOAuth,
)
from youtube_mcp.provider import YouTubeDataProvider
from youtube_mcp.quota import QuotaCost, QuotaLedger
from youtube_mcp.storage import Storage

_SPEC = importlib.util.spec_from_file_location(
    "run_live_check", Path(__file__).resolve().parents[1] / "scripts" / "run_live_check.py",
)
assert _SPEC and _SPEC.loader
probe = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(probe)

CHANNEL = "UC" + "a" * 22


@pytest.fixture
def configured(monkeypatch, tmp_path):
    monkeypatch.setenv(probe.CLIENT_ENV, '{"installed":{"client_id":"cid","client_secret":"fixture-client-secret"}}')
    monkeypatch.setenv(probe.GRANT_ENV, json.dumps({
        "account_id": "fixture-subject", "channel_id": CHANNEL, "refresh_token": "fixture-refresh",
    }))
    return tmp_path / "report.json"


def mock_google_and_youtube(
    monkeypatch, *, scopes=SCOPES, subject="fixture-subject", channel=CHANNEL, retry=True, on_read=None,
):
    calls = []

    def oauth_handler(request):
        if str(request.url) == TOKEN_URL:
            assert b"grant_type=refresh_token" in request.content
            return httpx.Response(200, json={
                "access_token": "fixture-access", "token_type": "Bearer",
                "expires_in": 3600, "scope": " ".join(scopes),
            })
        assert str(request.url) == USERINFO_URL
        return httpx.Response(200, json={"sub": subject})

    def youtube_handler(request):
        assert request.method == "GET"
        assert request.url.path.endswith("/channels")
        assert request.url.params["mine"] == "true"
        calls.append(request.method)
        if on_read is not None:
            on_read()
        if retry and len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"items": [{"id": channel}]})

    monkeypatch.setattr(probe, "GoogleOAuth", lambda: GoogleOAuth(httpx.MockTransport(oauth_handler)))
    monkeypatch.setattr(probe, "YouTubeDataProvider", lambda *args, **kwargs: YouTubeDataProvider(
        *args, **kwargs, transport=httpx.MockTransport(youtube_handler), wait=lambda _: None,
    ))
    return calls


def test_desktop_configuration_alone_skips(configured, monkeypatch):
    monkeypatch.delenv(probe.GRANT_ENV)
    assert probe.run_live_check(configured) == 0
    assert json.loads(configured.read_text())["live_coverage"] == "unavailable"


def test_scheduled_probe_verifies_identity_and_reports_actual_quota(configured, monkeypatch, capsys):
    calls = mock_google_and_youtube(monkeypatch)
    assert probe.run_live_check(configured) == 0
    assert calls == ["GET", "GET"]
    report = configured.read_text()
    captured = capsys.readouterr()
    assert json.loads(report) == {
        "status": "passed", "live_coverage": "verified",
        "result": {"channel_verified": True, "max_youtube_attempts": 2, "youtube_attempts": 2},
    }
    for secret in ("fixture-refresh", "fixture-access", "fixture-client-secret", CHANNEL):
        assert secret not in report + captured.out + captured.err


def test_probe_reports_attempt_even_if_pacific_day_changes(configured, monkeypatch):
    clock = datetime.fromisoformat("2026-11-29T07:59:59+00:00").timestamp()
    monkeypatch.setattr(probe, "_quota", lambda path: QuotaLedger(
        Storage(path), daily=QuotaCost(2, 0, 2), course_reserve=0, clock=lambda: clock,
    ))

    def roll_over():
        nonlocal clock
        clock += 2

    calls = mock_google_and_youtube(monkeypatch, retry=False, on_read=roll_over)
    assert probe.run_live_check(configured) == 0
    assert calls == ["GET"]
    assert json.loads(configured.read_text())["result"]["youtube_attempts"] == 1


@pytest.mark.parametrize(("options", "error", "attempts"), [
    ({"scopes": WRITE_SCOPES}, "REAUTH_REQUIRED", 0),
    ({"subject": "unexpected"}, "ACCOUNT_CHANGED", 0),
    ({"channel": "UC" + "b" * 22}, "CHANNEL_CHANGED", 2),
])
def test_scheduled_probe_fails_closed(configured, monkeypatch, options, error, attempts):
    calls = mock_google_and_youtube(monkeypatch, **options)
    assert probe.run_live_check(configured) == 1
    assert len(calls) == attempts
    assert json.loads(configured.read_text()) == {"status": "failed", "live_coverage": "error", "code": error}


def test_provision_rejects_noninteractive_input(configured, monkeypatch):
    monkeypatch.setattr(probe.sys.stdin, "isatty", lambda: False)
    assert probe.provision(configured, "owner/repo") == 1


def test_provision_sends_dedicated_grant_only_on_stdin(configured, monkeypatch, capsys):
    configured.write_text('{"installed":{"client_id":"cid","client_secret":"fixture-client-secret"}}')
    monkeypatch.setattr(probe.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(probe.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "fixture-gh")

    class FakeAuth:
        def __init__(self, store, *_args, **_kwargs):
            self.store = store

        def login(self, _resolve_channel):
            self.store.save(Credentials("cid", "fixture-subject", CHANNEL, "fixture-access", "fixture-refresh", 0))

        def session(self):
            raise AssertionError("Consent uses the issued grant directly to verify the channel.")

    monkeypatch.setattr(probe, "AuthService", FakeAuth)
    monkeypatch.setattr(probe, "YouTubeDataProvider", lambda *_args, **_kwargs: Mock())

    def fake_run(args, *, input, **_kwargs):
        assert args == [
            "gh", "secret", "set", probe.GRANT_ENV, "--repo", "owner/repo", "--env", "youtube-live-check",
        ]
        assert json.loads(input) == {
            "account_id": "fixture-subject", "channel_id": CHANNEL, "refresh_token": "fixture-refresh",
        }
        return probe.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    assert probe.provision(configured, "owner/repo") == 0
    captured = capsys.readouterr()
    assert "fixture-refresh" not in captured.out + captured.err
