"""CI validation gates for SKILL.md files, brain wikilinks, and secret scanning."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    re.compile(r"GOCSPX-[0-9A-Za-z_-]{20,}"),
    re.compile(r"ya29\.[0-9A-Za-z_-]{20,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


def validate_skills(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    skill_files = sorted((root / "skills").glob("*/SKILL.md"))
    if not skill_files:
        return ["No SKILL.md files found under skills/"]
    for skill_file in skill_files:
        text = skill_file.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            errors.append(f"{skill_file}: missing YAML frontmatter")
            continue
        parts = text.split("---\n", 2)
        if len(parts) < 3:
            errors.append(f"{skill_file}: unterminated YAML frontmatter")
            continue
        frontmatter, body = parts[1], parts[2]
        name_match = re.search(r"^name:\s*(.+)$", frontmatter, re.MULTILINE)
        desc_match = re.search(r"^description:\s*(.+)$", frontmatter, re.MULTILINE)
        if not name_match or name_match.group(1).strip() != skill_file.parent.name:
            errors.append(f"{skill_file}: frontmatter 'name' must match folder '{skill_file.parent.name}'")
        if not desc_match or not desc_match.group(1).strip():
            errors.append(f"{skill_file}: frontmatter 'description' must be non-empty")
        if "brain/" not in body:
            errors.append(f"{skill_file}: body must cite at least one note in brain/")
    return errors


def validate_brain(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    brain_dir = root / "brain"
    notes = {p.stem: p for p in brain_dir.rglob("*.md")}
    for note in notes.values():
        text = note.read_text(encoding="utf-8")
        for target in WIKILINK_RE.findall(text):
            stem = target.split("|", 1)[0].split("#", 1)[0].strip()
            if stem not in notes:
                errors.append(f"{note}: unresolved wikilink [[{target}]]")
    return errors


def scan_secrets(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    for folder in ("src", "tests", "skills", "brain", "docs", ".github"):
        base = root / folder
        if not base.exists():
            continue
        for file in base.rglob("*"):
            if not file.is_file() or file.suffix in {".docx", ".png", ".jpg", ".sqlite", ".db"}:
                continue
            if file.name == "validate_repo.py":
                continue
            text = file.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                if pattern.search(text):
                    errors.append(f"{file}: potential secret matched pattern {pattern.pattern}")
    return errors


def main() -> int:
    errors = validate_skills() + validate_brain() + scan_secrets()
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("OK: skills, brain wikilinks, and secret scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
