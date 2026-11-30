# Sachin workstream · Local acceptance evidence

Windows fixture suite: 101 tests passed on 2026-11-26. Ruff passed on `src` and `tests`.

| Requirements | Evidence |
| --- | --- |
| FR-6.1–FR-6.5, IR-3, NFR-10, NFR-13, NFR-14 | `test_auth.py` and `test_cli.py` exercise scope and PKCE checks, callback state, refresh, redacted status, consent refusal, account/channel verification, logout cleanup, and stdio launch. On 2026-11-26, the user confirmed live read-only desktop login, a detected channel, and saved credentials on Windows. |
| FR-7.1–FR-7.6, FR-5.6, TQ-4, TQ-6 | `test_provider.py` and `test_storage_quota.py` exercise batching, TTL and account isolation, per-attempt debits, Pacific reset, quota rejection before I/O, transactional write claims, and bounded retries. |
| BR-1–BR-3, SE-6 | Mocked HTTPS provider and OAuth boundaries. See [the provider ADR](../adr/0002-provider-auth-quota.md). |
| NFR-4 | Budget calculation in the provider ADR. The Google Cloud project’s daily search and general limits were confirmed on 28 November 2026 and match the configured limits. |

On 2026-11-26, the user ran `youtube-mcp live-check` from a fresh PowerShell process on Windows. The saved grant refreshed and the live channel matched the saved login. The command reported `live_check: passed`, `channel_verified: true`, and a cap of two YouTube Data API GET attempts. The output did not report the actual attempt count.

## Release follow-up · 28 November 2026

Merged baseline `b05c186` passed all 147 fixture tests in a fresh locked Windows environment, plus Ruff and repository validation.

### Additional automated coverage · 1 December 2026

All 180 fixture tests passed locally on Windows at `6f5b629`. Ruff and repository validation also passed. These tests did not contact Google or use real credentials.

| Requirement | Evidence |
| --- | --- |
| FR-7 | `test_cli.py` checks custom budgets and reserves, unchanged Google limits, rejected settings, and logout with invalid settings. |
| NFR-4 | `test_workflow_quota.py` checks the per-workflow limit and six worst-case runs of each workflow. |
| NFR-14 | `test_transport_security.py` checks TLS settings and rejects callbacks with the wrong host or path. |
| TBD-5 | `test_credential_store.py` checks store selection and failures for three platforms using simulated backends. Native macOS and Linux checks are still pending. |

### Credential stores

- **Windows Credential Locker:** the 26 November live run covered saving and reading the grant across processes and using it for a bounded, read-only YouTube call. On 28 November, `status` again reported stored credentials, a saved channel, and no write scope. The configured backend resolved to `WinVaultKeyring`. The status command does not refresh expired access tokens.
- **Linux Secret Service and macOS Keychain:** native store checks remain open. Fixture and platform CI results cover application behavior. A native check requires an unlocked desktop keyring and a dedicated test account on each platform. Run read-only `login`, open a new terminal and run `status` and `live-check`, then verify `logout` on that test account. Record only redacted status fields, OS, date, and commit.

### Cloud quota confirmation

The app defaults to 100 search calls and 10,000 general YouTube Data API units per day. Its separate 10,000-unit course ledger has a 500-unit reserve. The app's `status` reports its configured limits and local usage, not the allocation or usage shown by Google. [Google quota reference](https://developers.google.com/youtube/data/determine_quota_cost)

On 28 November 2026, the YoutubeMCP project’s **YouTube Data API v3 → Quotas & System Limits** screenshots confirmed **Search Queries per day: 100**, **Search Queries per minute: 100**, and **Queries per day: 10,000**. Both daily limits match the app’s configured Google quota limits. [Project quota page](https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas?project=youtubemcp-515820)

### Scheduled-check handoff for Utkarsh

Run `youtube-mcp live-check` from a freshly installed environment with `YOUTUBE_MCP_OAUTH_CLIENT_FILE` pointing to the Desktop app JSON outside the repository and a dedicated read-only grant already stored by `youtube-mcp login`. Success reports `live_check: passed` and `channel_verified: true`. The command uses one channel lookup with at most one retry, charges each attempted GET to the ledger, and makes no searches or playlist writes. OAuth refresh is separate from YouTube quota.

The workflow on `feature/utkarsh-stage3b-ci-evidence` passes the Desktop client JSON to an ephemeral GitHub-hosted runner. The CLI also needs a saved grant and an available native keyring, so the JSON by itself cannot produce verified coverage there. Keep the result unavailable until the team agrees on a supported way to provision a dedicated read-only test grant for the scheduled job. A Windows developer's saved grant should stay on that machine. An unavailable keyring currently returns `CREDENTIAL_STORE_UNAVAILABLE`, which that branch's runner does not classify as skipped.

Confirmed writes were exercised with mocked transport. Team review and scheduled live evidence are pending.
