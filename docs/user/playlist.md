# Playlist workflow and development setup

From the repository root, run the following with Python 3.11 or newer.

```text
python -m pip install -e ".[test]"
python -m pytest
python -m ruff check src tests
```

For an offline demo, configure a stdio MCP client with the Python environment executable as its command and two arguments. Pass the absolute path to `tests/playlist_fixture.py` first, then an absolute path to a new SQLite file in a private directory. The fixture has no network access and creates only simulated playlists.

Call `propose_playlist` with `{"topic":"science","target_seconds":600,"max_seconds":325,"language":"en"}`. The result contains a proposal ID, title, visibility, running durations and estimated write units. With no target, the desired number of videos defaults to ten. A failed constraint makes the preview ineligible for approval. Proposals expire after 24 hours.

Open your own terminal and run the following command with the same database file and the returned ID. Read the preview, then type the proposal ID at the prompt if you approve.

```text
python -m youtube_mcp.approval --db PATH_TO_DATABASE PROPOSAL_ID
```

Return to the MCP client and call `create_playlist` with only the `proposal_id`. It should return the resulting playlist URL, per-item outcomes and analysis. Repeating the call returns the recorded result. If it returns `writing` or `reconcile`, check the account for partial results before taking further action. Keep the proposal database in a directory accessible only to the local user.

## Developer integration

Construct `PlaylistService` with the provider, quota manager and proposal database and pass it to `build_server`. Feature owners can supply additional `Tool` declarations whose handlers accept a validated Pydantic argument object and return a JSON-compatible dictionary. Handlers should report failures as `ToolError`. Reserve stdout for stdio. Supply a per-tool quota counter when wiring the real provider. Only the playlist creation tool is registered with a write annotation.

The standalone fixture exposes `propose_playlist`, `create_playlist`, `auth_status`, `quota_status`, `youtube://quota` and `youtube://skills`. Live OAuth, live quota accounting, and the other feature handlers enter through the team integration.
