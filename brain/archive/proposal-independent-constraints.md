---
title: Playlist preview constraint reporting
requirements: [FR-5, IR-4, NFR-21]
owner: Team High 16
date: 2026-11-28
status: distilled
---

A count and a duration target can succeed or fail independently. If two 300-second candidates are available for a 600-second target with a count of three, the preview reports a count shortfall and keeps creation ineligible. The [regression](../../tests/test_playlists.py) exercises that distinction.

Related: [[playlist-confirmation-and-constraints]] [[second-brain-method]]
