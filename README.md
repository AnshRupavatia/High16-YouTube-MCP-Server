# High16 YouTube MCP Server

The server exposes YouTube similarity, recommendations, engagement analysis, and playlist creation through MCP over stdio. Playlist creation requires explicit approval of the exact proposal.

## Run the offline checks

With Python 3.11 or newer and uv installed, run this from the repository root:

```console
uv sync --locked --extra test
uv run python -m pytest
uv run python -m ruff check src tests scripts
```

The tests use synthetic fixtures. The [offline demo guide](docs/user/playlist.md) explains how to connect the combined fixture to an MCP client. The [tool reference](docs/user/mcp-tools.md) covers the request and response formats. See [Stage 4 closeout](docs/testing/stage4-closeout.md) for release checks and live verification status.

## Implementation and Team Division Tasks

The comprehensive implementation schedule, requirement ownership, SDLC phases, acceptance checks, testing plan, and GitHub contribution workflow are documented in the [Implementation and Team Division Plan](IMPLEMENTATION_PLAN.md).

### Team members

- Sachin Singh Nain
- Vraj Vashi
- Rupavatia Ansh R
- Utkarsh Rastogi
