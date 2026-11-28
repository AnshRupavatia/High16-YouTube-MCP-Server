---
title: Channel feature vector and similarity matching
requirements: [FR-2.1, FR-2.2, FR-2.3, FR-2.4, FR-2.5, NFR-9, NFR-20]
owner: Vraj Vashi
date: 2026-11-28
status: distilled
---

`find_similar_channels` (FR-2) identifies comparable YouTube creators from channel profile metadata and recent upload activity.

## Reference Resolution (FR-2.1, FR-2.5)

Normalize and validate channel inputs before provider calls:
- Canonical channel IDs matching `^UC[A-Za-z0-9_-]{22}$`
- Handles (`@handle`)
- Channel URLs (`/channel/UC...` and `/@handle`)

Malformed inputs return `INVALID_ID` with zero provider calls; unknown or deleted channels return `CHANNEL_NOT_FOUND`.

## Feature Vector Construction (FR-2.2)

Construct each channel's profile from:
- Channel `description` and `keywords`
- Titles, tags, and categories across recent uploads
- Average upload duration (`avg_duration_seconds`)
- Upload frequency (uploads per 30 days when `published_at` timestamps are available)

Channels with fewer than 3 recent uploads are flagged `low_confidence: true` (FR-2.5) rather than failing.

## Candidate Gathering and Ranking (FR-2.3, FR-2.4)

Gather candidate channels from topic searches (`provider.search_channels`) and from channels appearing in similar-video searches (`provider.search_videos` -> `provider.videos`). Preserve both sources in the bounded candidate pool and exclude the source channel before applying `MAX_CANDIDATES` (`50`), deduplicate, and score candidates by weighted cosine similarity across text terms (`0.65`), categories (`0.20`), and duration proximity (`0.15`). Return `channel_id`, `title`, `handle`, `url`, `score`, `score_breakdown`, `shared_topics`, and `low_confidence` (default `10`, max `50`).

Related: [[similarity-techniques]] [[mcp-tool-contracts]] [[second-brain-method]]
