---
title: Engagement date provenance and API limits
requirements: [FR-4.1, FR-4.2, FR-4.3, FR-4.4, FR-4.5, FR-4.6, TBD-3]
status: distilled
---

YouTube Data API v3 does not expose watch history. Engagement analysis (`analyze_engagement`) must label the exact source and date provenance of every metric:

- **Liked videos (`videos.list(myRating="like")`)**: returns video records where `published_at` is the video publish date, not when the user liked it. Only an owned likes playlist with accessible `playlistItems` provides `added_at` (`snippet.publishedAt`); otherwise label publish dates as a proxy and keep like timestamps unknown.
- **Subscriptions (`subscriptions.list`)**: `snippet.publishedAt` records when the user subscribed (`subscribed_at`).
- **Playlist items (`playlistItems.list`)**: `snippet.publishedAt` records when the video was added to the playlist (`added_at`).

Period comparisons (`period_a` vs `period_b`) and monthly/quarterly trends must keep these series distinct, state sampling/truncation limits (`UserLibrary.truncated`), and return an empty-but-valid result with an explanatory message when a period has insufficient data.

Related: [[user-profile-model]] [[fixture-and-ci-strategy]]
