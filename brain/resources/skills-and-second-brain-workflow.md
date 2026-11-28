---
title: Agent skills format and second-brain workflow
requirements: [SK-1, SK-2, SK-3, SK-4, SK-5, SK-6, SK-7, SK-8, SB-1, SB-3, TQ-7]
owner: Vraj Vashi
date: 2026-11-28
status: distilled
---

Agent Skills package repeatable assistant workflows as folders under `skills/<skill-name>/SKILL.md` following the `agentskills.io` convention.

## Required Skill Structure (SK-6)

- YAML frontmatter at the top of `SKILL.md` containing `name` (exact match to parent folder name) and non-empty `description`.
- Markdown body describing numbered, deterministic steps and citing at least one distilled note under `brain/` (enforced in CI by `scripts/validate_repo.py`).
- Safety constraint (SK-8): no skill may trigger a YouTube write without passing through the local approval confirmation gate (`approval.py` + `create_playlist`, FR-5.5).

## Team Skill Ownership and Verification (SK-1–SK-5, TQ-7)

- `video-to-playlist` (Ansh): end-to-end metadata summary -> similarity -> proposal -> explicit terminal confirmation -> creation -> analysis.
- `local-check` (Utkarsh): build, lint, test suite, local stdio server startup, and read-only tool call.
- `brain-ingest` (Vraj) and `brain-refine` (Vraj): capture raw notes into `brain/inbox/` and curate them into PARA folders with validated wikilinks, [[index]], and [[log]].
- `brain-query` (Utkarsh): synthesize answers and draft SRS/ADR excerpts grounded in cited brain notes.

Each skill requires recorded prompt-and-result evaluations before every stage submission (SK-7, TQ-7).

Related: [[second-brain-method]] [[fixture-and-ci-strategy]] [[playlist-confirmation-and-constraints]]
