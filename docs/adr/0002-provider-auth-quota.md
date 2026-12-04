# ADR 0002 · Provider, OAuth, cache, and quota

Status: implemented locally, pending team review and live acceptance.

Use the YouTube Data API v3 HTTPS endpoints behind the shared provider interface, with HTTPX for mockable transport. Use Python's loopback HTTP server for the desktop callback and platformdirs for per-user application state. Select Windows Credential Locker, macOS Keychain, or Linux Secret Service explicitly, with no fallback credential file. Keep access tokens in memory and preserve the original read grant on a declined or mismatched upgrade.

Use SQLite WAL and cache normalized responses with the TTLs in the quota note. Record per-attempt costs and reserve workflow budgets in SQLite. The confirmed playlist claim and its write budget reservation commit together. Rate limits and quota errors stop the operation. A transient read can retry once. A write attempt with an unknown outcome requires reconciliation.

A planning example with two searches, six other reads, and eleven inserts uses at most 962 course units, four search calls, and 562 general units when every read needs a retry. Six such workflows would use 5,772 course units, 24 searches, and 3,372 general units. Those fit the configured defaults after the 500-unit course reserve. This example models the budget and does not measure actual Cloud project capacity.

## Cache lifetime and removal (TBD-4)

| Cached data | Lifetime |
| --- | --- |
| Public video, channel, upload and category metadata | 24 hours |
| Search results | 1 hour |
| Account library | 15 minutes |

All lifetimes are below the 30-day ceiling. Keys include the account. An expired entry is deleted when read, and each cache write removes all expired entries. There is no background cleanup or size limit, so an expired entry can stay on disk until the next cache write or logout. Logout deletes the account's cached data and proposals in one transaction. It keeps the quota ledger, which tracks usage for the whole Google project.

## Credential storage (TBD-5)

| Platform | Store | Verification |
| --- | --- | --- |
| Windows | Credential Locker | Automated selection tests and a native check on Windows |
| macOS | Keychain | Automated selection tests with a simulated backend. Native check pending. |
| Linux | Secret Service | Automated selection tests with a simulated backend. Native check pending. |

The app selects the store directly and does not use Python keyring's configurable default. If the store is missing, locked or unsupported, the operation returns `CREDENTIAL_STORE_UNAVAILABLE` without using a fallback file. Only the access token is left out of the saved entry.

## Workflow limits (NFR-4)

These worst-case reservations include one retry for each read or search. Each workflow fits the 1,500-unit target, and six runs fit the 9,500 units available after the default reserve.

| Workflow | Course units per run | Course units for six runs |
| --- | --- | --- |
| Similar videos | 212 | 1,272 |
| Similar channels | 810 | 4,860 |
| Playlist with 10 videos | 752 | 4,512 |

A playlist at the 20-video limit reserves 1,252 units. `test_workflow_quota.py` checks the three workflows in the table. Each result covers six runs of one workflow and does not cover every combination.

`YOUTUBE_MCP_DAILY_BUDGET` and `YOUTUBE_MCP_QUOTA_RESERVE` configure the course budget. Google's search and general limits are enforced separately.

[OAuth testing mode](../../brain/resources/oauth-testing-mode.md) · [YouTube quota and cache](../../brain/resources/youtube-quota-and-cache.md)
