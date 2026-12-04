# System Architecture and Component Design

**Owner:** Vraj Vashi (`SE-2`, `SE-6`, `NFR-17`)  
**Related:** [Playlist Design](playlist.md) · [Similarity Scoring ADR](../adr/0004-similarity-scoring.md) · [Provider/Auth/Quota ADR](../adr/0002-provider-auth-quota.md) · [Analytics Date Provenance ADR](../adr/0003-analytics-date-provenance.md)  
**Brain References:** [MCP Tool Contracts](../../brain/resources/mcp-tool-contracts.md), [Similarity Techniques](../../brain/resources/similarity-techniques.md), [Channel Features](../../brain/resources/channel-features.md), [YouTube Quota & Cache](../../brain/resources/youtube-quota-and-cache.md)

## 1. Layered Architecture Overview

The server is structured as a Python 3.11+ stdio MCP server with pure domain services decoupled from Google network transport, OAuth, and SQLite persistence through the `YouTubeProvider` and `Quota` protocols in `src/youtube_mcp/schemas.py`.

```mermaid
flowchart LR
    Client["MCP Client (AI Host / Inspector)"]
    Terminal["Local User Terminal"]
    Browser["Local Browser (optional)"]

    subgraph Transport["MCP Transport & CLI (cli.py, server.py)"]
        MCP["build_server / stdio_server\n9 Tools + 2 Resources"]
        CLI["youtube-mcp CLI\nlogin, logout, status, run,\nauthorize-write, live-check"]
        ApprovalCLI["youtube_mcp.approval\nLocal Proposal Confirmation"]
        Web["Browser server (web.py)"]
        Dispatch["Shared tool registry and dispatcher"]
    end

    subgraph Services["Domain Services"]
        Sim["SimilarityService\n(FR-1, FR-2, get_video_details)"]
        Rec["RecommendationService\n(FR-3 + make_recommendation_scorer)"]
        Eng["EngagementService\n(FR-4)"]
        Play["PlaylistService + playlist_selection\n(FR-5)"]
    end

    subgraph Infra["Provider, Auth, Quota & Storage"]
        Prov["YouTubeDataProvider\n(provider.py)"]
        Auth["AuthService / GoogleOAuth /\nKeyringStore (auth.py)"]
        Quota["QuotaLedger (quota.py)"]
        Cache["ApiCache + Storage\nSQLite WAL (storage.py)"]
        PStore["ProposalStore\nSQLite WAL (proposal_store.py)"]
    end

    subgraph External["External Boundaries"]
        YT["YouTube Data API v3\n(HTTPS TLS 1.2+)"]
        OAuth["Google OAuth 2.0\n(PKCE + 127.0.0.1 loopback)"]
        Keyring["OS Credential Store\n(WinVault / Secret Service / Keychain)"]
    end

    Client <-->|stdio JSON-RPC| MCP
    Terminal -->|OAuth / Status| CLI
    Terminal -->|Explicit Approve/Decline| ApprovalCLI

    Browser -->|Loopback HTTP| Web
    Web --> Dispatch
    MCP --> Dispatch
    Dispatch --> Sim
    Dispatch --> Rec
    Dispatch --> Eng
    Dispatch --> Play
    Dispatch --> Auth
    Dispatch --> Quota

    Sim -->|Shared scorer| Rec
    Sim --> Prov
    Sim --> Quota
    Rec --> Prov
    Rec --> Quota
    Eng --> Prov
    Eng --> Quota
    Play --> Prov
    Play --> Quota
    Play --> PStore
    ApprovalCLI --> PStore
    CLI --> Auth
    CLI --> Prov
    CLI --> Quota
    CLI --> PStore

    Prov --> Cache
    Prov --> Quota
    Prov --> Auth
    Prov -->|HTTPS| YT
    Auth -->|PKCE Loopback| OAuth
    Auth --> Keyring
    Quota --> Cache
    CLI --> Cache
```

## 2. UML Component & Contract Diagram

All feature services depend only on the `YouTubeProvider` and `Quota` protocols (`schemas.py`), enabling deterministic unit and stdio MCP testing against synthetic fixtures (`tests/team_fixture.py`, `tests/fixture_provider.py`) with zero outbound network calls.

```mermaid
classDiagram
    class YouTubeProvider {
        <<protocol>>
        +account() Account
        +search_videos(query, limit) list~str~
        +search_channels(query, limit) list~str~
        +videos(ids) list~Video~
        +channel(reference) Channel | None
        +uploads(channel, limit) list~Video~
        +library() UserLibrary
        +category_names(region) dict~str, str~
        +create_playlist(title, visibility) str
        +insert_item(playlist_id, video_id) None
    }

    class Quota {
        <<protocol>>
        +check(estimate) None
        +reserve(estimate) ContextManager
        +status() dict
    }

    class SimilarityService {
        +UPLOAD_SAMPLE_LIMIT: int
        +get_video_details(args) dict
        +find_similar_videos(args) dict
        +find_similar_channels(args) dict
    }

    class RecommendationService {
        +recommend(args) dict
    }

    class EngagementService {
        +analyze(args) dict
    }

    class PlaylistService {
        +propose(request) dict
        +create(proposal_id) dict
    }

    class YouTubeDataProvider {
        +authorized_channel_id(session) str | None
        +account() Account
        +search_videos(query, limit) list~str~
        +search_channels(query, limit) list~str~
        +videos(ids) list~Video~
        +channel(reference) Channel | None
        +uploads(channel, limit) list~Video~
        +library() UserLibrary
        +create_playlist(title, visibility) str
        +insert_item(playlist_id, video_id) None
    }

    class QuotaLedger {
        +daily: QuotaCost
        +course_reserve: int
        +check(estimate) None
        +reserve(estimate) ContextManager
        +debit(method) None
        +status() dict
    }

    class ProposalStore {
        +save(proposal) None
        +get(proposal_id) StoredProposal
        +approve(reviewed) bool
        +claim(reviewed) bool
    }

    class Storage {
        +path: Path
        +transaction() Connection
    }

    class ApiCache {
        +get(account, resource, key) Any
        +put(account, resource, key, value) None
        +purge_account_state(account) None
    }

    class AuthService {
        +status() dict
        +login(channel_lookup) dict
        +authorize_write(verify_approval, channel_lookup) dict
        +logout() dict
        +session() AuthorizedSession
    }

    YouTubeProvider <|.. YouTubeDataProvider
    Quota <|.. QuotaLedger
    SimilarityService --> YouTubeProvider
    SimilarityService --> Quota
    RecommendationService --> YouTubeProvider
    RecommendationService --> Quota
    RecommendationService ..> SimilarityService : uses make_recommendation_scorer()
    EngagementService --> YouTubeProvider
    EngagementService --> Quota
    PlaylistService --> YouTubeProvider
    PlaylistService --> Quota
    PlaylistService --> ProposalStore
    YouTubeDataProvider --> ApiCache
    YouTubeDataProvider --> QuotaLedger
    YouTubeDataProvider --> AuthService
    ApiCache --> Storage
    QuotaLedger --> Storage
```

## 3. Similarity & Recommendation Execution Flow

Validation precedes both quota reservation and provider calls so malformed inputs (`INVALID_ID`) and exhausted budgets (`QUOTA_BUDGET_EXCEEDED`) exit with zero YouTube API requests.

```mermaid
sequenceDiagram
    participant Client as MCP Client
    participant Server as server.py
    participant Sim as SimilarityService
    participant Quota as Quota
    participant Prov as YouTubeProvider

    Client->>Server: call_tool("find_similar_videos", args)
    Server->>Server: Validate SimilarVideosArgs (Pydantic)
    Server->>Sim: find_similar_videos(args)
    Sim->>Sim: normalize_video_id(args.video)
    alt Malformed ID or URL
        Sim-->>Server: raise ToolError("INVALID_ID") (0 quota, 0 API calls)
    else Valid 11-char video ID
        Sim->>Quota: reserve(QuotaEstimate)
        alt Insufficient budget
            Quota-->>Server: raise ToolError("QUOTA_BUDGET_EXCEEDED") (0 API calls)
        else Budget reserved
            Sim->>Prov: videos([source_id])
            Sim->>Prov: search_videos(query, MAX_CANDIDATES)
            Sim->>Prov: videos(unique_search_ids)
            Sim->>Prov: channel(source.channel_id) + uploads(...)
            Sim->>Sim: score_video_candidates(source, candidates, weights)
            Sim-->>Server: Top results + score_breakdown + youtube_metadata
        end
    end
    Server-->>Client: CallToolResult(structuredContent={summary, data})
```

## 4. Architectural & Security Boundaries

- **Single network boundary (`SE-6`, `BR-1`):** `YouTubeDataProvider` and `GoogleOAuth` are the only modules permitted to perform outbound HTTPS calls (enforced over TLS 1.2+).
- **Untrusted metadata isolation (`NFR-9`):** Video and channel titles, descriptions, and tags are returned inside `youtube_metadata` data fields and tokenized only for TF-IDF scoring; they are never interpreted as tool instructions or approval signals.
- **Write gating (`NFR-6`, `NFR-7`, `BR-4`):** `build_server` enforces that only `create_playlist` has `read_only=False`. Every write requires an immutable `PlaylistProposal` snapshot approved via the separate local terminal (`youtube_mcp.approval`) and verified against account, channel, digest, expiry, and SQLite claim state.
- **Per-tool quota observability (`FR-8.5`, `IR-1`):** `server.py` logs only tool name, status code, elapsed time in milliseconds, and `quota_units` delta on `stderr`, keeping `stdout` strictly reserved for MCP stdio frames and omitting tokens or user arguments.
- **Optional browser transport:** The loopback browser serves bundled assets and uses the shared dispatcher. Terminal approval remains part of the playlist flow. [Browser design and safeguards](../adr/0005-local-browser-ui.md)
