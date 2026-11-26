# Sachin workstream · Local acceptance evidence

Windows fixture suite: 101 tests passed on 2026-11-26. Ruff passed on `src` and `tests`.

| Requirements | Evidence |
| --- | --- |
| FR-6.1–FR-6.5, IR-3, NFR-10, NFR-13, NFR-14 | `test_auth.py` and `test_cli.py` exercise scope and PKCE checks, callback state, refresh, redacted status, consent refusal, account/channel verification, logout cleanup, and stdio launch. On 2026-11-26, the user confirmed live read-only desktop login, a detected channel, and saved credentials on Windows. |
| FR-7.1–FR-7.6, FR-5.6, TQ-4, TQ-6 | `test_provider.py` and `test_storage_quota.py` exercise batching, TTL and account isolation, per-attempt debits, Pacific reset, quota rejection before I/O, transactional write claims, and bounded retries. |
| BR-1–BR-3, SE-6 | Mocked HTTPS provider and OAuth boundaries. See [the provider ADR](../adr/0002-provider-auth-quota.md). |
| NFR-4 | Budget calculation in the provider ADR. The actual Google Cloud project allocation still needs project-side confirmation. |

On 2026-11-26, the user ran `youtube-mcp live-check` from a fresh PowerShell process on Windows. The saved grant refreshed and the live channel matched the saved login. The command reported `live_check: passed`, `channel_verified: true`, and a cap of two YouTube Data API GET attempts. The output did not report the actual attempt count.

Confirmed writes were exercised with mocked transport. Cross-platform native credential-store evidence, team review, and scheduled workflow evidence are pending.
