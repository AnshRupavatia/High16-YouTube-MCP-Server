---
title: User profile model for recommendations
requirements: [FR-3.1, FR-3.2, FR-3.3, FR-3.4, FR-3.5, FR-3.6]
status: distilled
---

Recommendations (`recommend_videos`) require an authenticated account (`REAUTH_REQUIRED` before any YouTube call if missing or unrecoverable).

The interest profile aggregates three signals from `UserLibrary`:
1. `likes` and `playlist_items`: extract term frequencies (title + tags + description), preferred categories, channel affinity, and median/typical duration.
2. `subscriptions`: extract subscribed channel IDs, titles, and channel keywords.

Candidate videos come from topic/profile search queries and recent uploads of top subscribed channels, scored with the shared FR-1 similarity helper against the profile. Videos already in `likes` or `playlist_items` are excluded. Each recommendation includes a human-readable reason (e.g. "matches preferred category Science; similar to liked video").

When the user has too little library data, return a sparse-data notice and fall back to topic-based search if a topic constraint is provided.

Related: [[engagement-date-provenance]] [[mcp-tool-contracts]]
