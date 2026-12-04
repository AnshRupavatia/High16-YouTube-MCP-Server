---
title: YouTube quota and API cache
requirements: [FR-7, FR-5.6, NFR-4, TQ-6]
status: distilled
---

Keep the course budget separate from Google's project quota. The course counts 100 units per search, 1 per other read, and 50 per playlist or item insert. Google counts searches in a separate bucket. Preflight includes bounded retries. Charge each attempt before transport, stop on quota and rate-limit errors, and reconcile uncertain writes.

Use Pacific midnight for the quota date. Scope cache keys to the account and channel. Cache public metadata for 24 hours, search for one hour, and account library responses for 15 minutes. Logout purges account data; the ledger stays because it represents project-wide usage.

Source: [Google YouTube Data API quota reference](https://developers.google.com/youtube/data/determine_quota_cost).

Related: [[oauth-testing-mode]]
