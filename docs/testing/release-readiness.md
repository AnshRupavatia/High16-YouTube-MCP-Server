# Release readiness · 27 November 2026

See the [28 November Stage 4 closeout](stage4-closeout.md) for the latest rehearsal, hosted probe and remaining sign-off steps. The findings below describe the earlier integration review.

Reviewed the team branches and the merged `main` at `47f436a`. That tree matches the rehearsed Stage 3b branch. GitHub Windows and Ubuntu CI passed on the merge commit. The repository recorded no submitted human reviews on the merged workstream PRs. Review and approval are still required for subsequent changes.

## Findings

| Area | Finding and evidence |
| --- | --- |
| Vraj · FR-2 similarity | A full topic-search page displaced all channels found from similar videos. The fix keeps both sources in the bounded pool and excludes the source before applying the limit. Regression in `test_similarity.py`. |
| Utkarsh · FR-4 engagement | Aggregating by display title merged distinct channels and could report a rename as new activity. The fix uses channel ID for grouping and comparison and preserves display names in results. Regression in `test_engagement.py`. |
| Ansh · FR-5 playlist | A count shortfall also reported duration failure when the preview met the target. The fix reports each failed condition independently. The preview still requires a feasible proposal before approval. Regression in `test_playlists.py`. |
| Sachin · FR-6 and FR-7 | Reviewed the OAuth entry points, mock HTTP adapter, account-specific cache and reservation/claim flow. The existing provider and authorization regressions cover errors, quotas and retries. Prior read-only Google evidence is in [Sachin's acceptance record](sachin-acceptance.md). |

All three new regression tests reproduced the bugs on the merged baseline before the fixes. After the fixes, all 147 tests passed locally on Windows. Ruff, the wheel build and repository validation passed. The [MCP reference](../user/mcp-tools.md) documents the installed interface and shows how to read its runtime schemas.

## Before the final release

| Owner | Remaining work |
| --- | --- |
| Ansh | Coordinate human review on the fixes, run the seed-to-playlist rehearsal against the final merged commit and prepare the changelog and tag. |
| Vraj | Finish `brain-refine`, the architecture and similarity design notes, and record the timing evidence for similarity. |
| Sachin | Confirm the actual Cloud quota settings and any outstanding credential-store checks. Supply the capped read-only check and setup to Utkarsh. |
| Utkarsh | Review the engagement regression and wire the separate scheduled quota-limited check. Collect the remaining skill evaluations, defect evidence and stage review notes. Confirm the Stage 1 record accounts for ten research-note ingestions. |

The merged baseline exposes four skills. The scheduled workflow and final release tag remain open. Perform the release rehearsal and tag after the reviewed changes land, the team signs off on the remaining SRS evidence, and CI passes on the final `main` commit. Use fixtures for the demo while the live derived-metrics policy decision remains open.
