# Defect and regression log

Tracked defects discovered during integration review and verified with regression tests (`TQ-8`).

| ID | Area / Requirement | Summary | Root cause | Fix & commit | Regression test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `DEF-001` | Vraj · `FR-2` | Full topic-search page displaced all channels found from similar videos. | Topic search results filled the candidate cap before similar-video channels were merged. | Preserve both sources in the bounded pool and exclude source before applying limit (`38d3b01`, `src/youtube_mcp/similarity.py`). | `tests/test_similarity.py` | **Fixed & verified** |
| `DEF-002` | Utkarsh · `FR-4` | Aggregating channels by display title merged distinct channels and reported a channel rename as new activity. | `engagement.py` keyed channel counters by `channel_title` instead of `channel_id`. | Key grouping and period comparisons by `channel_id` while preserving display names in output (`38d3b01`, `src/youtube_mcp/engagement.py`). | `test_engagement_groups_channels_by_id_across_names_and_periods` in `tests/test_engagement.py` | **Fixed & verified** |
| `DEF-003` | Ansh · `FR-5` | A count shortfall also reported a duration failure even when the preview met the target duration. | Feasibility check coupled count shortfall with duration failure. | Report each failed constraint independently in `src/youtube_mcp/playlist_selection.py` (`38d3b01`). | `tests/test_playlists.py` | **Fixed & verified** |
