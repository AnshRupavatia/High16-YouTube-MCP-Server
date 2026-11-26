# ADR 0001 · Playlist approval and recovery

Use a local terminal command to review and approve an immutable, account-bound proposal. This supports stdio clients without relying on client-specific approval UI. The MCP request carries the proposal ID. The approval and the write claim are separate SQLite transitions.

Treat an interrupted or ambiguous insert as requiring manual reconciliation. The YouTube API and SQLite cannot share a transaction. Persist the remote playlist ID as soon as it becomes available, then persist each item result. An interrupted operation stays claimed, including after process restart.

The proposal service depends on the provider and quota contracts. The product composition must supply authorized credentials and a process-safe quota implementation.

Reference: [Playlist confirmation and constraints](../../brain/resources/playlist-confirmation-and-constraints.md)
