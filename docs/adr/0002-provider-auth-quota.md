# ADR 0002 · Provider, OAuth, cache, and quota

Status: implemented locally, pending team review and live acceptance.

Use the YouTube Data API v3 HTTPS endpoints behind the shared provider interface, with HTTPX for mockable transport. Use Python's loopback HTTP server for the desktop callback and platformdirs for per-user application state. Select Windows Credential Locker, macOS Keychain, or Linux Secret Service explicitly, with no fallback credential file. Keep access tokens in memory and preserve the original read grant on a declined or mismatched upgrade.

Use SQLite WAL and cache normalized responses with the TTLs in the quota note. Record per-attempt costs and reserve workflow budgets in SQLite. The confirmed playlist claim and its write budget reservation commit together. Rate limits and quota errors stop the operation. A transient read can retry once. A write attempt with an unknown outcome requires reconciliation.

A planning example with two searches, six other reads, and eleven inserts uses at most 962 course units, four search calls, and 562 general units when every read needs a retry. Six such workflows would use 5,772 course units, 24 searches, and 3,372 general units. Those fit the configured defaults after the 500-unit course reserve. This example models the budget and does not measure actual Cloud project capacity.

Knowledge notes: [[oauth-testing-mode]], [[youtube-quota-and-cache]].
