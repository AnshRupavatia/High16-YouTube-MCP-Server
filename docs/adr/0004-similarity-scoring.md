# ADR 0004 · Metadata Similarity Scoring, Weights, and Tie-Breaking (TBD-2)

**Status:** Accepted  
**Owner:** Vraj Vashi  
**Requirements:** FR-1.1–FR-1.8, FR-2.1–FR-2.5, FR-3.2, BR-5, NFR-5, NFR-9, NFR-20, TBD-2  
**References:** [Similarity Techniques](../../brain/resources/similarity-techniques.md), [Channel Features](../../brain/resources/channel-features.md), [System Architecture](../design/architecture.md)

## Context

YouTube Data API v3 no longer provides a related-videos endpoint and exposes no watch history (`BR-5`). Both `find_similar_videos` (`FR-1`) and `find_similar_channels` (`FR-2`) must rank candidates using objective metadata only—without ranking primarily by view or like counts—while exposing explainable score breakdowns (`NFR-20`) and sharing scoring logic with `RecommendationService` (`FR-3.2`).

## Decision

1. **Pre-provider validation and normalization (`FR-1.1`, `FR-1.6`, `FR-2.1`):**
   - `normalize_video_id` accepts 11-character IDs (`^[A-Za-z0-9_-]{11}$`) and `youtube.com/watch`, `youtu.be/`, `shorts/`, `embed/`, `live/`, and `v/` URLs; malformed inputs raise `INVALID_ID` with zero quota or provider calls.
   - `normalize_channel_reference` accepts `UC...` channel IDs (`^UC[A-Za-z0-9_-]{22}$`), `@handle`s, `/channel/<id>` URLs, and `/@handle` URLs before calling `YouTubeProvider`.

2. **Configurable objective-metadata weights (`TBD-2`, `FR-1.4`, `FR-2.4`):**
   - **Video similarity (`ScoringWeights`):** `text_tfidf=0.55`, `category=0.15`, `language=0.10`, `duration=0.12`, `same_channel=0.08` (each constrained to `[0.0, 1.0]`, normalized by total active weight sum in `_weighted_total`).
   - **Channel similarity (`ChannelScoringWeights`):** `text_tfidf=0.65`, `category=0.20`, `duration=0.15`, plus `shared_topics` (top 5 shared terms ranked by combined TF-IDF weight) and `low_confidence=True` when fewer than 3 uploads are available (`FR-2.5`).
   - **TF-IDF & duration model:** Alphanumeric tokens (`[a-z0-9]{2,}`) excluding common English stopwords, smooth IDF $\ln((N + 1) / (df + 1)) + 1.0$, L2-normalized sparse vectors, and smooth duration proximity $\exp(-|d_c - d_s| / \max(d_s, 1))$.

3. **Candidate pooling, missing tags fallback, and deterministic tie-breaking (`FR-1.3`, `FR-1.7`, `FR-1.8`, `FR-2.3`):**
   - **Videos:** Combine keyword search results (derived from `title + tags`, falling back to `description` tokens when `tags` is empty and reporting `used_tags_fallback`) with recent uploads from the source channel (`UPLOAD_SAMPLE_LIMIT=15`). Exclude source, private, unavailable, and duplicate IDs.
   - **Channels:** Merge video-derived channel IDs (`search_videos` -> `videos`) with topic-search channel IDs (`search_channels`), excluding the source channel before slicing to `MAX_CANDIDATES` (`50`), preventing a full topic-search page from displacing video-derived channels (`DEF-001`).
   - **Tie-breaking:** Sort deterministically by `(-total_score, id)` after rounding component scores and `total` to 4 decimal places.

4. **Shared recommendation scorer (`FR-3.2`) and untrusted data isolation (`NFR-9`):**
   - `make_recommendation_scorer` adapts the shared tokenization, TF-IDF cosine, duration proximity, category, and channel signals for `RecommendationService`.
   - All YouTube strings (`title`, `channel_title`, `description`, `tags`) are treated strictly as untrusted data inside `youtube_metadata` and never evaluated as instructions.

## Consequences

- Scoring runs purely in memory over normalized `Video`/`Channel` models in milliseconds (meeting `NFR-5` `<3 s` for 500 candidates) and behaves identically under synthetic fixtures and live YouTube metadata.
- Callers can override weights per tool invocation via optional `weights` arguments while preserving reproducible defaults and tie-breaking.
