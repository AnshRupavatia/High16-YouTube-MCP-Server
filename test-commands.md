# MCP & CLI Test Commands (PowerShell 5.1)

Copy-paste commands to test every CLI subcommand, MCP resource, and all 9 MCP tools individually from Windows PowerShell.

---

## Step 0: One-Time Setup per PowerShell Window

Run this once in PowerShell before running the tool commands below:

```powershell
cd C:\etc\se\project
$env:YOUTUBE_MCP_OAUTH_CLIENT_FILE = "C:\private\desktop-client.json"

function Invoke-YtMcp {
    param(
        [Parameter(Mandatory)][string]$Tool,
        [string]$ArgsJson = "{}",
        [switch]$Offline
    )
    $env:_MCP_TOOL = $Tool
    $env:_MCP_ARGS = $ArgsJson
    $env:_MCP_OFFLINE = if ($Offline) { "1" } else { "0" }
    .\.venv\Scripts\python.exe -c "import asyncio, json, os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    offline = os.environ['_MCP_OFFLINE'] == '1'
    cmd = r'.\.venv\Scripts\python.exe' if offline else r'.\.venv\Scripts\youtube-mcp.exe'
    args = [r'tests\team_fixture.py', r'.venv\high16-demo.sqlite'] if offline else ['run', '--skills-dir', 'skills']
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
}
```

> **Tip:** Add `-Offline` to the end of any `Invoke-YtMcp` call to run against the synthetic fixture (`tests/team_fixture.py`) instead of live YouTube (0 API quota used).

---

## 1. CLI & Discovery Commands (1 Command Each)

```powershell
# List all 9 MCP tools over stdio
Invoke-YtMcp list_tools

# Read MCP resources
Invoke-YtMcp "youtube://quota"
Invoke-YtMcp "youtube://skills"

# CLI status & channel verification
.\.venv\Scripts\youtube-mcp.exe status
.\.venv\Scripts\youtube-mcp.exe live-check
```

---

## 2. `auth_status` (1 Command — No Parameters)

```powershell
Invoke-YtMcp auth_status
```

---

## 3. `quota_status` (1 Command — No Parameters)

```powershell
Invoke-YtMcp quota_status
```

---

## 4. `get_video_details` (4 Commands — Different Video Formats & Error Case)

```powershell
# 1. By 11-character video ID (SDLC lecture)
Invoke-YtMcp get_video_details '{"video":"kSU2MPeptpM"}'

# 2. By full watch URL
Invoke-YtMcp get_video_details '{"video":"https://www.youtube.com/watch?v=OaaXHJX0Pok"}'

# 3. By short youtu.be URL
Invoke-YtMcp get_video_details '{"video":"https://youtu.be/6C-xmYnZ_Rc"}'

# 4. Negative test: malformed ID -> returns INVALID_ID (0 API calls)
Invoke-YtMcp get_video_details '{"video":"not_a_valid_id"}'
```

---

## 5. `find_similar_videos` (4 Commands — Different Videos, Weights & Offline Fixture)

```powershell
# 1. Default weights on Gate Smashers SDLC video (top 5)
Invoke-YtMcp find_similar_videos '{"video":"kSU2MPeptpM","max_results":5}'

# 2. Different topic/video via youtu.be link (top 3)
Invoke-YtMcp find_similar_videos '{"video":"https://youtu.be/pAnGwRiQ4-4","max_results":3}'

# 3. Custom weights (prioritize category & duration over text)
Invoke-YtMcp find_similar_videos '{"video":"SaCYkPD4_K0","max_results":5,"weights":{"text_tfidf":0.25,"category":0.35,"duration":0.25,"language":0.1,"same_channel":0.05}}'

# 4. Offline synthetic fixture check (0 YouTube quota)
Invoke-YtMcp find_similar_videos '{"video":"vidsrc00001","max_results":5}' -Offline
```

---

## 6. `find_similar_channels` (4 Commands — Different Channels & Reference Formats)

```powershell
# 1. Gaming creator by @handle
Invoke-YtMcp find_similar_channels '{"channel":"@BeastBoyShub","max_results":5}'

# 2. Entertainment creator by @handle
Invoke-YtMcp find_similar_channels '{"channel":"@MrBeast","max_results":5}'

# 3. Educational creator by full /@handle URL
Invoke-YtMcp find_similar_channels '{"channel":"https://www.youtube.com/@3blue1brown","max_results":5}'

# 4. By UC... channel ID (@PewDiePie, top 3)
Invoke-YtMcp find_similar_channels '{"channel":"UC-lHJZR3Gqxm24_Vd_AJ5Yw","max_results":3}'
```

---

## 7. `recommend_videos` (4 Commands — Different Topics, Filters & Library Mode)

```powershell
# 1. Topic-filtered English recommendations (max 30 min)
Invoke-YtMcp recommend_videos '{"topic":"SDLC","max_seconds":1800,"language":"en","count":5}'

# 2. Short Python tutorials (max 15 min)
Invoke-YtMcp recommend_videos '{"topic":"python","max_seconds":900,"language":"en","count":4}'

# 3. Pure library profile (no topic filter; uses your playlists/likes/subscriptions)
Invoke-YtMcp recommend_videos '{"count":5}'

# 4. Offline synthetic fixture check (0 YouTube quota)
Invoke-YtMcp recommend_videos '{"topic":"optics","max_seconds":900,"language":"en","count":5}' -Offline
```

---

## 8. `analyze_engagement` (3 Commands — Month, Quarter & Period Comparison)

```powershell
# 1. Monthly trend breakdown
Invoke-YtMcp analyze_engagement '{"granularity":"month"}'

# 2. Quarterly trend breakdown
Invoke-YtMcp analyze_engagement '{"granularity":"quarter"}'

# 3. Two-period comparison (month over month)
Invoke-YtMcp analyze_engagement '{"granularity":"month","period_a":"2026-11","period_b":"2026-12"}'
```

---

## 9. `propose_playlist` (4 Commands — Count, Target Duration, Seeded & Infeasible Cases)

```powershell
# 1. Exact count + min/max duration + English filter
Invoke-YtMcp propose_playlist '{"topic":"SDLC","title":"SDLC-Quick","count":3,"min_seconds":120,"max_seconds":900,"language":"en","visibility":"private"}'

# 2. Target total duration (~30 minutes +/- 10%) without fixed count
Invoke-YtMcp propose_playlist '{"topic":"python tutorial","title":"Python-30m","target_seconds":1800,"max_seconds":900,"language":"en"}'

# 3. Infeasible constraints test (shows failed_constraints; cannot be approved)
Invoke-YtMcp propose_playlist '{"topic":"SDLC","count":20,"min_seconds":3000,"max_seconds":3100}'

# 4. Offline seeded playlist preview (0 YouTube quota)
Invoke-YtMcp propose_playlist '{"topic":"Laser interferometry","target_seconds":590,"max_seconds":600,"count":1,"language":"en","seed_video_ids":["vidsrch0001"]}' -Offline
```

---

## 10. `create_playlist` (3 Commands — Safety Gate, Approved Write & Idempotent Replay)

Replace `<PROPOSAL_ID>` with a `proposal_id` returned by `propose_playlist` above:

```powershell
# 1. Negative safety test BEFORE approval -> must fail with CONFIRMATION_REQUIRED
Invoke-YtMcp create_playlist '{"proposal_id":"<PROPOSAL_ID>"}'

# 2. Approve in interactive terminal, then create the playlist
.\.venv\Scripts\python.exe -m youtube_mcp.approval --db "C:\Users\vrajv\AppData\Local\high16-youtube-mcp\state.sqlite" <PROPOSAL_ID>
Invoke-YtMcp create_playlist '{"proposal_id":"<PROPOSAL_ID>"}'

# 3. Idempotent replay -> returns the same saved result without creating a duplicate
Invoke-YtMcp create_playlist '{"proposal_id":"<PROPOSAL_ID>"}'
```

*(For an offline simulated creation, use `-Offline` on `create_playlist` and pass `--db ".venv\high16-demo.sqlite"` to `youtube_mcp.approval`.)*
