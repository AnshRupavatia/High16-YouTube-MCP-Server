# Playlist workflow and development setup

From the repository root, run the following with Python 3.11 or newer.

```text
python -m pip install -e ".[test]"
python -m pytest
python -m ruff check src tests
```

For an offline demo, configure a stdio MCP client with the Python environment executable as its command and two arguments. Pass the absolute path to `tests/playlist_fixture.py` first, then an absolute path to a new SQLite file in a private directory. The fixture uses synthetic data and creates simulated playlists without contacting YouTube.

For all nine tools and a seed-video demo, use `tests/team_fixture.py` with the same command and arguments. Start with `get_video_details` and `find_similar_videos` on the synthetic video ID `vidsrc00001`. Then use the following arguments for `propose_playlist`, with the first ranked ID as the seed.

```json
{"topic":"Laser interferometry","target_seconds":590,"max_seconds":600,"count":1,"language":"en","seed_video_ids":["vidsrch0001"]}
```

For the standalone `playlist_fixture.py` instead, use `{"topic":"science","target_seconds":600,"max_seconds":325,"language":"en"}`. Preview results include the proposal ID, title, visibility, running durations and estimated write units. With no target, the desired number of videos defaults to ten. A failed constraint makes the preview ineligible for approval. Proposals expire after 24 hours.

Open your own terminal and run the following command with the same database file and the returned ID. Read the preview, then type the proposal ID at the prompt if you approve.

```text
python -m youtube_mcp.approval --db PATH_TO_DATABASE PROPOSAL_ID
```

Return to the MCP client and call `create_playlist` with only the `proposal_id`. It should return the resulting playlist URL, per-item outcomes and analysis. Repeating the call returns the recorded result. If it returns `writing` or `reconcile`, check the account for partial results before taking further action. Keep the proposal database in a directory accessible only to the local user.

The [Stage 3b rehearsal record](../testing/ansh-stage3b.md) shows how to repeat the flow in MCP Inspector.

## Google credentials and read-only check

In the team Google Cloud project, enable YouTube Data API v3 and configure the Google Auth Platform consent screen. For an External app in Testing, add your Google account under Audience → Test users. Add `openid` and `https://www.googleapis.com/auth/youtube.readonly` under Data Access. Create a Desktop app client and save its downloaded JSON outside the repo.

From the repository's PowerShell window, set the path to your local file. Sign in with the test account when the browser opens.

```powershell
$env:YOUTUBE_MCP_OAUTH_CLIENT_FILE = (Read-Host 'Paste the Desktop OAuth JSON path').Trim('"')
.\.venv\Scripts\youtube-mcp.exe login
.\.venv\Scripts\youtube-mcp.exe status
.\.venv\Scripts\youtube-mcp.exe live-check
```

The live check refreshes the stored grant and verifies the saved channel with at most two YouTube Data API read attempts. It reports a redacted result. Use the installed `youtube-mcp` executable as the stdio command, with arguments `run --skills-dir ABSOLUTE_PATH_TO_SKILLS` and the same OAuth client file variable in the MCP client environment.

### Local quota settings

Set these optional environment variables before starting the CLI or in the MCP client's environment for the server. Restart the server after a change. `youtube-mcp status` shows the active values.

| Variable | Default | Meaning |
| --- | --- | --- |
| `YOUTUBE_MCP_DAILY_BUDGET` | 10000 | Course units available per Pacific day |
| `YOUTUBE_MCP_QUOTA_RESERVE` | 500 | Course units kept unused, up to the daily budget |

Both values must be whole numbers. Invalid values return `QUOTA_CONFIG_INVALID` before any YouTube call. Logout still works. These settings do not change the separate limits of 100 daily searches and 10,000 general units tracked for the Google project. When lowering the budget below 500, lower the reserve too.

## Google write consent

For a server launched with `youtube-mcp run`, the approval command uses `state.sqlite` in the per-user `high16-youtube-mcp` application data directory. To print the database path locally, run:

```text
python -c "from platformdirs import user_data_path; print(user_data_path('high16-youtube-mcp', appauthor=False) / 'state.sqlite')"
```

After signing in with `youtube-mcp login` and approving a preview, grant write access from your terminal when the server asks for it:

```text
youtube-mcp authorize-write PROPOSAL_ID
```

Use the Google account and YouTube channel from the preview. The command opens a fresh Google consent screen and verifies both identities. Return to the MCP client and call `create_playlist` to create the approved playlist. Every new proposal still needs its own local approval. `youtube-mcp logout` clears the stored grant and account data.

## Troubleshooting sign-in and quota

| Error code | What to do |
| --- | --- |
| `OAUTH_CONFIG_REQUIRED` | Set `YOUTUBE_MCP_OAUTH_CLIENT_FILE` to your Desktop app JSON file. |
| `REAUTH_REQUIRED` | Run `youtube-mcp login`. If an expired grant is still stored, run `youtube-mcp logout` first. |
| `ALREADY_SIGNED_IN` | Run `youtube-mcp logout` before signing in with another account. |
| `OAUTH_STATE_MISMATCH` or `OAUTH_TIMEOUT` | Run `youtube-mcp login` again and use the newly opened browser page. |
| `CREDENTIAL_STORE_UNAVAILABLE` | Unlock Windows Credential Locker, macOS Keychain or Linux Secret Service and retry. |
| `NO_YOUTUBE_CHANNEL` | Create a YouTube channel for the account, then log out and sign in again. |
| `QUOTA_BUDGET_EXCEEDED` | Run `youtube-mcp status` to check the remaining budget. Reduce the request or wait for the Pacific midnight reset. |
| `QUOTA_CONFIG_INVALID` | Correct or unset the [local quota settings](#local-quota-settings). |

## Delete local account data

Run `youtube-mcp logout` to revoke the Google grant and delete the saved credentials, cached data and proposals for the signed-in account. The quota history is kept. If no credentials are stored, logout does not delete any cached data or proposals.

Check `revoked` in the output. If it is `false`, Google did not confirm the revocation, although the local data was deleted. Remove the app's access from your Google Account's third-party connections page.

## Developer integration

See the [MCP tool and resource reference](mcp-tools.md) for arguments, response fields and errors.

Construct `PlaylistService` with the provider, quota manager and proposal database and pass it to `build_server`. Feature owners can supply additional `Tool` declarations whose handlers accept a validated Pydantic argument object and return a JSON-compatible dictionary. Handlers should report failures as `ToolError`. Reserve stdout for stdio. Supply a per-tool quota counter when wiring the real provider. Only the playlist creation tool is registered with a write annotation.

The standalone playlist fixture exposes `propose_playlist`, `create_playlist`, `auth_status`, `quota_status`, `youtube://quota` and `youtube://skills`. The installed `youtube-mcp run` command registers all nine tools, including similarity, metadata, recommendations and engagement. Demonstrate derived metrics using fixtures while the team's YouTube policy decision is open.
