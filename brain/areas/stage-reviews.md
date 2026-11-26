---
title: Stage 1 to 3 review notes and ingestion audit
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
- **What worked:** ADRs (`0001-playlist-approval`, `0002-provider-auth-quota`, `0003-analytics-date-provenance`) closed TBD-1 through TBD-5 cleanly before integration.
- **What did not:** `brain-refine` and timing benchmarks slipped past Stage 2.
- **Change:** Track open design items explicitly in `docs/testing/release-readiness.md` rather than blocking fixture integration.

## Stage 3a/3b — Integration & Testing (Thu 26 – Fri 27 Nov)
- **What worked:** All 9 MCP tools integrated behind `cli.py` and `server.py` with 147+ passing fixture tests, 91% overall coverage, and cross-platform Windows/Ubuntu CI.
- **What did not:** Initial workstream PRs were merged without formal GitHub human review approvals, and three edge-case bugs (`DEF-001`, `DEF-002`, `DEF-003`) were only caught during post-merge audit.
- **Change:** Require at least one human PR review before merging `fix/final-review` and subsequent Stage 4 changes, and maintain `docs/testing/defect-log.md`.
