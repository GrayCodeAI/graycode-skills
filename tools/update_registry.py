#!/usr/bin/env python3
"""Validate every skill and build registry.json, the index Reflect searches.

Usage:
    python3 tools/update_registry.py                     # validate, then write registry.json
    python3 tools/update_registry.py --check             # validate only
    python3 tools/update_registry.py --output /tmp/r.json
    python3 tools/update_registry.py --bundle-manifest dist/bundles/bundle-manifest.json \
        --previous-registry prev-registry.json

Skills live at categories/<category>/<name>/SKILL.md. The rules match Reflect's
skill validator (internal/plugin/skill_validate.go): a kebab-case name equal to
the directory name, a one-line description of at most 280 characters, and a
semantic version. The category comes from the path and must match the
frontmatter.

Additive v1.3 fields (backwards-compatible with registry version 1):
- tree_sha256, skill_md_sha256, sha256 (alias of skill_md_sha256 for lockfile parity)
- ref (immutable tag `skill/<name>/v<version>`) and optional git `commit`
- bundle ({ filename, url, sha256, size, sigstore_bundle_url })
- versions ({ "<semver>": { ref, commit, tree_sha256, skill_md_sha256, bundle } })
- benchmark ({ suite_path, suite_sha256, case_count, min_pass_rate, verified, pass_rate, evaluated_version })
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import bundle_skills as bundler
import verify_benchmarks as bench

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


def git_commit_for_path(root: Path, rel_path: str) -> str:
    """Return the latest git commit SHA touching rel_path, or empty string outside git."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "-n", "1", "--format=%H", "--", rel_path],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def load(
    skill_md: Path,
    root: Path = ROOT,
    bundle_manifest: dict | None = None,
    previous_versions: dict[str, dict] | None = None,
) -> tuple[dict | None, list[str]]:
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
    rel_dir = skill_dir.relative_to(root).as_posix()
    try:
        tree_sha, skill_md_sha, file_records = bundler.compute_tree_sha256(skill_dir)
    except ValueError as err:
        return None, [f"{rel}: {err}"]

    version = fields["version"]
    pin_ref = f"skill/{name}/v{version}"
    commit_sha = git_commit_for_path(root, rel_dir)

    filename = f"{name}-{version}.tar.gz"
    bundle_url = f"https://github.com/{REPO}/releases/download/{pin_ref}/{filename}"
    bundle_meta: dict = {
        "filename": filename,
        "url": bundle_url,
        "sigstore_bundle_url": f"{bundle_url}.sigstore.json",
    }
    if bundle_manifest:
        pin_key = f"{name}@{version}"
        manifest_entry = bundle_manifest.get("bundles", {}).get(pin_key)
        if isinstance(manifest_entry, dict):
            bundle_meta["sha256"] = manifest_entry.get("bundle_sha256", "")
            bundle_meta["size"] = manifest_entry.get("bundle_bytes", 0)

    versions: dict[str, dict] = {}
    if previous_versions:
        for prev_ver, prev_rec in previous_versions.items():
            if isinstance(prev_rec, dict):
                versions[prev_ver] = dict(prev_rec)

    version_record: dict = {
        "ref": pin_ref,
        "tree_sha256": tree_sha,
        "skill_md_sha256": skill_md_sha,
        "bundle": dict(bundle_meta),
    }
    if commit_sha:
        version_record["commit"] = commit_sha
    versions[version] = version_record

    entry: dict = {
        "name": fields["name"],
        "description": fields["description"],
        "author": fields["author"],
        "repo": REPO,
        "path": rel_dir,
        "category": category,
        "tags": tags,
        "version": version,
        "license": fields["license"],
        "file_count": len(file_records),
        "has_scripts": (skill_dir / "scripts").is_dir(),
        "sha256": skill_md_sha,
        "skill_md_sha256": skill_md_sha,
        "tree_sha256": tree_sha,
        "ref": pin_ref,
        "bundle": bundle_meta,
        "versions": versions,
    }
    if commit_sha:
        entry["commit"] = commit_sha

    suite_path = root / "benchmarks" / name / "cases.json"
    if not suite_path.is_file():
        # Fail closed: a skill without a benchmark suite must not enter the
        # registry. verify_benchmarks.py already rejects this; --check alone
        # previously let such a skill through.
        return None, [f"{rel}: missing benchmark suite benchmarks/{name}/cases.json"]
    bm, bm_errs = bench.load_benchmark(name, version, body, root=root)
    if bm_errs:
        return None, bm_errs
    if bm is not None:
        entry["benchmark"] = bm

    return entry, []


def build_index(
    root: Path = ROOT,
    bundle_manifest: dict | None = None,
    previous_index: dict | None = None,
) -> tuple[dict | None, list[str]]:
    paths = sorted(root.glob("categories/*/*/SKILL.md"))
    if not paths:
        return None, ["no skills found under categories/"]

    prev_versions_by_skill: dict[str, dict[str, dict]] = {}
    if isinstance(previous_index, dict):
        for prev_skill in previous_index.get("skills", []):
            if isinstance(prev_skill, dict) and isinstance(prev_skill.get("name"), str):
                prev_map = prev_skill.get("versions")
                if isinstance(prev_map, dict):
                    prev_versions_by_skill[prev_skill["name"]] = prev_map

    skills, errors, seen = [], [], {}
    for path in paths:
        skill_name = path.parent.name
        entry, errs = load(
            path,
            root=root,
            bundle_manifest=bundle_manifest,
            previous_versions=prev_versions_by_skill.get(skill_name),
        )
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
    parser.add_argument(
        "--bundle-manifest",
        type=Path,
        default=None,
        help="Optional bundle-manifest.json produced by tools/bundle_skills.py to attach archive digests and sizes.",
    )
    parser.add_argument(
        "--previous-registry",
        type=Path,
        default=None,
        help="Optional previous registry.json whose version pin history should be preserved.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    args = parse_args(argv)
    bundle_manifest = None
    if args.bundle_manifest is not None and args.bundle_manifest.is_file():
        bundle_manifest = json.loads(args.bundle_manifest.read_text(encoding="utf-8"))
    previous_index = None
    if args.previous_registry is not None and args.previous_registry.is_file():
        try:
            previous_index = json.loads(args.previous_registry.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous_index = None

    index, errors = build_index(
        root=root,
        bundle_manifest=bundle_manifest,
        previous_index=previous_index,
    )
    if errors or index is None:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"{len(index['skills'])} skills valid")
    if args.check:
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
