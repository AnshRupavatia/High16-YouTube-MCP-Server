---
name: local-check
description: Verify the local environment by building the project, running tests, starting the MCP stdio server, and exercising one read-only tool call.
---

1. Sync locked dependencies with `uv sync --locked --extra test`, build with `uv build --wheel`, and run `uv run python -m ruff check src tests scripts`.
2. Run the automated fixture test suite with `uv run pytest` and record pass/fail and test counts.
3. Start the [combined MCP stdio fixture](../../README.md#try-the-offline-demo) in your client with a fresh temporary SQLite path. Use `uv run youtube-mcp run` for an explicitly requested live session.
4. Invoke one read-only MCP call (`quota_status` or `auth_status`) and verify a valid structured JSON response with `isError=false`.
5. Report PASS or FAIL for each of the four steps (build/lint, tests, server startup, read-only fetch) with the test count and a redacted result.

Reference: [Fixture and CI strategy](../../brain/resources/fixture-and-ci-strategy.md)
