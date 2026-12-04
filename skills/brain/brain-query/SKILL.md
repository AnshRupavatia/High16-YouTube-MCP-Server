---
name: brain-query
description: Answer project questions and draft SRS or ADR excerpts from the brain vault while citing the distilled notes used.
---

1. Start at `brain/index.md` to locate relevant notes in `brain/resources/`, `brain/areas/`, and `brain/projects/`.
2. Read the matching notes and follow `[[wikilinks]]` to gather related decisions, requirement IDs, and constraints.
3. Answer the question or draft the requested SRS/ADR excerpt using only verified facts from the vault, citing every note path used.
4. If the vault lacks an answer, state the gap explicitly and recommend adding a note via `brain-ingest`.
5. Append a concise entry to `brain/log.md` recording the date, author, query goal, and cited notes.

Reference: [Fixture and CI strategy](../../../brain/resources/fixture-and-ci-strategy.md)
