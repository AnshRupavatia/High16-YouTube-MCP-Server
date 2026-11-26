import importlib.util
import json
import sys
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "run_live_check", Path(__file__).resolve().parents[1] / "scripts" / "run_live_check.py",
)
_MOD = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(_MOD)
run_live_check = _MOD.run_live_check


def test_live_check_skips_when_unconfigured(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_OAUTH_CLIENT_JSON", raising=False)
    monkeypatch.delenv("YOUTUBE_MCP_OAUTH_CLIENT_FILE", raising=False)
    report_path = tmp_path / "report.json"
    code = run_live_check(output_path=report_path)
    assert code == 0
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["status"] == "skipped"
    assert data["live_coverage"] == "unavailable"


def test_live_check_passes_with_mocked_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_OAUTH_CLIENT_JSON", '{"installed":{"client_id":"cid"}}')
    report_path = tmp_path / "report.json"
    cmd = [
        sys.executable,
        "-c",
        'import json; print(json.dumps({"live_check":"passed","channel_verified":True,"max_youtube_attempts":2}))',
    ]
    code = run_live_check(output_path=report_path, cli_cmd=cmd)
    assert code == 0
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["status"] == "passed"
    assert data["result"]["channel_verified"] is True


def test_live_check_handles_missing_keyring_session(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_OAUTH_CLIENT_JSON", '{"installed":{"client_id":"cid"}}')
    report_path = tmp_path / "report.json"
    cmd = [
        sys.executable,
        "-c",
        'import sys; sys.stderr.write("{\\"error\\":{\\"code\\":\\"REAUTH_REQUIRED\\"}}"); sys.exit(1)',
    ]
    code = run_live_check(output_path=report_path, cli_cmd=cmd)
    assert code == 0
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["status"] == "skipped"
    assert data["live_coverage"] == "unavailable"
