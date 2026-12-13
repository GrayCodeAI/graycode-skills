#!/usr/bin/env python3
"""Validate every skill and build registry.json, the index Reflect searches.

Usage:
    python3 tools/update_registry.py                     # validate, then write registry.json
    python3 tools/update_registry.py --check             # validate only
    python3 tools/update_registry.py --output /tmp/r.json

Skills live at categories/<category>/<name>/SKILL.md. The rules match Reflect's
skill validator (internal/plugin/skill_validate.go): a kebab-case name equal to
the directory name, a one-line description of at most 280 characters, and a
semantic version. The category comes from the path and must match the
frontmatter.
"""

from __future__ import annotations

import argparse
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


def parse_skill(text: str) -> tuple[dict[str, str], str]:
    """Parse the flat `key: value` frontmatter Reflect reads and return (fields, body)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing frontmatter")
    fields: dict[str, str] = {}
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            body = "\n".join(lines[idx + 1 :]).strip()
            return fields, body
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"frontmatter line is not key: value: {line!r}")
        fields[key.strip()] = value.strip()
    raise ValueError("frontmatter is not closed with ---")


def frontmatter(text: str) -> dict[str, str]:
    """Return only the frontmatter fields for a SKILL.md document."""
    fields, _ = parse_skill(text)
    return fields


def tag_list(value: str) -> list[str]:
    if not (value.startswith("[") and value.endswith("]")):
        raise ValueError("tags must be an inline list such as [go, review]")
    return [t.strip() for t in value[1:-1].split(",") if t.strip()]


def load(skill_md: Path, root: Path = ROOT) -> tuple[dict | None, list[str]]:
    rel = skill_md.relative_to(root)
    category, name = rel.parts[1], rel.parts[2]
    errors: list[str] = []
    try:
        fields, body = parse_skill(skill_md.read_text(encoding="utf-8"))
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
    if not tags:
        errors.append(f"{rel}: tags must contain at least one tag")
    else:
        seen_tags: set[str] = set()
        for tag in tags:
            if not NAME.match(tag):
                errors.append(f"{rel}: tag {tag!r} must be lowercase kebab-case")
            if tag in seen_tags:
                errors.append(f"{rel}: duplicate tag {tag!r}")
            seen_tags.add(tag)
    if not body:
        errors.append(f"{rel}: skill body is empty")
    if errors:
        return None, errors

    skill_dir = skill_md.parent
    files = [p for p in skill_dir.rglob("*") if p.is_file()]
    return {
        "name": fields["name"],
        "description": fields["description"],
        "author": fields["author"],
        "repo": REPO,
        "path": skill_dir.relative_to(root).as_posix(),
        "category": category,
        "tags": tags,
        "version": fields["version"],
        "license": fields["license"],
        "file_count": len(files),
        "has_scripts": (skill_dir / "scripts").is_dir(),
    }, []


def build_index(root: Path = ROOT) -> tuple[dict | None, list[str]]:
    paths = sorted(root.glob("categories/*/*/SKILL.md"))
    if not paths:
        return None, ["no skills found under categories/"]
    skills, errors, seen = [], [], {}
    for path in paths:
        entry, errs = load(path, root=root)
        errors.extend(errs)
        if entry is None:
            continue
        if entry["name"] in seen:
            errors.append(f"{entry['path']}: name {entry['name']!r} is also used by {seen[entry['name']]}")
        seen[entry["name"]] = entry["path"]
        skills.append(entry)
    if errors:
        return None, errors
    index = {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skills": skills,
    }
    return index, []


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate every SKILL.md under categories/ and build registry.json."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate skills without writing registry.json.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "registry.json",
        help="Output path for the generated registry JSON (default: registry.json).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    args = parse_args(argv)
    index, errors = build_index(root=root)
    if errors or index is None:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"{len(index['skills'])} skills valid")
    if args.check:
        return 0
    args.output.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
