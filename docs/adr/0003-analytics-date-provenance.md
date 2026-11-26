# ADR 0003 · Engagement date provenance and user profile analytics (TBD-3)

**Status:** Accepted  
**Owner:** Utkarsh Rastogi  
**Requirements:** FR-3.1–FR-3.6, FR-4.1–FR-4.6, NFR-20, TBD-3  
**Reference:** [Engagement date provenance and API limits](../../brain/resources/engagement-date-provenance.md), [User profile model for recommendations](../../brain/resources/user-profile-model.md)

## Context
YouTube Data API v3 does not expose user watch history. Furthermore, `videos.list(myRating="like")` returns video resources whose `publishedAt` field is the video's upload/publish timestamp rather than the timestamp when the user liked the video.

## Decision
1. **Explicit source and date-provenance labelling (FR-4.2, FR-4.5):**
   - `subscriptions`: use `Subscription.subscribed_at` (`snippet.publishedAt`) as the subscription date.
   - `playlist_items`: use `LibraryEntry.added_at` (`snippet.publishedAt`) as the playlist addition date.
   - `likes`: use `LibraryEntry.added_at` when obtained from an owned likes playlist; otherwise, fall back to `Video.published_at` explicitly labelled as `"video_publish_date_proxy"` and keep like timestamps unknown.
   - Every engagement report includes a `provenance` block documenting `watch_history_available: false`, per-source date semantics, deduplication rules, denominators, and `UserLibrary.truncated` sampling status.
2. **Period comparisons (FR-4.4, FR-4.6):**
   - Support ISO `YYYY-MM` and `YYYY-QN` periods with inclusive start and end boundaries.
   - Return an empty-but-valid structured result with an explanatory message when a period has no matching records.
3. **Recommendations profile & fallback (FR-3.1–FR-3.6):**
   - Require `provider.account()` authorization (`REAUTH_REQUIRED` before any YouTube read if unauthenticated).
   - Build a weighted interest profile (terms, categories, channels, typical duration) from likes, subscriptions, and playlist items, reusing a pluggable similarity scorer (defaulting to a TF-IDF/metadata scorer stub compatible with FR-1 until Vraj's shared helper is merged).
   - Exclude videos already in `likes` or `playlist_items`, and fall back to topic-based search with a `sparse_profile` notice when library signals are insufficient.

## Consequences
- No misleading "like date" claims are made when only `published_at` is available.
- FR-3 and FR-4 can be developed, tested, and verified in parallel against synthetic fixtures and `schemas.py` without waiting for FR-1 or live OAuth credentials.
