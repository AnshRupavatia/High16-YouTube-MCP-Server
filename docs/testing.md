# Testing plan and evidence

The automated suite in [tests/](../tests/) uses synthetic fixtures, temporary SQLite databases, and mocked HTTP responses. The official MCP Python client launches subprocess fixtures for system tests. Each PR runs the same suite on Windows and Ubuntu. The scheduled live read check runs separately with a two-attempt YouTube API cap.

## Run locally

From the repository root with Python 3.11+ and uv installed:

```console
uv sync --locked --extra test
uv build --wheel
uv run python -m ruff check src tests scripts
uv run python -m pytest --cov=youtube_mcp --cov-report=term-missing
uv run python scripts/generate_mcp_schemas.py --check
uv run python scripts/validate_repo.py
```

[CI workflow](../.github/workflows/ci.yml) · [Coverage gate and live-check guide](testing/test-and-ci-guide.md)

## Test cases

| Level | Case and expected result | Automated evidence |
| --- | --- | --- |
| Unit | Normalize video/channel references, rank metadata, parse exact durations, and identify failed playlist constraints independently. | [Similarity](../tests/test_similarity.py), [schemas and duration](../tests/test_contract.py), [playlist constraints](../tests/test_playlists.py) |
| Integration | Mock YouTube responses and verify pagination, cache and account isolation, per-call quota tracking, budget rejection before provider requests, and proposal persistence. | [Provider](../tests/test_provider.py), [storage and quota](../tests/test_storage_quota.py), [workflow quotas](../tests/test_workflow_quota.py), [proposals](../tests/test_playlists.py) |
| System · FR-1, FR-2 | Send video and channel references over MCP stdio and receive ranked results and score details. Reject malformed references. | [MCP similarity](../tests/test_mcp_similarity.py) |
| System · FR-3, FR-4 | Request recommendations and engagement through MCP and verify structured results, explanations and counts. | [MCP analytics](../tests/test_mcp_analytics.py) |
| System · FR-5 | Preview a playlist, reject unapproved creation, create after simulated approval, and return the saved result on replay. The combined fixture also exercises a seed taken from a similarity result. | [MCP playlist flow](../tests/test_mcp_playlists.py), [combined team workflow](../tests/test_team_workflow.py) |
| Negative | Reject invalid input, private or deleted videos, quota errors, rate limits, missing channels, and expired or revoked grants with structured errors. | [Input contracts](../tests/test_contract.py), [provider failures](../tests/test_provider.py), [OAuth failures](../tests/test_auth.py) |
| Security | Check OAuth scopes, PKCE, state, secure credential storage, refusal of forged or metadata-based approval, transport rules, and the local browser boundary. | [OAuth](../tests/test_auth.py), [keyring](../tests/test_credential_store.py), [MCP approval](../tests/test_mcp_playlists.py), [transport](../tests/test_transport_security.py), [browser API](../tests/test_web.py) |

## Execution results

| Run | Result |
| --- | --- |
| GitHub `main` at `84a057f` | CI passed on Windows and Ubuntu. [Workflow run](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/actions/runs/47381620053) |
| Submission branch on Windows, Python 3.11.9 | 187 fixture tests passed, with 92% overall and 97% core coverage. Ruff, schema freshness, and repository validation passed. The MCP smoke test found nine tools and five skills and made a read-only quota call. |
| Seven SRS fixes combined at `8603bef`, Windows, Python 3.11.9 | 240 fixture tests passed, with 93% overall and 97% core coverage. Ruff, repository validation and wheel build passed. This was a local integration run. |
| Submission layout and the seven issue fixes combined, Windows, Python 3.11.9 | 240 fixture tests passed in a clean checkout, with 93% overall and 97% core coverage. The wheel, Ruff, schema freshness and repository validation also passed. |
| Local Windows YouTube check on 4 December 2026 | Read-only channel verification passed and a live private playlist preview succeeded. Playlist creation still needs terminal approval and write consent. |
| GitHub scheduled live check on 4 December 2026 | The job completed and its report marked live coverage as skipped. [Workflow run](https://github.com/AnshRupavatia/High16-YouTube-MCP-Server/actions/runs/47355108685) |

[Defect log and regressions](defects.md) · [Traceability matrix](traceability.md) · [Stage 3 review](../brain/areas/stage-3-review.md)

## Playlist preview timing

For NFR-3, generated a three-hour preview five times on Windows with Python 3.11.9. Each run started with a new SQLite file and 50 synthetic candidates, requested 18 videos up to 600 seconds each, and returned exactly 10,800 seconds without a failed constraint. Observed service times were 0.018 to 0.024 seconds, including local persistence. The 20-second target passed for this fixture. A live three-hour latency measurement remains pending.

## Skill evaluations

| Skill | Observed result | Evidence |
| --- | --- | --- |
| [video-to-playlist](../skills/video-to-playlist/SKILL.md) | Passed using synthetic data in the Python MCP client and MCP Inspector. An unapproved create returned `CONFIRMATION_REQUIRED`. Terminal approval allowed one simulated creation and a replay returned the same result. | [Stage 3b transcript](testing/ansh-stage3b.md) |
| [local-check](../skills/local-check/SKILL.md) | Built the wheel, linted and tested the project, started the fixture over MCP stdio and returned a structured `quota_status` result. | [Recorded skill evaluations](testing/skill-evaluations.md) |
| [brain-refine](../skills/brain/brain-refine/SKILL.md) | Refined reviewed notes into PARA folders and checked the vault index, log and wikilinks. | [Vault log](../brain/log.md) · [Recorded skill evaluations](testing/skill-evaluations.md) |
| [brain-query](../skills/brain/brain-query/SKILL.md) | Traced FR-4 dates to the source note and ADR and documented which data each trend uses. | [Recorded skill evaluations](testing/skill-evaluations.md) |
| [brain-ingest](../skills/brain-ingest/SKILL.md) | Captured and linked research notes and recorded the ingestion in the vault log. | [Recorded skill evaluations](testing/skill-evaluations.md) |
