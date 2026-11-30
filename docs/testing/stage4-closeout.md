# Stage 4 release closeout · 28 November 2026

The Stage 4 candidate starts from fixture baseline `107297e`. Windows and Ubuntu CI passed on that baseline. The release changes add a hosted read-only OAuth probe, its tests, a changelog and current evidence. The candidate passed 157 fixture tests on Windows.

## Fixture demo rehearsal

One official MCP SDK session through `tests/team_fixture.py` exercised all nine tools. The skills resource listed all five skills. The fixture returned quota status and redacted auth status, both similarity rankings, recommendations and engagement. The playlist flow returned a 590-second preview and an estimated 100-unit simulated write, refused creation before approval, created after fixture approval and replayed the same saved result.

For the team walkthrough, follow [Ansh's Inspector rehearsal](ansh-stage3b.md) for the separate terminal prompt and [Utkarsh's demo runbook](utkarsh-stage4-demo.md) for engagement, `brain-query` and traceability. [Vraj's evidence](vraj-similarity-evidence.md) records fixture performance and the design walkthrough. The demonstration uses synthetic data.

## Skills evidence

The [evaluation table](skill-evaluations.md) contains the five skill records. In the Stage 4 rehearsal, `brain-query` traced FR-4 dates to the [provenance note](../../brain/resources/engagement-date-provenance.md) and [analytics ADR](../adr/0003-analytics-date-provenance.md): a video publish date is a proxy for likes when no addition date is available, while subscription dates and playlist addition dates are separate series. No watch history is available. The new `brain-ingest` records are in the [vault log](../../brain/log.md).

## Release sign-off

1. Get a teammate's human approval and passing CI on the closeout PR before merging.
2. For scheduled live evidence, [provision the dedicated read-only account](test-and-ci-guide.md#provision-the-dedicated-account-once), run the merged workflow, and save the passing artifact or an explicit unavailable result. Confirmed live playlist writes and native Linux/macOS keyring checks are separate from the hosted probe.
3. Run the team demo at the final `main` commit and record acceptance. If fixture-only demonstration is the accepted scope, record the live limitations.
4. Check that the [changelog](../../CHANGELOG.md) matches what merged and tag that exact commit after sign-off.
