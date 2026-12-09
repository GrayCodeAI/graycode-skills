#!/usr/bin/env python3
"""Validate every skill and build registry.json, the index Reflect searches.

Usage:
    python3 tools/update_registry.py            # validate, then write registry.json
    python3 tools/update_registry.py --check    # validate only

Skills live at categories/<category>/<name>/SKILL.md. The rules match Reflect's
skill validator (internal/plugin/skill_validate.go): a kebab-case name equal to
the directory name, a one-line description of at most 280 characters, and a
semantic version. The category comes from the path and must match the
frontmatter.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "GrayCodeAI/graycode-skills"
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
REQUIRED = ("name", "description", "version", "author", "license", "category", "tags")


def frontmatter(text: str) -> dict[str, str]:
    """Parse the flat `key: value` frontmatter Reflect reads."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing frontmatter")
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"frontmatter line is not key: value: {line!r}")
        fields[key.strip()] = value.strip()
    raise ValueError("frontmatter is not closed with ---")


def tag_list(value: str) -> list[str]:
    if not (value.startswith("[") and value.endswith("]")):
        raise ValueError("tags must be an inline list such as [go, review]")
    return [t.strip() for t in value[1:-1].split(",") if t.strip()]


def load(skill_md: Path) -> tuple[dict | None, list[str]]:
    rel = skill_md.relative_to(ROOT)
    category, name = rel.parts[1], rel.parts[2]
    errors: list[str] = []
    try:
        fields = frontmatter(skill_md.read_text(encoding="utf-8"))
        tags = tag_list(fields.get("tags", "[]"))
    except (ValueError, UnicodeDecodeError) as err:
        return None, [f"{rel}: {err}"]

    for key in REQUIRED:
        if not fields.get(key):
            errors.append(f"{rel}: missing {key}")
    if fields.get("name") and not NAME.match(fields["name"]):
        errors.append(f"{rel}: name {fields['name']!r} must be lowercase kebab-case")
    if fields.get("name") and fields["name"] != name:
        errors.append(f"{rel}: name {fields['name']!r} does not match directory {name!r}")
    if fields.get("category") and fields["category"] != category:
        errors.append(f"{rel}: category {fields['category']!r} does not match directory {category!r}")
    if len(fields.get("description", "")) > 280:
        errors.append(f"{rel}: description exceeds 280 characters")
    if fields.get("version") and not SEMVER.match(fields["version"]):
        errors.append(f"{rel}: version {fields['version']!r} is not semantic version format")
    if errors:
        return None, errors

    skill_dir = skill_md.parent
    files = [p for p in skill_dir.rglob("*") if p.is_file()]
    return {
        "name": fields["name"],
        "description": fields["description"],
        "author": fields["author"],
        "repo": REPO,
        "path": skill_dir.relative_to(ROOT).as_posix(),
        "category": category,
        "tags": tags,
        "version": fields["version"],
        "license": fields["license"],
        "file_count": len(files),
        "has_scripts": (skill_dir / "scripts").is_dir(),
    }, []


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    paths = sorted(ROOT.glob("categories/*/*/SKILL.md"))
    if not paths:
        print("no skills found under categories/", file=sys.stderr)
        return 1
    skills, errors, seen = [], [], {}
    for path in paths:
        entry, errs = load(path)
        errors.extend(errs)
        if entry is None:
            continue
        if entry["name"] in seen:
            errors.append(f"{entry['path']}: name {entry['name']!r} is also used by {seen[entry['name']]}")
        seen[entry["name"]] = entry["path"]
        skills.append(entry)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"{len(skills)} skills valid")
    if check_only:
        return 0
    index = {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skills": skills,
    }
    (ROOT / "registry.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print("wrote registry.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
