---
title: Candidate limits and source representation
requirements: [FR-2, TQ-8]
owner: Team High 16
date: 2026-11-28
status: distilled
---

Topic results can fill a complete candidate page. Merge video-derived channels before applying the bounded pool, deduplicate by channel ID, and exclude the source before truncating. The [regression](../../tests/test_similarity.py) exercises a full topic page.

Related: [[channel-features]] [[second-brain-method]]
