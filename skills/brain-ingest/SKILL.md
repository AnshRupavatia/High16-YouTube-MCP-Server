---
name: brain-ingest
description: Ingest new research material, design notes, or summaries into brain/inbox/ with YAML frontmatter, wikilinks, requirement tags, and a brain/log.md entry.
---

1. Read `brain/index.md` and the distilled methodology note to check existing note stems, naming conventions, and `[[wikilinks]]`.
2. Choose a concise kebab-case filename under `brain/inbox/<slug>.md` that does not collide with an existing note stem in `brain/`.
3. Write the note with YAML frontmatter (`title`, `requirements`, `owner`, `date`, `status: inbox`) followed by a concise, factual summary in plain Markdown.
4. Add `[[wikilinks]]` to related notes, link relevant SRS requirement IDs, and cite any issue or PR numbers when known. Never store secrets, tokens, or personal user data in notes.
5. Update `brain/index.md` if needed for discoverability and append a dated entry to `brain/log.md` recording the date, author, action (`brain-ingest`), and ingested note stem.

Reference: [Second-brain method and PARA conventions](../../brain/resources/second-brain-method.md)
