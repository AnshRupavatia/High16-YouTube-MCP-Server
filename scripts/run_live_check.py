"""Scheduled quota-limited live YouTube API check runner (BR-6, TQ-5)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_live_check(
    output_path: Path = Path("live-check-report.json"),
    cli_cmd: list[str] | None = None,
) -> int:
    """Run `youtube-mcp live-check` when secrets exist, or emit a skipped report."""
    client_file = os.environ.get("YOUTUBE_MCP_OAUTH_CLIENT_FILE", "").strip()
    client_json = os.environ.get("YOUTUBE_OAUTH_CLIENT_JSON", "").strip()
    temp_file: Path | None = None

    try:
        if not client_file and not client_json:
            report = {
                "status": "skipped",
                "reason": "YOUTUBE_OAUTH_CLIENT_JSON and YOUTUBE_MCP_OAUTH_CLIENT_FILE are not configured.",
                "live_coverage": "unavailable",
                "max_youtube_attempts": 2,
            }
            output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(report))
            return 0

        env = os.environ.copy()
        if not client_file and client_json:
            fd, raw_path = tempfile.mkstemp(prefix="yt-oauth-", suffix=".json")
            os.close(fd)
            temp_file = Path(raw_path)
            temp_file.write_text(client_json, encoding="utf-8")
            try:
                os.chmod(temp_file, 0o600)
            except OSError:
                pass
            env["YOUTUBE_MCP_OAUTH_CLIENT_FILE"] = str(temp_file)

        cmd = cli_cmd or [sys.executable, "-m", "youtube_mcp.cli", "live-check"]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)

        if proc.returncode == 0:
            payload = json.loads(proc.stdout.strip() or "{}")
            report = {
                "status": "passed",
                "live_coverage": "verified",
                "result": payload,
            }
            output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(report))
            return 0

        stderr_text = proc.stderr.strip()
        if "REAUTH_REQUIRED" in stderr_text or "INTERACTIVE_LOGIN_REQUIRED" in stderr_text:
            report = {
                "status": "skipped",
                "reason": "No saved non-interactive OAuth session available in CI keyring.",
                "live_coverage": "unavailable",
                "stderr": stderr_text,
            }
            output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(report))
            return 0

        report = {
            "status": "failed",
            "live_coverage": "error",
            "returncode": proc.returncode,
            "stderr": stderr_text,
        }
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report), file=sys.stderr)
        return proc.returncode
    finally:
        if temp_file is not None and temp_file.exists():
            temp_file.unlink()


if __name__ == "__main__":
    raise SystemExit(run_live_check())
