# Playlist design

```mermaid
sequenceDiagram
    participant User
    participant Client as MCP client
    participant Service as Playlist service
    participant Store as SQLite
    participant Provider as YouTube provider
    Client->>Service: propose_playlist(constraints)
    Service->>Provider: Read candidates after quota preflight
    Service->>Store: Persist immutable proposal
    Service-->>Client: Preview and insertion estimate
    User->>Store: Review and approve via local terminal
    Client->>Service: create_playlist(proposal_id)
    Service->>Store: Claim approved snapshot atomically
    Service->>Provider: Create playlist and insert items
    Service->>Store: Record playlist ID and item outcomes
    Service-->>Client: Result or reconciliation status
```

```mermaid
erDiagram
    PROPOSAL {
        text id PK
        text snapshot
        text digest
        text approved_digest
        text state
        text remote_id
        text outcomes
    }
```

The snapshot includes account ID, constraints and ordered video records. Item outcomes are stored in order inside the proposal row. Provider cache and quota tables are owned by the infrastructure workstream.
