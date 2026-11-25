---
title: Second-brain method and PARA conventions
requirements: [SB-1, SB-2, SB-3, SB-4, SK-3, SK-4, SK-5, SK-6, SK-7]
owner: Vraj Vashi
date: 2026-11-24
status: distilled
---

The repository maintains an Obsidian-compatible knowledge base under `brain/` organized with the PARA layout (`inbox/`, `projects/`, `areas/`, `resources/`, `archive/`), navigated via [[index]] and audited in [[log]].

## Lifecycle

1. **Ingest (`brain-ingest`, SK-3):** Capture new research summaries, API findings, or design notes into `brain/inbox/` with YAML frontmatter, requirement IDs, wikilinks, and a dated [[log]] entry.
2. **Refine (`brain-refine`, SK-4):** Move reviewed inbox notes into `brain/resources/`, `brain/areas/`, or `brain/projects/`, merge duplicates, repair broken wikilinks, and update [[index]] and [[log]].
3. **Query (`brain-query`, SK-5):** Answer engineering questions and draft SRS/ADR excerpts from distilled notes, citing every source note used.

## Governance Rules

- **Linking (SB-1):** Connect notes with valid wikilinks and record requirement IDs, GitHub issues, and PR references.
- **Stage reviews (SB-2):** Record a review note at the end of each SDLC stage covering what worked, what failed, and what to change.
- **Citations (SB-3, SK-6):** Every ADR and every `SKILL.md` under `skills/` must cite at least one distilled note in `brain/`.
- **Agent instructions (SB-4):** Keep repository-wide AI rules in `AGENTS.md` at the project root, and keep secrets or personal data out of the vault.

Related: [[mcp-tool-contracts]] [[playlist-confirmation-and-constraints]] [[fixture-and-ci-strategy]]
