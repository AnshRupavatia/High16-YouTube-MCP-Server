---
title: Video similarity techniques and scoring model
requirements: [FR-1.1, FR-1.2, FR-1.3, FR-1.4, FR-1.5, FR-1.6, FR-1.7, FR-1.8, NFR-5, NFR-9, NFR-20, TBD-2]
owner: Vraj Vashi
date: 2026-11-28
status: distilled
---

`find_similar_videos` (FR-1) computes objective, metadata-based similarity without relying on YouTube's deprecated related-videos endpoint or watch history (BR-5).

## Input Validation and Normalization (FR-1.1, FR-1.6)

Accept full URLs (`youtube.com/watch?v=...`, `youtu.be/...`, `youtube.com/shorts/...`, `youtube.com/embed/...`) or a bare 11-character video ID (`^[A-Za-z0-9_-]{11}$`). Reject malformed inputs with `INVALID_ID` before making any provider or API calls. If the source video is missing, deleted, or private, return `VIDEO_UNAVAILABLE`.

## Candidate Collection and Metadata Handling (FR-1.2, FR-1.3, FR-1.7)

Fetch the source video's title, description, tags, category, duration, language, and channel via `YouTubeProvider`. Build candidates from two sources:
1. Keyword searches derived from the source video's title and tags (falling back cleanly to title + description tokens when tags are absent).
2. Recent uploads from the source channel.

Exclude the source video, private/unavailable items, and duplicates, and cap results at default `10` (maximum `50`, `MAX_CANDIDATES`).

## Configurable Scoring and Tie-Breaking (FR-1.4, FR-1.8, TBD-2)

Rank strictly by objective metadata similarity rather than view or like counts:
- **TF-IDF cosine similarity** over tokenized `title + tags + description` (`0.55` default weight).
- **Category match** (`0.15`), **language match** (`0.10`), **duration proximity** `exp(-|d_c - d_s| / max(d_s, 1))` (`0.12`), and **same-channel signal** (`0.08`).
- Deterministic tie-breaking on `(-total_score, video.id)`.
- Return each item's `score` and per-signal `score_breakdown` (NFR-20), treating all YouTube text strictly as untrusted data (NFR-9).

Related: [[channel-features]] [[user-profile-model]] [[mcp-tool-contracts]] [[second-brain-method]]
