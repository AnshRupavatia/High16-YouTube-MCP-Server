@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv\Scripts\python.exe not found in %CD%.
    echo Run: uv sync --locked --extra test
    pause
    exit /b 1
)

set "OFFLINE=0"
if /i "%~1"=="--offline" set "OFFLINE=1"
if "%OFFLINE%"=="1" goto :launch

if not defined YOUTUBE_MCP_OAUTH_CLIENT_FILE (
    if exist "C:\private\desktop-client.json" set "YOUTUBE_MCP_OAUTH_CLIENT_FILE=C:\private\desktop-client.json"
)

if defined YOUTUBE_MCP_OAUTH_CLIENT_FILE (
    if exist "%YOUTUBE_MCP_OAUTH_CLIENT_FILE%" goto :check_auth
)

echo.
echo OAuth Desktop JSON file not found in YOUTUBE_MCP_OAUTH_CLIENT_FILE.
set /p "OAUTH_INPUT=Paste path to your Desktop OAuth JSON (or press Enter for offline demo): "
if "%OAUTH_INPUT%"=="" (
    set "OFFLINE=1"
    goto :launch
)
set "OAUTH_INPUT=%OAUTH_INPUT:"=%"
if not exist "%OAUTH_INPUT%" (
    echo [ERROR] File not found: %OAUTH_INPUT%
    pause
    exit /b 1
)
set "YOUTUBE_MCP_OAUTH_CLIENT_FILE=%OAUTH_INPUT%"

:check_auth
echo.
echo [1/3] Checking YouTube OAuth login...
.\.venv\Scripts\python.exe -c "import json, subprocess, sys; r=subprocess.run([r'.\.venv\Scripts\youtube-mcp.exe','status'], capture_output=True, text=True); d=json.loads(r.stdout) if r.returncode==0 else {}; a=d.get('auth',{}); sys.exit(0 if a.get('stored_credentials') and a.get('has_channel') else (2 if a.get('stored_credentials') else 1))"
set "AUTH_RC=%ERRORLEVEL%"

if "%AUTH_RC%"=="2" (
    echo Stored login has no YouTube channel cached; refreshing login...
    .\.venv\Scripts\youtube-mcp.exe logout >nul 2>&1
    set "AUTH_RC=1"
)
if "%AUTH_RC%"=="1" (
    echo Opening browser for Google OAuth sign-in...
    .\.venv\Scripts\youtube-mcp.exe login
    if errorlevel 1 (
        echo [ERROR] OAuth login failed. Re-run start.bat or pass --offline for fixture demo.
        pause
        exit /b 1
    )
)

echo.
echo [2/3] Verifying live YouTube channel and quota...
.\.venv\Scripts\youtube-mcp.exe live-check
.\.venv\Scripts\youtube-mcp.exe status

:launch
echo.
echo [3/3] Starting Frontend + Opening Browser + Preparing MCP Terminal...
.\.venv\Scripts\python.exe -c "import pathlib; exec(pathlib.Path(r'%~f0').read_text(encoding='utf-8').rsplit('# === LAUNCHER ===', 1)[1])"
exit /b %ERRORLEVEL%

# === LAUNCHER ===
import os
import pathlib
import socket
import subprocess
import tempfile

repo = pathlib.Path.cwd()
offline = os.environ.get("OFFLINE") == "1"

with socket.socket() as sock:
    port = 8765 if sock.connect_ex(("127.0.0.1", 8765)) != 0 else 0

if offline:
    web_cmd = rf'& ".\.venv\Scripts\python.exe" tests\team_fixture.py .venv\high16-demo.sqlite --web --port {port}'
    default_offline = "1"
    mode_label = "OFFLINE FIXTURE DEMO"
    db_expr = r'(Resolve-Path ".\.venv\high16-demo.sqlite").Path'
else:
    web_cmd = rf'& ".\.venv\Scripts\youtube-mcp.exe" web --port {port}'
    default_offline = "0"
    mode_label = "LIVE YOUTUBE"
    db_expr = r'(.\.venv\Scripts\python.exe -c "from platformdirs import user_data_path; print(user_data_path(''high16-youtube-mcp'', appauthor=False) / ''state.sqlite'')")'

temp_dir = pathlib.Path(tempfile.gettempdir())
web_ps1 = temp_dir / "high16-web.ps1"
shell_ps1 = temp_dir / "high16-shell.ps1"

web_ps1.write_text(
    f"""$env:PYTHONUNBUFFERED = '1'
Set-Location -LiteralPath '{repo}'
Write-Host 'Starting High16 YouTube Frontend ({mode_label})...' -ForegroundColor Cyan
$opened = $false
{web_cmd} 2>&1 | ForEach-Object {{
    $line = $_.ToString()
    Write-Host $line
    if (-not $opened -and $line -match '(http://127\\.0\\.0\\.1:\\d+/#token=\\S+)') {{
        $opened = $true
        Start-Process $matches[1]
    }}
}}
""",
    encoding="utf-8",
)

shell_ps1.write_text(
    f"""Set-Location -LiteralPath '{repo}'
function Invoke-YtMcp {{
    param(
        [Parameter(Mandatory)][string]$Tool,
        [string]$ArgsJson = '{{}}',
        [switch]$Offline
    )
    $env:_MCP_TOOL = $Tool
    $env:_MCP_ARGS = $ArgsJson
    $env:_MCP_OFFLINE = if ($Offline -or '{default_offline}' -eq '1') {{ '1' }} else {{ '0' }}
    .\\.venv\\Scripts\\python.exe -c "import asyncio, json, os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    offline = os.environ['_MCP_OFFLINE'] == '1'
    cmd = r'.\\.venv\\Scripts\\python.exe' if offline else r'.\\.venv\\Scripts\\youtube-mcp.exe'
    args = [r'tests\\team_fixture.py', r'.venv\\high16-demo.sqlite'] if offline else ['run', '--skills-dir', 'skills']
    p = StdioServerParameters(command=cmd, args=args, env=dict(os.environ))
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        t = os.environ['_MCP_TOOL']
        if t == 'list_tools':
            print(json.dumps([x.name for x in (await s.list_tools()).tools], indent=2))
        elif t.startswith('youtube://'):
            res = await s.read_resource(t)
            print(res.contents[0].text)
        else:
            res = await s.call_tool(t, json.loads(os.environ['_MCP_ARGS']))
            print(json.dumps(json.loads(res.content[0].text), indent=2))
asyncio.run(main())"
}}

function Approve-YtProposal {{
    param([Parameter(Mandatory)][string]$ProposalId)
    $dbPath = {db_expr}
    .\\.venv\\Scripts\\python.exe -m youtube_mcp.approval --db $dbPath $ProposalId
}}

Write-Host ''
Write-Host '=== High16 YouTube MCP Ready ({mode_label}) ===' -ForegroundColor Green
Write-Host 'Frontend opened in your browser (logs are in the "High16 YouTube Frontend" window).'
Write-Host 'Run MCP tools directly from this terminal:'
Write-Host '  Invoke-YtMcp quota_status'
Write-Host '  Invoke-YtMcp auth_status'
Write-Host '  Invoke-YtMcp find_similar_videos ''{{"video":"kSU2MPeptpM","max_results":5}}'''
Write-Host '  Invoke-YtMcp find_similar_channels ''{{"channel":"@BeastBoyShub","max_results":5}}'''
Write-Host '  Invoke-YtMcp propose_playlist ''{{"topic":"SDLC","count":3,"max_seconds":900,"language":"en"}}'''
Write-Host '  Approve-YtProposal <PROPOSAL_ID>'
Write-Host '  Invoke-YtMcp create_playlist ''{{"proposal_id":"<PROPOSAL_ID>"}}'''
Write-Host ''
""",
    encoding="utf-8",
)

if os.environ.get("HIGH16_DRY_RUN") != "1":
    subprocess.Popen(
        [
            "cmd", "/c", "start", "High16 YouTube Frontend",
            "powershell", "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(web_ps1),
        ],
    )
    raise SystemExit(
        subprocess.call(
            ["powershell", "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(shell_ps1)]
        )
    )
