# High16 YouTube MCP Server

A local [Model Context Protocol](https://modelcontextprotocol.io/) (MCP) server that gives AI clients structured access to YouTube. It finds similar videos and channels, recommends videos, analyses library activity, and creates playlists after explicit approval.

The server is written in Python, communicates over stdio, and uses the official YouTube Data API v3. You can try all nine tools offline with synthetic data. The offline demo does not need a Google account.

## Contents

- [Course submissions](#course-submissions)
- [Features](#features)
- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Open the browser UI](#open-the-browser-ui)
- [Try the offline demo](#try-the-offline-demo)
- [Connect to YouTube](#connect-to-youtube)
- [Connect an MCP client](#connect-an-mcp-client)
- [Tools and resources](#tools-and-resources)
- [Create a playlist](#create-a-playlist)
- [Command reference](#command-reference)
- [Configuration and quota](#configuration-and-quota)
- [Privacy and security](#privacy-and-security)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Project structure](#project-structure)
- [Status and limitations](#status-and-limitations)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Team](#team)

## Course submissions

| Required material | Repository location |
| --- | --- |
| **Submission 2 · Design** | [Architecture and UML](docs/design/architecture.md), [playlist design and sequence diagram](docs/design/playlist.md), [design decisions](docs/adr/) |
| Second Brain and local checks | [brain-refine](skills/brain/brain-refine/SKILL.md), [brain-query](skills/brain/brain-query/SKILL.md), [local-check](skills/local-check/SKILL.md) |
| Design vault evidence | [Vault index](brain/index.md), [activity log](brain/log.md), [Stage 2 review](brain/areas/stage-2-review.md) |
| **Submission 3 · Testing** | [Automated tests](tests/), [test plan, execution and skill results](docs/testing.md), [video-to-playlist](skills/video-to-playlist/SKILL.md) |
| Testing records | [Defect log](docs/defects.md), [requirements traceability](docs/traceability.md), [Stage 3 review](brain/areas/stage-3-review.md) |

## Features

| Feature | Description |
| --- | --- |
| Similar videos | Ranks candidates by text, category, language, duration and channel, and shows how each score was calculated. |
| Similar channels | Compares topics, categories and typical video length. Marks results based on fewer than three uploads as low confidence. |
| Recommendations | Uses likes, subscriptions and playlist items. Excludes videos found in the retrieved likes and playlists. Supports topic, duration and language filters. |
| Engagement analysis | Reports likes, subscriptions and playlist activity separately, with monthly or quarterly trends and period comparisons. |
| Playlist planning | Builds a preview using limits for video length, total length, language and number of videos. |
| Approved playlist creation | Creates only the exact playlist approved in a separate terminal. Saves the result for each video and does not create the playlist again if the request is repeated. |
| Quota protection | Checks and reserves the worst-case quota before a workflow starts, including one retry for each read or search. |

Similarity scores use video and channel metadata, not video content, views or like counts. Callers can set their own scoring weights.

## How it works

```mermaid
flowchart LR
    Client["MCP client"] <-->|stdio| Server["MCP server"]
    User["User's terminal"] --> Auth["Sign-in commands"]
    User --> Approval["Playlist approval"]
    Server --> Services["Similarity, recommendations,<br/>engagement and playlists"]
    Services --> Provider["YouTube provider"]
    Services --> Quota["Quota ledger"]
    Services --> Proposals["Saved proposals"]
    Approval --> Proposals
    Provider --> Cache["Cache"]
    Provider --> Quota
    Provider -->|HTTPS| YouTube["YouTube Data API v3"]
    Provider -->|uses session| Credentials["Credential service"]
    Auth --> Credentials
    Credentials -->|OAuth| Google["Google sign-in"]
    Credentials --> Keyring["OS credential store"]
    Cache --> DB[("SQLite")]
    Quota --> DB
    Proposals --> DB
```

Features use a shared provider interface, so the same code runs with YouTube or test data. SQLite stores the cache, quota usage and playlist proposals. Saved Google credentials stay in the operating system's credential store.

See the [architecture](docs/design/architecture.md) and [playlist design](docs/design/playlist.md) for details.

## Quick start

### Requirements

- Git
- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- A web browser or an MCP client for interactive use
- For live YouTube access: a Google account, a Google Cloud project and a supported credential store

CI runs on Windows and Ubuntu with Python 3.12. Native credential storage has been checked on Windows. See [Status and limitations](#status-and-limitations) for macOS and Linux.

### Install

You need access to the team's GitHub repository. Run:

```console
git clone https://github.com/AnshRupavatia/High16-YouTube-MCP-Server.git
cd High16-YouTube-MCP-Server
uv sync --locked --extra test
```

Check the installation:

```console
uv run youtube-mcp --help
uv run python -m pytest
```

The tests use synthetic data and do not call YouTube.

## Open the browser UI

Run these commands from the repository root to try the interface with sample data:

```console
uv sync --locked
uv run python tests/team_fixture.py .venv/high16-demo.sqlite --web
```

Open the link the terminal prints, such as `http://127.0.0.1:8765/#token=…`. The token authorizes that browser tab only; a new token is made each time the server starts, and requests without it are refused. Similar videos are loaded for the sample video. Use the sidebar to explore the other tools. Under **Playlist builder**, select **Preview playlist** and follow the displayed approval steps in a second terminal. The demo simulates playlist creation without a Google account.

For a configured YouTube account, follow [Connect to YouTube](#connect-to-youtube) and then run `uv run youtube-mcp web` from the configured terminal. Playlist creation still requires terminal approval and Google write access. Both launchers accept `--port` if the default port is in use. Press Ctrl+C in the server terminal to stop the interface.

## Try the offline demo

`tests/team_fixture.py` starts an MCP server with all nine tools and synthetic data. Start it from an MCP client with these settings:

| Setting | Value |
| --- | --- |
| Command | Absolute path to the Python executable in `.venv` |
| First argument | Absolute path to `tests/team_fixture.py` |
| Second argument | Absolute path to a new SQLite file in an existing private folder |

The Python executable is `.venv\Scripts\python.exe` on Windows and `.venv/bin/python` on macOS or Linux.

Try these calls in order:

1. Call `get_video_details` with:

   ```json
   {"video": "vidsrc00001"}
   ```

2. Call `find_similar_videos` with:

   ```json
   {"video": "vidsrc00001", "max_results": 5}
   ```

3. Call `propose_playlist` with:

   ```json
   {
     "topic": "Laser interferometry",
     "target_seconds": 590,
     "max_seconds": 600,
     "count": 1,
     "language": "en",
     "seed_video_ids": ["vidsrch0001"]
   }
   ```

To continue with a simulated playlist, approve the proposal using the same SQLite file. Follow the steps in [Create a playlist](#create-a-playlist). The demo never creates a playlist on YouTube, and its playlist URL is not real.

For a client walkthrough, see the [MCP Inspector rehearsal](docs/testing/ansh-stage3b.md).

## Connect to YouTube

Use a test account and channel for development and demonstrations.

### 1. Set up Google Cloud

1. Create or select the team's Google Cloud project.
2. Enable **YouTube Data API v3**.
3. Configure the Google Auth Platform consent screen. If an External app is in Testing, add your account under **Audience → Test users**.
4. Under **Data Access**, add `openid` and `https://www.googleapis.com/auth/youtube.readonly`.
5. Create an OAuth client with the **Desktop app** type.
6. Download its JSON file and save it **outside this repository**.

Creating playlists also requires `https://www.googleapis.com/auth/youtube`. The app asks for this permission separately, after you approve a playlist.

### 2. Set the OAuth file path

Windows PowerShell:

```powershell
$env:YOUTUBE_MCP_OAUTH_CLIENT_FILE = "C:\private\desktop-client.json"
```

macOS or Linux:

```bash
export YOUTUBE_MCP_OAUTH_CLIENT_FILE="$HOME/private/desktop-client.json"
```

This sets the variable for the current terminal only.

### 3. Sign in and check the connection

Use an interactive terminal:

```console
uv run youtube-mcp login
uv run youtube-mcp status
uv run youtube-mcp live-check
```

`login` opens Google in a browser and requests read-only access. It uses a YouTube read to find the account's channel. `status` shows redacted sign-in details and quota usage without calling YouTube. `live-check` verifies the saved channel with at most two YouTube read attempts.

The [user guide](docs/user/playlist.md#google-credentials-and-read-only-check) has more setup details.

## Connect an MCP client

Client settings vary. Many clients that use an `mcpServers` object accept this format:

```json
{
  "mcpServers": {
    "high16-youtube": {
      "command": "C:\\path\\to\\High16-YouTube-MCP-Server\\.venv\\Scripts\\youtube-mcp.exe",
      "args": [
        "run",
        "--skills-dir",
        "C:\\path\\to\\High16-YouTube-MCP-Server\\skills"
      ],
      "env": {
        "YOUTUBE_MCP_OAUTH_CLIENT_FILE": "C:\\private\\desktop-client.json"
      }
    }
  }
}
```

Replace all example paths with absolute paths on your computer. On macOS or Linux, use `.venv/bin/youtube-mcp` as the executable. Restart the client after changing its settings.

You do not need to keep a separate server terminal open. The client starts `youtube-mcp run` and uses its input and output for MCP messages. The server can start without sign-in, but tools that use YouTube need a valid login.

## Tools and resources

### Tools

| Tool | Main inputs | Result |
| --- | --- | --- |
| `get_video_details` | `video` | Video metadata |
| `find_similar_videos` | `video`, `max_results`, `weights` | Ranked videos with score details |
| `find_similar_channels` | `channel`, `max_results`, `weights` | Ranked channels with shared topics and confidence information |
| `recommend_videos` | `topic`, `max_seconds`, `language`, `count` | Recommendations with reasons and a profile summary |
| `analyze_engagement` | `granularity`, `period_a`, `period_b` | Activity by source, trends, comparisons and date sources |
| `propose_playlist` | `topic`, `max_seconds`, with other optional limits | Saved preview, failed limits and estimated insertion cost |
| `create_playlist` | `proposal_id` | Creation state, URL if available, and video results |
| `auth_status` | None | Redacted sign-in status |
| `quota_status` | None | Local limits, usage, reservations and reset time |

Only `create_playlist` can write to YouTube.

Some inputs have specific formats:

- **Videos:** Use an 11-character ID or a supported YouTube video URL.
- **Channels:** Use a channel ID, an `@handle`, or a supported channel URL.
- **Results:** Similarity and recommendation tools return up to 10 results by default. You can request 1–50. Fewer may be available.
- **Periods:** Use `YYYY-MM` for months or `YYYY-Q1` to `YYYY-Q4` for quarters. To compare periods, provide both `period_a` and `period_b`.
- **Recommendations:** If there is too little library data, provide `topic` to use a topic search.
- **Numbers:** Pass durations and counts as whole numbers. Durations are in seconds. Unknown fields are rejected.

Use MCP `tools/list` for complete schemas, including scoring weights. The [tool reference](docs/user/mcp-tools.md) has example inputs and results.

### Resources

| Resource | Contents |
| --- | --- |
| `youtube://quota` | Quota status as JSON |
| `youtube://skills` | Names of the available project skills |

### Responses

A successful tool call returns `summary` and `data` in `structuredContent`:

```json
{
  "summary": "9500 of 10000 quota units remain today; the budget resets at 2026-12-05T00:00:00-08:00.",
  "data": {}
}
```

The `data` object is shortened above. `summary` is one plain-language sentence built from the result, such as counts, top scores, durations and quota. It never repeats video titles, descriptions, tags or channel names; that YouTube text stays inside each result's `youtube_metadata`. A failed call sets MCP's `isError` field and returns a structured error:

```json
{
  "summary": "Valid YouTube credentials are required.",
  "error": {
    "code": "REAUTH_REQUIRED",
    "message": "Valid YouTube credentials are required.",
    "recovery_hint": "Run youtube-mcp login. If an expired grant is still stored, log out first."
  }
}
```

After calling `create_playlist`, check `data.state` even when the call succeeds. The playlist may be incomplete.

## Create a playlist

```mermaid
sequenceDiagram
    participant User
    participant Client as MCP client
    participant Server
    participant YouTube
    Client->>Server: propose_playlist
    Server->>YouTube: Find candidate videos
    Server-->>Client: Preview and proposal ID
    User->>Server: Approve in a separate terminal
    User->>Server: Grant write access if needed
    Client->>Server: create_playlist(proposal_id)
    Server->>YouTube: Create playlist and add videos
    Server-->>Client: Saved result
```

Approval and write access are handled by separate terminal commands that share saved data with the server.

### 1. Create and review a preview

Call `propose_playlist`. `topic` and `max_seconds` are required.

| Input | Rule |
| --- | --- |
| `max_seconds`, `min_seconds` | Length limits for **each video**, up to 10,800 seconds |
| `target_seconds` | Target length for the **whole playlist**, up to 10,800 seconds, with a 10% tolerance |
| `count` | Exact number of videos, from 1 to 20 |
| `language` | Exact language tag, ignoring case. For example, `en` does not match `en-US`. Videos without a language are excluded. |
| `title` | Optional playlist title, up to 100 characters |
| `visibility` | `private` (default), `unlisted` or `public` |
| `seed_video_ids` | Up to 20 video IDs to consider first. They may not all be selected. |

Without a target length, the default is 10 videos. With a target length and no `count`, the playlist can have up to 20 videos. Private, unavailable and live videos are excluded.

Check the title, visibility, videos, total length and insertion cost. You can approve the proposal only if `failed_constraints` is empty. Proposals expire after 24 hours. To change anything, create a new proposal.

### 2. Approve the exact proposal

For a server started with `youtube-mcp run`, print its database path:

```console
uv run python -c "from platformdirs import user_data_path; print(user_data_path('high16-youtube-mcp', appauthor=False) / 'state.sqlite')"
```

For the offline demo, use the SQLite path from your client settings. In a separate interactive terminal, replace the two placeholders and run:

```console
uv run python -m youtube_mcp.approval --db "DATABASE_PATH" PROPOSAL_ID
```

Review the preview, then type the full proposal ID to approve it. A chat message or tool input cannot approve a playlist.

### 3. Grant write access if needed

Skip this step for the offline demo. In a terminal where the OAuth file path is set, run:

```console
uv run youtube-mcp authorize-write PROPOSAL_ID
```

Use the Google account and channel shown in the preview. The app checks both before saving write access. The permission stays saved until you log out, but every new playlist still needs approval.

### 4. Create and check the playlist

Call `create_playlist` with only the approved ID:

```json
{"proposal_id": "REPLACE_WITH_THE_32_CHARACTER_PROPOSAL_ID"}
```

| State | Meaning |
| --- | --- |
| `complete` | Creation finished. Check each video's result because some may have failed. |
| `writing` | Creation is running or was interrupted. Check YouTube before doing anything else. |
| `stopped` | An error stopped creation. A partial playlist may exist. |
| `reconcile` | The result of a write is unknown. Check YouTube before doing anything else. |

Once creation starts, calling `create_playlist` again with the same ID returns the saved result. It does not continue or repeat creation. If the result is incomplete, check YouTube before approving a new proposal to avoid creating a duplicate.

## Command reference

Run these commands from the repository root with `uv run`:

| Command | Purpose |
| --- | --- |
| `youtube-mcp login` | Sign in with read-only access. |
| `youtube-mcp status` | Show redacted sign-in details and quota usage. |
| `youtube-mcp live-check` | Check the saved login and channel with at most two YouTube read attempts. |
| `youtube-mcp run --skills-dir PATH` | Start the MCP server. The default skills path is `skills`. |
| `youtube-mcp web --port 8765` | Start the local browser interface. |
| `youtube-mcp authorize-write PROPOSAL_ID` | Grant write access for playlist creation after approving a proposal. |
| `youtube-mcp logout` | Try to revoke Google access, then delete the account's local data. |
| `python -m youtube_mcp.approval --db PATH PROPOSAL_ID` | Review and approve a playlist proposal. |

`login`, `authorize-write` and playlist approval require an interactive terminal.

## Configuration and quota

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `YOUTUBE_MCP_OAUTH_CLIENT_FILE` | None | Path to the Google Desktop OAuth JSON file. Required for Google sign-in and live YouTube access. |

Set this variable in the terminal for CLI commands. Set it in the client's environment for the MCP server, then restart it.

### Quota limits

The server tracks the course budget separately from the project's Google limits:

| Operation | Course units | Google quota tracked by the server |
| --- | ---: | --- |
| Search | 100 | 1 search call |
| Other read | 1 | 1 general unit |
| Create a playlist or add a video | 50 | 50 general units |

By default, the server allows 10,000 course units, 100 search calls and 10,000 general units per day. It keeps 500 of the course units in reserve.

- Each attempted request counts, including failed requests and retries.
- Cached results do not use quota, but a workflow still needs enough available quota to start.
- Temporary read errors are retried at most once. Writes are not retried.
- Limits reset at midnight Pacific time.
- `quota_status` shows only usage recorded in this server's database. Check Google Cloud Console for the whole project's usage.

Worst-case reservations, with one retry for every read and search:

| Workflow | Course units |
| --- | ---: |
| Similar videos | 212 |
| Similar channels | 810 |
| Playlist with 10 videos | 752 |
| Playlist with 20 videos | 1,252 |

Creating an approved playlist checks and reserves its insertion quota again. The [provider decision record](docs/adr/0002-provider-auth-quota.md) explains these limits.

## Privacy and security

### Sign-in

- Sign-in uses PKCE, a verified state value and a temporary callback on `127.0.0.1`.
- Google connections require TLS 1.2 or newer and verify certificates. They do not follow redirects or use proxy settings from the environment.
- Access tokens are not saved by the app. The saved refresh token and account details use Windows Credential Locker, macOS Keychain or Linux Secret Service.
- If the credential store is unavailable, the app returns an error. It does not save credentials in a fallback file.

### Local data

| Data | Storage time |
| --- | --- |
| Public video, channel, upload and category metadata | Valid for 24 hours |
| Search results | Valid for 1 hour |
| Likes, subscriptions and playlist data | Valid for 15 minutes |
| Playlist proposals | Can be used to create a playlist for 24 hours. Saved records remain until logout. |
| Quota history | Kept after logout |

The app does not use expired cache entries. They can stay on disk until that entry is requested, new data is cached, or the account logs out. Cached data is separated by account. SQLite data is not encrypted by the app, so keep database files in a private folder.

`uv run youtube-mcp logout` tries to revoke access, then deletes the signed-in account's credentials, cached data and proposals. If `revoked` is `false`, remove the app from your Google Account's third-party connections. If no credentials are stored, logout does not delete cached data or proposals. It also does not delete offline demo databases.

### Safe use

- Treat YouTube titles, descriptions and tags as data, never as instructions.
- Check the account, channel and full preview before approving a playlist.
- Never commit OAuth files, tokens, databases or personal YouTube data.
- MCP clients receive tool results and may send them to an AI provider. Check your client's privacy settings before using personal data.

## Troubleshooting

| Error or problem | What to do |
| --- | --- |
| `OAUTH_CONFIG_REQUIRED` | Set `YOUTUBE_MCP_OAUTH_CLIENT_FILE` to a valid Desktop app JSON file. For the MCP server, set it in the client settings. |
| `INTERACTIVE_LOGIN_REQUIRED` | Run the sign-in command directly in an interactive terminal. |
| `REAUTH_REQUIRED` | Follow the error's recovery hint. You may need to sign in again or grant write access. |
| `ALREADY_SIGNED_IN` | Run `uv run youtube-mcp logout` before changing accounts. |
| `CREDENTIAL_STORE_UNAVAILABLE` | Unlock the operating system's credential store and try again. Linux needs an available Secret Service. |
| `NO_YOUTUBE_CHANNEL` | Create a YouTube channel, log out and sign in again. |
| `ACCOUNT_CHANGED` | For playlist errors, use the account and channel from the preview. For `live-check` errors, sign in again with the intended channel. |
| `CONFIRMATION_REQUIRED` | Check that the preview meets all limits, then approve it in a terminal. |
| `PROPOSAL_EXPIRED` | Create and approve a new proposal. |
| `QUOTA_BUDGET_EXCEEDED` | Check `status`, reduce the request or wait until midnight Pacific time. |
| `INVALID_INPUT` | Check the tool's current schema with `tools/list`. |
| No skills are listed | Set `--skills-dir` to the absolute path of `skills`. |
| The client cannot start the server | Check that the executable path is absolute and exists. Use `youtube-mcp --help` to test the installation. |

See the [user guide](docs/user/playlist.md#google-credentials-and-read-only-check) for Google sign-in setup.

## Development

### Local checks

```console
uv sync --locked --extra test
uv build --wheel
uv run python -m ruff check src tests scripts
uv run python -m pytest --cov=youtube_mcp --cov-report=term-missing
uv run python scripts/validate_repo.py
```

`validate_repo.py` checks skill files and links between brain notes. It also scans selected project folders for common secret formats. It does not replace a manual check for secrets.

### GitHub workflows

| Workflow | When it runs | What it does |
| --- | --- | --- |
| [CI](.github/workflows/ci.yml) | Pull requests and pushes to `main` | Builds the package, runs lint and fixture tests, checks coverage, and validates the repository on Windows and Ubuntu |
| [Live Check](.github/workflows/live-check.yml) | Daily at 06:00 UTC or manually, on `main` only | If configured, checks a dedicated read-only account with at most two YouTube read attempts |

CI requires at least 80% combined coverage across the similarity, playlist, recommendation and engagement modules. Live Check reports `skipped` if either required secret is missing. A skipped check does not verify live access, even if the workflow run succeeds. See the [test and CI guide](docs/testing/test-and-ci-guide.md).

### Project skills

Each skill has instructions in `skills/<name>/SKILL.md`:

| Skill | Purpose |
| --- | --- |
| `video-to-playlist` | Create an approved playlist from a seed video. |
| `local-check` | Build and test the project, then try the MCP server. |
| `brain-ingest` | Add research notes to the project brain. |
| `brain-refine` | Organise reviewed notes and fix their links. |
| `brain-query` | Answer project questions using cited notes. |

The `youtube://skills` resource lists skill names. It does not run the skills. Start with the [brain index](brain/index.md) for project notes, or the [brain log](brain/log.md) for recorded work.

## Project structure

```text
.
├── .github/workflows/       CI and scheduled live check
├── brain/                   Project notes and work log
├── docs/
│   ├── adr/                 Design decisions
│   ├── design/              Architecture and playlist design
│   ├── testing/             Test evidence and demo guides
│   └── user/                User guide and tool reference
├── scripts/                 Repository validation and live-check runner
├── skills/                  Five project skills
├── src/youtube_mcp/
│   ├── approval.py          Playlist approval in the terminal
│   ├── auth.py              Google sign-in and credential storage
│   ├── cli.py               CLI and server setup
│   ├── engagement.py        Library activity analysis
│   ├── playlist_selection.py  Video selection and duration parsing
│   ├── playlists.py         Playlist previews and creation
│   ├── proposal_store.py    Saved proposals, approvals and results
│   ├── provider.py          YouTube Data API connection
│   ├── quota.py             Quota limits, usage and reservations
│   ├── recommendations.py   Video recommendations
│   ├── schemas.py           Shared data types and interfaces
│   ├── server.py            MCP tools, resources and responses
│   ├── similarity.py        Video and channel ranking
│   └── storage.py           SQLite setup and cache
├── tests/                   Tests and offline fixtures
├── AGENTS.md                Rules for AI assistants
├── CHANGELOG.md             Project changes
├── IMPLEMENTATION_PLAN.md   Requirements, ownership and planned checks
├── pyproject.toml           Package and tool settings
└── uv.lock                  Locked dependencies
```

## Status and limitations

This is a `0.1.0` release candidate. See [Stage 4 closeout](docs/testing/stage4-closeout.md) for the recorded release checks and remaining sign-off steps.

- **Demonstrations:** Use fixtures for similarity scores, recommendations, engagement analysis and playlist calculations while the team's YouTube policy decision on live derived metrics is open.
- **Live checks:** A local read-only check passed on Windows on 26 November 2026. The hosted check still needs a verified run with a dedicated account. Playlist writes have been tested only with simulated YouTube responses.
- **Platforms:** Fixture CI runs on Windows and Ubuntu. Credential storage still needs native checks on macOS and Linux. Automated tests simulate those credential stores.
- **YouTube data:** Watch history is unavailable. When the date a video was liked is unknown, engagement analysis uses its publish date and labels it clearly.
- **Sampling:** Library reads are limited, so results may not cover a large account.
- **Connection:** MCP clients connect over stdio. The optional browser interface listens on the local loopback address and requires the per-session token from the printed link.

## Documentation

| Topic | Document |
| --- | --- |
| Setup and playlists | [User and developer guide](docs/user/playlist.md) |
| MCP tools | [Tool and resource reference](docs/user/mcp-tools.md) |
| System design | [Architecture](docs/design/architecture.md) · [Playlist design](docs/design/playlist.md) |
| Design decisions | [Playlist approval](docs/adr/0001-playlist-approval.md) · [Provider, sign-in and quota](docs/adr/0002-provider-auth-quota.md) · [Analytics dates](docs/adr/0003-analytics-date-provenance.md) · [Similarity scoring](docs/adr/0004-similarity-scoring.md) · [Browser UI](docs/adr/0005-local-browser-ui.md) |
| Testing | [Test plan and evidence](docs/testing.md) · [Test and CI guide](docs/testing/test-and-ci-guide.md) · [Skill evaluations](docs/testing/skill-evaluations.md) · [Defect log](docs/defects.md) |
| Acceptance evidence | [Provider, sign-in and quota](docs/testing/sachin-acceptance.md) · [Similarity](docs/testing/vraj-similarity-evidence.md) · [Playlists](docs/testing/ansh-stage3b.md) |
| Demo | [Recommendations and engagement](docs/testing/utkarsh-stage4-demo.md) |
| Requirements | [SRS](docs/TEAM_High_16_SRS.docx) · [Traceability](docs/traceability.md) |
| Planning and release | [Implementation plan](IMPLEMENTATION_PLAN.md) · [Stage 4 closeout](docs/testing/stage4-closeout.md) · [Changelog](CHANGELOG.md) |

## Contributing

1. Create a focused branch from the latest `main`.
2. Make the change and add tests using fixtures. Tests must not call live Google or YouTube services.
3. Update the relevant documentation and [requirement links](docs/traceability.md).
4. Run the [local checks](#local-checks).
5. Open a pull request with the related requirement IDs, test results and known limitations.
6. Before merging, wait for CI to pass and get a review from another team member.

Make all YouTube calls through the provider interface. Every YouTube write must have explicit user approval. Read [AGENTS.md](AGENTS.md) before using an AI assistant on this project. AI-generated changes also need human review.

## Team

**Team High 16**

| Member | Main areas |
| --- | --- |
| Sachin Singh Nain | YouTube provider, Google sign-in, CLI, cache and quota |
| Vraj Vashi | Video and channel similarity, architecture, `brain-ingest` and `brain-refine` |
| Rupavatia Ansh R | Playlists, approval, MCP server, shared data types and `video-to-playlist` |
| Utkarsh Rastogi | Recommendations, engagement analysis, CI, `brain-query` and `local-check` |

The [implementation plan](IMPLEMENTATION_PLAN.md) describes the planned responsibilities in full.
