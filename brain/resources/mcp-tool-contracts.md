---
title: MCP tool contracts
requirements: [FR-8, IR-1, IR-2]
status: distilled
---

Use stdio and reserve stdout for the protocol. Wrap tool results in structured JSON with a short summary. Keep diagnostic logs on stderr and leave out inputs, tokens and account identifiers. Feature handlers use the shared provider boundary.

Related: [[playlist-confirmation-and-constraints]]
