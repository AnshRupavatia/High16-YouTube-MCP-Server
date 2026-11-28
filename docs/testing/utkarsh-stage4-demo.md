# Utkarsh Stage 4 Demo Runbook (`FR-3`, `FR-4`, `brain-query`)

Prepared for Saturday Stage 4 review against `tests/team_fixture.py`.

## 1. Live `FR-3` & `FR-4` MCP stdio demo

Run from the repository root in PowerShell:

```powershell
$python = (Get-Command python).Source
$fixture = (Resolve-Path tests/team_fixture.py).Path
$db = Join-Path $env:TEMP ("high16-utkarsh-" + [guid]::NewGuid().ToString("N") + ".sqlite")
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name recommend_videos --tool-arg 'topic=optics' 'count=2'
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name analyze_engagement --tool-arg 'granularity=quarter'
```

Expected highlights:
- `recommend_videos` returns ranked candidates with score reasons and excludes already-liked/playlist videos.
- `analyze_engagement` reports `provenance.watch_history_available: false`, distinct `sources` breakdowns, duration buckets, and quarterly trends.

## 2. Live `brain-query` walkthrough (`SK-5`)

Prompt: *"What date sources does FR-4 use for liked videos, subscriptions, and playlist items, and is watch history available?"*
- Start at `brain/index.md` -> follow `[[engagement-date-provenance]]` (`brain/resources/engagement-date-provenance.md`).
- Cite `docs/adr/0003-analytics-date-provenance.md` and append the query run to `brain/log.md`.

## 3. End-to-end requirement trace (`FR-4.2`)

1. **Brain note:** [engagement-date-provenance.md](../../brain/resources/engagement-date-provenance.md)
2. **ADR:** [0003-analytics-date-provenance.md](../adr/0003-analytics-date-provenance.md) (`TBD-3`)
3. **Code:** [engagement.py](../../src/youtube_mcp/engagement.py) (`_entry_date`, `_to_period`, `_ranked_channels`)
4. **Tests:** [test_engagement.py](../../tests/test_engagement.py) & [test_mcp_analytics.py](../../tests/test_mcp_analytics.py)
5. **Defect & regression:** `DEF-002` in [defect-log.md](defect-log.md) (`38d3b01`)
6. **Traceability:** [traceability.md](../traceability.md)
