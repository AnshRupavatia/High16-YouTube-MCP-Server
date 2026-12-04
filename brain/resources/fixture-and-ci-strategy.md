---
title: Fixture and CI strategy
requirements: [BR-6, NFR-11, NFR-16, NFR-17, SK-6, SK-7, TQ-5]
status: distilled
---

PR CI (`.github/workflows/ci.yml`) runs exclusively against synthetic fixtures with zero live YouTube API calls:
1. Install dependencies with `uv sync --extra test`.
2. Lint with `ruff check`.
3. Run unit, integration, and stdio MCP system tests with `pytest --cov`.
4. Validate every `skills/**/SKILL.md` has valid YAML frontmatter (`name` matching folder name, `description`) and cites at least one `brain/` note.
5. Validate `brain/` markdown notes and wikilinks resolve to existing files.
6. Run a secret scan to ensure no OAuth tokens, client secrets, or API keys are committed.

Live API verification runs in a separate scheduled workflow (`.github/workflows/live-check.yml`) with a fixed quota budget and repository secrets, reporting skipped or unavailable live coverage separately.

Related: [[engagement-date-provenance]] [[mcp-tool-contracts]]
