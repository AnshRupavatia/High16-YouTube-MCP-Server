# Brain Log
Record every brain-ingest / brain-refine / brain-query run here (date, who, what).

- 2026-11-29 · Sachin workstream · Verified the Stage 4 candidate `0776e7d` in a fresh locked Windows environment. All 157 fixture tests, Ruff, and repository validation passed. The hosted probe with credentials omitted reported skipped / unavailable and a two-attempt cap. PR #10 was still awaiting human review, so final-commit rehearsal and tagging remained pending.

- 2026-11-29 · Sachin workstream · Rehearsed the release on GitHub `main` at `107297e`. The installed MCP server returned redacted auth and quota status over stdio with zero YouTube units charged. The fixture session exercised all nine tools and listed all five skills. It produced a 590-second preview, refused unapproved creation, created the simulated playlist after approval, and replayed the saved result. The [manual GitHub live-check run](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/actions/runs/46188765047) uploaded a report marked skipped / unavailable. Requested Utkarsh’s human review on [Stage 4 PR #10](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/pull/10). The rehearsal predates the final release commit.

- 2026-11-28 · Sachin workstream · Verified saved credential status with Windows Credential Locker, recorded the scheduled live-check handoff, and confirmed the project’s 100 daily search queries and 10,000 general daily units from Google Cloud Console screenshots.

- 2026-11-26 · Sachin workstream · The user ran the capped read-only check from a fresh Windows PowerShell process. The saved grant refreshed and the live YouTube channel matched. The result is recorded in the local acceptance notes.

- 2026-11-26 · Sachin workstream · Recorded the user's successful read-only login and saved credential status. Manually added [[oauth-testing-mode]] and [[youtube-quota-and-cache]] and added a capped channel-check command for live refresh evidence.

- 2026-11-26 · Sachin workstream · Codex implemented fresh desktop write consent gated by a locally approved proposal. Synthetic checks covered consent refusal, different accounts and channels, approval changes during consent, and a confirmed write with the matching grant.

- 2026-11-26 · Sachin workstream · Codex implemented local desktop OAuth and the login, logout, status and run CLI commands. Synthetic fixtures exercised the loopback callback, PKCE and state validation, refresh, logout cleanup and stdio. Live Google consent and write-scope re-consent are pending.

- 2026-11-26 · Sachin workstream · Codex integrated the cache and quota ledger with the adapter. Mocked requests covered cache hits, account isolation, retry accounting, whole-playlist preflight, and a shared SQLite transaction for the write claim and reservation. Live OAuth integration is pending.

- 2026-11-26 · Sachin workstream · Codex implemented the Phase 2 YouTube Data API adapter and exercised it with mocked HTTP responses. Tests covered pagination caps, missing videos, date provenance, structured failures, and no retry for uncertain writes. Live authentication and quota integration are pending.

- 2026-11-24 · Ansh workstream · Codex drafted [[mcp-tool-contracts]] and [[playlist-confirmation-and-constraints]] for review. The shared ingest skill was unavailable, so this was a manual import.
- 2026-11-24 · AI session · Goal: verify the playlist flow in isolation. The official MCP client exercised the fixture service over stdio. The pure selection tests exposed an overshoot case with a fixed item count and now cover it.
- 2026-11-25 · Utkarsh workstream · Authored [[user-profile-model]], [[engagement-date-provenance]], and [[fixture-and-ci-strategy]] for FR-3, FR-4/TBD-3, and CI/testing gates.
- 2026-11-25 · Vraj Vashi · Published `skills/brain-ingest/SKILL.md` with distilled seed note [[second-brain-method]].
- 2026-11-25 · Vraj Vashi · Ran `brain-ingest` to add [[similarity-techniques]], [[channel-features]], and [[skills-and-second-brain-workflow]] to `brain/inbox/`.
- 2026-11-26 · Ansh workstream · Applied `brain-ingest` to [[mcp-tool-contract-research]] and [[playlist-approval-research]]. The inbox entries link to the original distilled notes and to PRs #2 and #3.
- 2026-11-27 · AI session · Reviewed the merged team work against the release plan. Added fixture regressions for the channel candidate limit, channel identity in engagement and playlist constraint reporting. See the [release readiness review](../docs/testing/release-readiness.md).
- 2026-11-27 · Utkarsh workstream · Ran `brain-query` on FR-4 date provenance citing [[engagement-date-provenance]], audited all 13 Stage 1/2 notes, and added [[stage-reviews]] with Stage 1–3 review notes.
- 2026-11-28 · Vraj Vashi · Published `skills/brain-refine/SKILL.md` and ran `brain-refine` to distill [[similarity-techniques]], [[channel-features]], and [[skills-and-second-brain-workflow]] from `brain/inbox/` into `brain/resources/`, updated [[index]], and validated all wikilinks.
- 2026-11-28 · Release closeout · Ran `brain-ingest` for [[scheduled-probe-identity]], [[scheduled-probe-budget]], [[candidate-source-limit]], [[engagement-stable-channel-identity]], [[proposal-independent-constraints]]. The log now identifies ten individual skill ingestions including the five prior notes. These five are Stage 4 catch-up entries.
- 2026-11-28 · Release closeout · Ran `brain-query` for FR-4 date provenance using [[engagement-date-provenance]] and [[user-profile-model]]. Recorded the separate data sources and watch history limitation in the [Stage 4 record](../docs/testing/stage4-closeout.md).
- 2026-12-04 · AI session · Added a [local browser interface](../README.md#open-the-browser-ui) that uses the existing tool dispatcher in either fixture or YouTube mode. Playlist approval remains in the interactive terminal.

- 2026-12-04 · AI-assisted submission preparation · Applied brain-refine to archive the completed regression notes [[candidate-source-limit]], [[engagement-stable-channel-identity]], and [[proposal-independent-constraints]]. Indexed [[design-testing-submission]], [[stage-2-review]], and [[stage-3-review]] and checked the relocated skill paths.
