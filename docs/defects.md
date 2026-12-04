# Defect and regression log

Tracked defects discovered during integration review and verified with regression tests (`TQ-8`).

| ID | Area / Requirement | Summary | Root cause | Fix & commit | Regression test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `DEF-001` | Vraj · `FR-2` | Full topic-search page displaced all channels found from similar videos. | Topic search results filled the candidate cap before similar-video channels were merged. | Preserve both sources in the bounded pool and exclude source before applying limit (`38d3b01`, `src/youtube_mcp/similarity.py`). | `tests/test_similarity.py` | **Fixed & verified** |
| `DEF-002` | Utkarsh · `FR-4` | Aggregating channels by display title merged distinct channels and reported a channel rename as new activity. | `engagement.py` keyed channel counters by `channel_title` instead of `channel_id`. | Key grouping and period comparisons by `channel_id` while preserving display names in output (`38d3b01`, `src/youtube_mcp/engagement.py`). | `test_engagement_groups_channels_by_id_across_names_and_periods` in `tests/test_engagement.py` | **Fixed & verified** |
| `DEF-003` | Ansh · `FR-5` | A count shortfall also reported a duration failure even when the preview met the target duration. | Feasibility check coupled count shortfall with duration failure. | Report each failed constraint independently in `src/youtube_mcp/playlist_selection.py` (`38d3b01`). | `tests/test_playlists.py` | **Fixed & verified** |

## Follow-up defects

| GitHub issue | Defect | Regression evidence and status |
| --- | --- | --- |
| [#15](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/issues/15) | Local browser API accepted requests without a session token. | `tests/test_web.py` checks rejection without the launch token in the local fix. |
| [#19](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/issues/19) | A playlist language filter discarded videos with unknown language metadata. | `tests/test_playlists.py` covers a video retained with unverified language in the local fix. |
| [#20](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/issues/20) | Later calls could still contact YouTube after the provider reported daily quota exhaustion. | `tests/test_provider.py` verifies later calls are rejected before an HTTP request in the local fix. |

See the [test results](testing.md#execution-results) for the combined local run. GitHub issues track merge and review status.
