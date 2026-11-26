# Team integration audit · 26 November 2026

The integration branch combines Ansh's playlist/MCP commits, Sachin's provider/OAuth/quota work, Utkarsh's analytics/CI work, and Vraj's similarity work. Vraj's branch already contains Utkarsh's commits. The brain index conflict was resolved by keeping both groups of links.

## Fixes and checks

- The installed CLI now registers nine MCP tools in one server. The integrated fixture exercises metadata, both rankings, recommendations, analysis and the seed-to-playlist path, including refusal before approval.
- Similarity and analytics reserve the workflow's worst-case quota before provider calls. Bounds include library pages, channel samples and retries. The real ledger reports the actual per-tool attempt cost in redacted stderr logs.
- Malformed URLs return `INVALID_ID`. The analytics comparison counts subscriptions as activity and leaves missing playlist addition dates unknown. Recommendations match language case insensitively.
- The PR workflow installs locked dependencies, builds a wheel, and runs lint, fixture tests and repository validation on Windows and Ubuntu. The local Windows run passed 144 tests with 91% overall measured line coverage and 100% in playlist selection. The wheel, lint, lockfile and repository checks also passed. Stdio tests launch a separate process, so the source coverage report excludes those subprocess executions.

## Open before release

| Owner | Resume from | First remaining work |
| --- | --- | --- |
| Ansh | Stage 3b testing and evidence | Run the product skill interactively with the combined fixture and verify the second MCP client. Close outstanding Stage 1 note ingestion and link the PR and any issues to traceability. After sign-off, prepare the Stage 4 changelog and tag. |
| Sachin | Stage 3b provider verification | Confirm the project's quota settings and record credential store behavior on other target platforms. Give Utkarsh the capped read-only check and its setup requirements for the scheduled workflow. |
| Vraj | Stage 2 closeout and Stage 3b similarity testing | Deliver the brain-refine skill and complete the architecture and similarity ADR with weights and timings. Verify default result size and ranking behavior on both CI platforms. |
| Utkarsh | Stage 3b testing and CI | Review the new analytics regression cases and publish the cross-platform CI results and defect log. Wire the separate scheduled quota-limited check and rehearse local-check and brain-query. |

The integration PR requires human review before a main merge. At release, collect the remaining skill evaluations and stage review notes. Use fixtures for derived metrics until the policy decision described in the implementation plan is resolved. Live playlist creation still requires explicit approval of the exact proposal.
