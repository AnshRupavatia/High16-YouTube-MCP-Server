# Ansh Stage 3b rehearsal · 26 November 2026

Rehearsed the [video-to-playlist skill](../../skills/video-to-playlist/SKILL.md) on Windows using the combined synthetic fixture from [integration PR #3](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/pull/3). The first client was the Python MCP SDK used by the automated test. The second was the [MCP Inspector CLI](https://modelcontextprotocol.io/docs/tools/inspector), launched with `@modelcontextprotocol/inspector@0.17.2` and Node 24.15.0.

| Check | Observed result |
| --- | --- |
| Discover tools | Inspector listed all nine tools over stdio. |
| Read seed metadata | `vidsrc00001` described a Michelson interferometer and laser coherence. The response identified the source as metadata. |
| Find similar videos | The first ranked result was `vidsrch0001` from Photonics Lab. |
| Preview one private English video with a maximum length of 600 seconds | The preview selected that ranked video, showed a running and final duration of 590 seconds, found no failed constraints, and estimated 100 course units for the simulated insert operations. |
| Decline in a real terminal and try creation | The terminal printed `No approval recorded.` The MCP tool returned `CONFIRMATION_REQUIRED`. |
| Approve the exact snapshot in a real terminal and create | The terminal accepted the synthetic proposal ID. Inspector returned the fixture playlist URL, one added item, and 590 seconds under one channel and one category. |
| Replay | The second create call returned the same structured result. |

Both clients used synthetic fixture data. The automated evidence is in [the combined workflow test](../../tests/test_team_workflow.py) and [the playlist protocol test](../../tests/test_mcp_playlists.py). Live YouTube acceptance remains a separate release check.

## Repeat in Inspector

Run these commands in Windows PowerShell 5.1 from the repository root with the project Python environment activated. The seed list uses Windows PowerShell's native argument quoting. Pass the same temporary database path to Inspector and the terminal approval command.

```powershell
$python = (Get-Command python).Source
$fixture = (Resolve-Path tests/team_fixture.py).Path
$db = Join-Path $env:TEMP ("high16-demo-" + [guid]::NewGuid().ToString("N") + ".sqlite")
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/list
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name get_video_details --tool-arg video=vidsrc00001
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name find_similar_videos --tool-arg video=vidsrc00001
```

Call `propose_playlist` using the [combined fixture example](../user/playlist.md). Pass each field as a separate `--tool-arg` value. In an MCP client with a JSON input field, paste the example directly.

```powershell
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name propose_playlist --tool-arg 'topic=Laser interferometry' 'target_seconds=590' 'max_seconds=600' 'count=1' 'language=en' 'seed_video_ids=[\"vidsrch0001\"]'
$proposalId = Read-Host 'Paste the proposal ID'
& $python -m youtube_mcp.approval --db $db $proposalId
npx.cmd --yes @modelcontextprotocol/inspector@0.17.2 --cli $python $fixture $db --method tools/call --tool-name create_playlist --tool-arg "proposal_id=$proposalId"
```

Enter `decline` to exercise refusal. To exercise simulated creation, return to the approval command, review the preview again, type the displayed ID, then call `create_playlist`. An additional create call should replay the result.

## Closeout

The [MCP contract](../../brain/inbox/mcp-tool-contract-research.md) and [confirmation research](../../brain/inbox/playlist-approval-research.md) were entered through `brain-ingest` and linked in [traceability](../traceability.md). The two demo fixtures need different duration constraints, so the user guide now gives a verified example for each. Stage 4 tagging follows human review, CI and the final merge.
