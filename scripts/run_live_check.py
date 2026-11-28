"""Scheduled provider probe for a dedicated read-only Google grant."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from youtube_mcp.auth import AuthService, Credentials, DesktopClient, GoogleOAuth
from youtube_mcp.provider import CHANNEL_ID, YouTubeDataProvider
from youtube_mcp.quota import READ_ATTEMPTS, QuotaCost, QuotaLedger
from youtube_mcp.schemas import ToolError
from youtube_mcp.storage import ApiCache, Storage

CLIENT_ENV = "YOUTUBE_OAUTH_CLIENT_JSON"
GRANT_ENV = "YOUTUBE_LIVE_READ_GRANT"
REPORT_PATH = Path("live-check-report.json")


class ProbeStore:
    """Keep the dedicated CI grant in process memory for one check."""

    def __init__(self, credentials: Credentials | None = None):
        self.credentials = credentials

    def load(self) -> Credentials | None:
        return self.credentials

    def save(self, credentials: Credentials) -> None:
        if credentials.can_write:
            raise ToolError("WRITE_SCOPE_REFUSED", "The probe requires read-only consent.", "Use a read-only test grant.")
        self.credentials = credentials

    def delete(self) -> None:
        self.credentials = None


def _parse_grant(client: DesktopClient, raw_grant: str) -> Credentials:
    try:
        value = json.loads(raw_grant)
        if not isinstance(value, dict) or set(value) != {"account_id", "channel_id", "refresh_token"}:
            raise ValueError
        account, channel, refresh = (value[k] for k in ("account_id", "channel_id", "refresh_token"))
        if not all(isinstance(item, str) and item.strip() for item in (account, channel, refresh)):
            raise ValueError
        if not CHANNEL_ID.fullmatch(channel):
            raise ValueError
        return Credentials(client.client_id, account, channel, "", refresh, 0)
    except (ValueError, TypeError):
        raise ToolError("LIVE_GRANT_INVALID", "The CI grant is malformed.", "Provision a dedicated read-only grant.") from None


def _quota(path: Path) -> QuotaLedger:
    return QuotaLedger(Storage(path), daily=QuotaCost(READ_ATTEMPTS, 0, READ_ATTEMPTS), course_reserve=0)


def _probe(client: DesktopClient, credentials: Credentials, state: Path) -> dict:
    quota = _quota(state)
    oauth = GoogleOAuth()
    auth = AuthService(ProbeStore(credentials), lambda: client, oauth, purge=lambda _: None)
    provider = YouTubeDataProvider(auth.session, quota=quota, cache=ApiCache(quota.storage))
    try:
        session = auth.session()
        if oauth.subject(session.access_token) != credentials.account_id:
            raise ToolError("ACCOUNT_CHANGED", "The test account changed.", "Provision the intended test grant.")
        if provider.authorized_channel_id(session) != credentials.channel_id:
            raise ToolError("CHANNEL_CHANGED", "The test channel changed.", "Provision the intended test grant.")
        return {
            "channel_verified": True,
            "max_youtube_attempts": READ_ATTEMPTS,
            "youtube_attempts": quota.status()["used"]["general_units"],
        }
    finally:
        provider.close()
        oauth.close()


def run_live_check(output_path: Path = REPORT_PATH) -> int:
    credentials_json = os.environ.get(GRANT_ENV, "").strip()
    client_json = os.environ.get(CLIENT_ENV, "").strip()
    if not credentials_json or not client_json:
        report = {
            "status": "skipped",
            "live_coverage": "unavailable",
            "reason": "Configure both the Desktop client and a dedicated read-only grant.",
            "max_youtube_attempts": READ_ATTEMPTS,
        }
    else:
        try:
            client = DesktopClient.from_json(client_json)
            credentials = _parse_grant(client, credentials_json)
            with TemporaryDirectory(prefix="high16-live-") as directory:
                result = _probe(client, credentials, Path(directory) / "probe.sqlite")
            report = {"status": "passed", "live_coverage": "verified", "result": result}
        except ToolError as error:
            report = {"status": "failed", "live_coverage": "error", "code": error.code}
        except Exception:
            # Avoid publishing provider exceptions, command output or credential values in CI artifacts.
            report = {"status": "failed", "live_coverage": "error", "code": "LIVE_CHECK_ERROR"}
    text = json.dumps(report, indent=2)
    output_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return int(report["status"] == "failed")


def provision(client_path: Path, repo: str) -> int:
    """Obtain explicit read-only consent and send the new grant directly to Actions."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Provisioning requires an interactive terminal.", file=sys.stderr)
        return 1
    if shutil.which("gh") is None:
        print("Install and sign in to GitHub CLI before starting Google consent.", file=sys.stderr)
        return 1
    try:
        client = DesktopClient.from_file(client_path)
        store = ProbeStore()
        oauth = GoogleOAuth()
        auth = AuthService(store, lambda: client, oauth, purge=lambda _: None)
        try:
            with TemporaryDirectory(prefix="high16-provision-") as directory:
                quota = _quota(Path(directory) / "probe.sqlite")
                provider = YouTubeDataProvider(auth.session, quota=quota, cache=ApiCache(quota.storage))
                try:
                    auth.login(provider.authorized_channel_id)
                finally:
                    provider.close()
        finally:
            oauth.close()
        grant = store.load()
        if grant is None or not grant.channel_id:
            print("The dedicated test account needs a YouTube channel.", file=sys.stderr)
            return 1
        # gh reads the value from stdin and encrypts it for the GitHub Actions environment.
        payload = json.dumps({
            "account_id": grant.account_id, "channel_id": grant.channel_id, "refresh_token": grant.refresh_token,
        })
        result = subprocess.run(
            ["gh", "secret", "set", GRANT_ENV, "--repo", repo, "--env", "youtube-live-check"],
            input=payload, text=True, capture_output=True, check=False,
        )
        if result.returncode:
            print("GitHub CLI could not store the grant. Check your sign-in and environment access.", file=sys.stderr)
            return 1
        print("Dedicated read-only grant stored in the youtube-live-check Actions environment.")
        return 0
    except ToolError as error:
        print(error.code, file=sys.stderr)
        return 1
    except OSError:
        print("Provisioning needs GitHub CLI and readable local configuration.", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provision", type=Path, metavar="DESKTOP_CLIENT_JSON")
    parser.add_argument("--repo", default="AnshRupavatia/High16-YouTube-MCP-Server")
    args = parser.parse_args()
    return provision(args.provision, args.repo) if args.provision else run_live_check()


if __name__ == "__main__":
    raise SystemExit(main())
