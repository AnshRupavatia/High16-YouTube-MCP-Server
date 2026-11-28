# Vraj Similarity Verification and Timing Evidence (`FR-1`, `FR-2`, `NFR-1`, `NFR-2`, `NFR-5`, `NFR-9`)

**Owner:** Vraj Vashi  
**Date:** 2026-11-28  
**Branch:** `feature/vraj-stage2-3b` (rebased on `main` at `db463ee`)

## Environment

- **OS:** Windows 11 (`Windows-11-10.0.26300-SP0`)
- **Python:** 3.12.10 (`.venv\Scripts\python.exe`)
- **CPU:** `AMD64 Family 25 Model 124 Stepping 0, AuthenticAMD` (12 logical cores)
- **Data source:** Synthetic fixtures (`tests/similarity_fixture.py`, `tests/team_fixture.py`), zero live YouTube API calls (`BR-5`, `BR-6`)

## Functional and Security Verification

Run command: `.\.venv\Scripts\python.exe -m pytest tests/test_similarity.py tests/test_mcp_similarity.py -v` -> **29 passed in 3.70s**.

| Requirement | Coverage in `tests/test_similarity.py` & `tests/test_mcp_similarity.py` | Result |
| --- | --- | --- |
| `FR-1.1`, `FR-1.6` | Bare 11-char IDs, watch, `youtu.be`, Shorts, and embed URLs; malformed inputs return `INVALID_ID` with 0 provider calls; private/deleted/missing return `VIDEO_UNAVAILABLE`. | **PASS** |
| `FR-1.2`–`FR-1.5`, `FR-1.7`, `FR-1.8`, `TBD-2` | Title/tag search + source uploads combined; source excluded; missing-tags fallback to description (`used_tags_fallback`); configurable `ScoringWeights` + tie-breaking `(-total, id)`; default `10` / max `50` cap; `score_breakdown` returned. | **PASS** |
| `FR-2.1`–`FR-2.5`, `DEF-001` | Channel ID, `@handle`, `/channel/`, `/@handle` resolution; unknown channel `CHANNEL_NOT_FOUND`; <3 uploads flagged `low_confidence: true`; video-derived channels preserved when topic search fills cap; default `10` / max `50`. | **PASS** |
| `FR-3.2` | `make_recommendation_scorer` integrates with `RecommendationService` and excludes library videos. | **PASS** |
| `NFR-9` | Prompt-injection strings in candidate `title`/`description`/`tags` remain inert data in `youtube_metadata` and do not outrank genuine matches. | **PASS** |
| `FR-8`, `IR-1`, `IR-2` | Stdio MCP test (`test_stdio_similarity_tools`) verifies `readOnlyHint`, `get_video_details` (`metadata_only_notice`), `find_similar_videos`, `find_similar_channels`, and `INVALID_ID` errors for both tools. | **PASS** |

## Latency Measurements (Synthetic Fixtures)

Live YouTube API network latency is reported separately from fixture latency; these measurements record local compute and stdio MCP overhead on the synthetic fixtures.

| Check | Requirement | Dataset / Scope | Measured Time | Budget | Status |
| --- | --- | --- | --- | --- | --- |
| `SimilarityService.get_video_details` | `NFR-1` | 1 video (`vidsrc00001`), `FakeSimilarityProvider` | `0.19 ms` | `< 2,000 ms` | **PASS** |
| `SimilarityService.find_similar_videos` | `NFR-2` | Source + search + channel uploads (`FakeSimilarityProvider`) | `0.42 ms` | `<= 10,000 ms` | **PASS** |
| `SimilarityService.find_similar_channels` | `NFR-2` | Source + topic search + video channels (`FakeSimilarityProvider`) | `0.26 ms` | `<= 10,000 ms` | **PASS** |
| `score_video_candidates` (local TF-IDF ranking) | `NFR-5` | 500 synthetic candidate `Video` records | `9.27 ms` | `< 3,000 ms` | **PASS** |
| Stdio MCP `get_video_details` (`team_fixture.py`) | `NFR-1` | Cold stdio subprocess launch + initialize (`1894.30 ms`) + call (`15.73 ms`) | `1,910.03 ms` total (`15.73 ms` call) | `< 2,000 ms` | **PASS** |
| Stdio MCP `find_similar_videos` (`team_fixture.py`) | `NFR-2` | Warm stdio session call | `3.48 ms` | `<= 10,000 ms` | **PASS** |
| Stdio MCP `find_similar_channels` (`team_fixture.py`) | `NFR-2` | Warm stdio session call | `1.90 ms` | `<= 10,000 ms` | **PASS** |
