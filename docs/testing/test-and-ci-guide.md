# Test and CI guide

Owner: Utkarsh Rastogi (`NFR-11`, `NFR-16`, `NFR-17`, `BR-6`, `TQ-1`–`TQ-5`)

## Automated PR CI (`.github/workflows/ci.yml`)

Runs on every `pull_request` and push to `main` across `ubuntu-latest` and `windows-latest`:

1. `uv sync --locked --extra test` — install locked dependencies.
2. `uv run ruff check src tests scripts` — lint all source, test, and script files.
3. `uv run pytest --cov=youtube_mcp --cov-report=term-missing` — run fixture-only unit, integration, and stdio MCP system tests (zero live YouTube API calls).
4. `uv run python scripts/generate_mcp_schemas.py --check` ? verify the generated tool input schema snapshot.
5. `uv run python scripts/validate_repo.py` — validate `SKILL.md` frontmatter and `brain/` citations (`SK-6`), resolve all `[[wikilinks]]` in `brain/` (`SB-1`), and scan for accidental secrets (`NFR-11`).

## Scheduled Live Check (`.github/workflows/live-check.yml`)

Runs on `main` daily at 06:00 UTC (11:30 IST) and on manual dispatch. The hosted probe refreshes a dedicated read-only grant in memory, verifies the expected account and channel, and limits YouTube Data API usage to two GET attempts. `live-check-report.json` records the outcome and, on success, the actual number of attempts. A missing secret produces `skipped`; expired, mismatched or malformed credentials produce `failed` with a redacted error code.

### Provision the dedicated account once

1. In GitHub, use the `youtube-live-check` Actions environment restricted to `main`. Add the project's Desktop client JSON as that environment's `YOUTUBE_OAUTH_CLIENT_JSON` secret. Keep the local JSON outside the repository.
2. With GitHub CLI installed and signed in, run the following in a local terminal. In the Google prompt, choose a **dedicated test account** with a YouTube channel and approve read-only access. The script sends the grant directly to GitHub as `YOUTUBE_LIVE_READ_GRANT` without printing it or saving it to disk.

   ```powershell
   uv run --locked python scripts/run_live_check.py --provision 'PATH_TO_DESKTOP_CLIENT_JSON'
   ```

3. After this workflow is merged, dispatch **Live Check (Scheduled)** from `main`. Save the run link and confirm the report says `passed`, `channel_verified: true` and at most two attempts. Renew the grant through the same consent step if Google Testing-mode authorization expires. [Google Desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)

## Per-module coverage (`38d3b01`, Windows, Python 3.12.0)

| Module | Statements | Missed | Coverage | Target (`NFR-16`) |
| --- | --- | --- | --- | --- |
| `src/youtube_mcp/schemas.py` | 90 | 0 | **100%** | — |
| `src/youtube_mcp/storage.py` | 46 | 0 | **100%** | — |
| `src/youtube_mcp/playlist_selection.py` | 48 | 0 | **100%** | ≥80% |
| `src/youtube_mcp/engagement.py` | 149 | 2 | **99%** | — |
| `src/youtube_mcp/recommendations.py` | 142 | 1 | **99%** | — |
| `src/youtube_mcp/proposal_store.py` | 55 | 1 | **98%** | — |
| `src/youtube_mcp/playlists.py` | 103 | 4 | **96%** | ≥80% |
| `src/youtube_mcp/quota.py` | 114 | 7 | **94%** | — |
| `src/youtube_mcp/similarity.py` | 336 | 20 | **94%** | ≥80% |
| `src/youtube_mcp/provider.py` | 301 | 20 | **93%** | — |
| `src/youtube_mcp/auth.py` | 304 | 41 | **87%** | — |
| `src/youtube_mcp/cli.py` | 100 | 21 | **79%** | — |
| `src/youtube_mcp/approval.py` | 52 | 14 | **73%** | — |
| `src/youtube_mcp/server.py` | 77 | 51 | **34%*** | — |
| **TOTAL** | **1917** | **182** | **91%** | — |

*\*Note: `server.py` stdio handlers execute in subprocesses during `test_mcp_*.py` and `test_team_workflow.py`, so in-process line coverage excludes those subprocess lines.*

## Clean setup & install rehearsal (`NFR-18`)

- **Date / Commit:** 2026-11-27 (`44da007` on Windows 11, Python 3.12.0, `uv 0.11.3`)
- **Steps timed:** `uv sync --extra test` + `uv run pytest` (27.84 s) + stdio MCP `recommend_videos` & `analyze_engagement` call against `tests/team_fixture.py` (1.86 s)
- **Total observed time:** **< 1 minute** (well within the `< 30 minutes` `NFR-18` target).
