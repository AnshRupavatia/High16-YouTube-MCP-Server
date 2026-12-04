# MCP tool and resource reference

Connect over stdio using the [user guide](playlist.md). Call `tools/list` for the authoritative JSON input schema for each tool, including optional weights, defaults, accepted fields and limits. Use integers for durations and counts. Unknown fields are rejected. The [generated input schemas](mcp-schemas.json) are available offline. Regenerate them with `uv run python scripts/generate_mcp_schemas.py`. The table describes tool-specific results, and the response section describes the common envelope.

| Tool | Example arguments | Main result |
| --- | --- | --- |
| `get_video_details` | `{"video":"vidsrc00001"}` | Video ID, duration, language and metadata. |
| `find_similar_videos` | `{"video":"vidsrc00001","max_results":5}` | Ranked videos with scores, score components and metadata. |
| `find_similar_channels` | `{"channel":"@opticsacademy","max_results":5}` | Ranked channels with scores, shared topics and confidence. |
| `recommend_videos` | `{"topic":"optics","max_seconds":900,"language":"en","count":5}` | Recommendations, score reasons, profile summary and any sampling notice. |
| `analyze_engagement` | `{"granularity":"month","period_a":"2025-01","period_b":"2026-01"}` | Source breakdowns, trends, sampling provenance, period comparison and duration buckets. Channel ranking entries include the stable `channel_id`. |
| `propose_playlist` | `{"topic":"Laser interferometry","target_seconds":590,"max_seconds":600,"count":1,"seed_video_ids":["vidsrch0001"]}` | Proposal ID, ordered preview, running totals, failed constraints and estimated insertion cost. |
| `create_playlist` | `{"proposal_id":"<32 lowercase hexadecimal characters>"}` | Saved state, URL when available, per-item outcomes and analysis. Use the ID returned by a locally approved proposal. |
| `auth_status` | `{}` | Redacted authorization status. |
| `quota_status` | `{}` | Quota tracked by the server. |

Synthetic video and channel references above are for the combined fixture. The live CLI uses the signed-in YouTube account.

## Responses

Successful MCP responses expose `structuredContent.summary` and `structuredContent.data`. The summary is one plain-language sentence built from the result's counts, scores, durations and quota; it never repeats YouTube titles, descriptions, tags or channel names, which stay in `youtube_metadata`. Errors set `isError` and expose `structuredContent.error` with `code`, `message` and `recovery_hint`. Client code should inspect the playlist state even on a successful transport call. A result marked `writing`, `reconcile` or `stopped` can include incomplete work. Review the recorded outcome in those cases.

Only `create_playlist` can write to YouTube. Preview the proposal and obtain explicit local approval through the separate terminal before calling it.

## Resources

- `youtube://quota` returns the quota status as JSON.
- `youtube://skills` lists the installed skill folders available to the current server.
