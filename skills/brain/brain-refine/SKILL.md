---
name: brain-refine
description: Distill reviewed brain/inbox/ notes into PARA folders, resolve duplicates and broken wikilinks, and update brain/index.md and brain/log.md.
---

1. Read `brain/index.md`, `brain/log.md`, and the distilled methodology note to review current `brain/inbox/` items and PARA destination folders.
2. Inspect each candidate note in `brain/inbox/`, merge any overlapping or duplicate points with existing `brain/resources/` notes, and ensure YAML frontmatter (`title`, `requirements`, `owner`, `date`, `status: distilled`) is complete and secret-free.
3. Move each refined note into its target PARA folder (`brain/resources/`, `brain/areas/`, `brain/projects/`, or `brain/archive/`) without colliding with existing note stems, and repair any broken `[[wikilinks]]` or cross-references.
4. Update `brain/index.md` so each moved note appears under its refined PARA section, and run `python scripts/validate_repo.py` to confirm all wikilinks and skill citations pass.
5. Append a dated entry to `brain/log.md` recording the date, author, action (`brain-refine`), and refined note stems.

Reference: [Second-brain method and PARA conventions](../../../brain/resources/second-brain-method.md)
