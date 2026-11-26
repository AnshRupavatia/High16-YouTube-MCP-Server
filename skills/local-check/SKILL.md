---
name: local-check
description: Verify the local environment by building the project, running tests, starting the MCP stdio server, and exercising one read-only tool call.
---

1. Build and sync dependencies with `uv sync --extra test` and run `uv run ruff check src tests`.
2. Run the automated fixture test suite with `uv run pytest` and record pass/fail and test counts.
3. Start the server over stdio with `uv run youtube-mcp run` or use the fixture launch command in the user guide.
4. Invoke one read-only MCP call (`quota_status` or `auth_status`) and verify a valid structured JSON response with `isError=false`.
5. Report PASS or FAIL for each of the four steps (build/lint, tests, server startup, read-only fetch) with exact command output.

Reference: [Fixture and CI strategy](../../brain/resources/fixture-and-ci-strategy.md)
