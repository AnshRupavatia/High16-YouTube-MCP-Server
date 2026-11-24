# AGENTS.md
Project: YouTube Video Intelligence MCP Server (Team High 16)

## What this is
An MCP server that uses the official YouTube Data API v3 to find similar videos/channels, recommend, analyse, and create playlists (only after user confirmation).

## Rules for AI assistants
- Never write to YouTube without explicit user confirmation.
- Never put secrets, tokens or credentials in code, notes or prompts.
- Use the provider interface for all YouTube calls; tests use fixtures, not the live API.
- Every change goes through a pull request with a human review.
- Run `python -m pytest` and `python -m ruff check src tests` after Python changes. See [the developer guide](docs/user/playlist.md) for setup and the fixture server.

## Layout
- src/ code, tests/ tests, skills/ SKILL.md folders, docs/ SRS, design, ADRs
- brain/ Obsidian vault (PARA). Start at brain/index.md; log runs in brain/log.md
