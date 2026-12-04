---
title: Stage review notes and ingestion audit
requirements: [SB-1, SB-2, SB-5, SK-3]
---

## Stage 1 ingestion audit (10+ notes)

Confirmed **13 research and distilled notes** in `brain/` (exceeding the 10-note Stage 1 target):
- `brain/inbox/` (5): [[channel-features]], [[mcp-tool-contract-research]], [[playlist-approval-research]], [[similarity-techniques]], [[skills-and-second-brain-workflow]]
- `brain/resources/` (8): [[engagement-date-provenance]], [[fixture-and-ci-strategy]], [[mcp-tool-contracts]], [[oauth-testing-mode]], [[playlist-confirmation-and-constraints]], [[second-brain-method]], [[user-profile-model]], [[youtube-quota-and-cache]]

## Stage 1 — Requirements & Vault Setup (Tue 24 Nov)
- **What worked:** Shared `schemas.py` contract freeze enabled all four feature tracks to progress in parallel with synthetic fixtures.
- **What did not:** `brain-ingest` skill was not merged until after initial notes were authored, requiring manual imports and later `brain/index.md` merge resolution.
- **Change:** Enforce `scripts/validate_repo.py` in PR CI so all `SKILL.md` frontmatter, brain citations, and wikilinks are checked automatically on every PR.

## Stage 2 — Design & ADRs (Wed 25 Nov)

See [[stage-2-review]] for the design submission evidence.
- **What worked:** ADRs (`0001-playlist-approval`, `0002-provider-auth-quota`, `0003-analytics-date-provenance`) closed TBD-1 through TBD-5 cleanly before integration.
- **What did not:** `brain-refine` and timing benchmarks slipped past Stage 2.
- **Change:** Track open design items explicitly in `docs/testing/release-readiness.md` rather than blocking fixture integration.

## Stage 3a/3b — Integration & Testing (Thu 26 – Fri 27 Nov)

See [[stage-3-review]] for the testing submission evidence.
- **What worked:** All 9 MCP tools integrated behind `cli.py` and `server.py` with 147+ passing fixture tests, 91% overall coverage, and cross-platform Windows/Ubuntu CI.
- **What did not:** Initial workstream PRs were merged without formal GitHub human review approvals, and three edge-case bugs (`DEF-001`, `DEF-002`, `DEF-003`) were only caught during post-merge audit.
- **Change:** Require at least one human PR review before merging `fix/final-review` and subsequent Stage 4 changes, and maintain [the defect log](../../docs/defects.md).

## Stage 4 — Release rehearsal (Sat 28 Nov)
- **What worked:** The merged baseline passed Windows and Ubuntu CI, and the combined synthetic fixture supported the end-to-end demo.
- **What did not:** The original hosted check could not retrieve an OS-backed login. The candidate's in-memory probe resolves that dependency. A passing live run still requires a dedicated account's consent and Actions secrets.
- **Change:** Review the closeout PR with a teammate before merge. Recheck the merged commit, record the live status separately from fixtures, and publish the release tag after sign-off.

The vault count at Stage 1 included manually imported notes. The five additional entries recorded in [[log]] on 28 November close the recorded skill ingestion count without changing the original Stage 1 timing.
