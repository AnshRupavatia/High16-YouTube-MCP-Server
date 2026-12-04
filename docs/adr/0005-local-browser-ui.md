# ADR 0005 · Local browser interface

Status: Browser UI merged in [PR #14](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/pull/14). The session-token requirement is tracked in [#15](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/issues/15). Record the scope change in [SRS v1.1](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/issues/26).

## Context

SRS v1.0 excluded a custom graphical front end. The team added a small optional browser interface so reviewers can exercise the tools and the synthetic playlist workflow without first configuring an MCP client.

## Decision

- Keep MCP over stdio as the primary interface. The browser serves bundled assets on `127.0.0.1` and calls the same tool registry, input validation, quota ledger and provider as the CLI.
- Use the synthetic provider for the browser demo and a separate local SQLite database. Live mode uses the configured Google sign-in and application state.
- Check the expected host and browser origin, serve a restrictive content security policy, and render external metadata as text. Require a fresh launch token on the local API as part of #15. Pass it in the launch URL fragment and send it in an HTTP header on API requests.
- Keep the approval and Google consent steps in the interactive terminal. Browser requests can submit the proposal ID to the shared creation tool after approval.

## Consequences

The browser gives reviewers a second way to exercise the workflow. It adds a local HTTP boundary that needs tests for origin, session access, and playlist approval. Use a loopback address for local testing and use fixtures for automated tests.

[Distilled MCP tool contracts](../../brain/resources/mcp-tool-contracts.md) · [Distilled playlist confirmation and constraints](../../brain/resources/playlist-confirmation-and-constraints.md)
