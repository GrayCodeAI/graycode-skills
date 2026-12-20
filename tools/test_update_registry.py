#!/usr/bin/env python3
"""Unit tests for tools/update_registry.py."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import update_registry as reg


def _write_skill(root: Path, category: str, name: str, content: str) -> Path:
    path = root / "categories" / category / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _write_benchmark(root: Path, name: str = "sample-skill", version: str = "1.0.0") -> None:
    """Write a minimal valid benchmark suite; reg.load fails closed without one."""
    path = root / "benchmarks" / name / "cases.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "skill": name,
                "skill_version": version,
                "min_pass_rate": 0.9,
                "cases": [
                    {
                        "id": "case-one",
                        "prompt": "Review staged changes for bugs and missing tests.",
                        "required_behaviors": ["Report bugs ranked by severity"],
                        "forbidden_behaviors": ["Ignore nil pointer crashes"],
                    },
                    {
                        "id": "case-two",
                        "prompt": "Review missing test coverage in a pull request.",
                        "required_behaviors": ["Identify missing regression tests"],
                        "forbidden_behaviors": ["Approve untested edge cases"],
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


VALID_SKILL = """---
name: sample-skill
description: Reviews code for bugs and missing tests.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: engineering
tags: [review, quality]
---

# Sample skill

Instructions go here.
"""


class UpdateRegistryTests(unittest.TestCase):
    def test_valid_skill_builds_expected_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            entry, errors = reg.load(skill_md, root=root)
            self.assertEqual(errors, [])
            self.assertIsNotNone(entry)
            assert entry is not None
            self.assertEqual(entry["name"], "sample-skill")
            self.assertEqual(entry["category"], "engineering")
            self.assertEqual(entry["path"], "categories/engineering/sample-skill")
            self.assertEqual(entry["repo"], "GrayCodeAI/graycode-skills")
            self.assertEqual(entry["tags"], ["review", "quality"])
            self.assertEqual(entry["file_count"], 1)
            self.assertFalse(entry["has_scripts"])

    def test_detects_scripts_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            script = skill_md.parent / "scripts" / "check.sh"
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text("#!/bin/sh\n", encoding="utf-8")
            entry, errors = reg.load(skill_md, root=root)
            self.assertEqual(errors, [])
            assert entry is not None
            self.assertTrue(entry["has_scripts"])
            self.assertEqual(entry["file_count"], 2)

    def test_rejects_missing_benchmark_suite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            entry, errors = reg.load(skill_md, root=root)
            self.assertIsNone(entry)
            self.assertTrue(any("missing benchmark suite" in e for e in errors))

    def test_rejects_missing_or_unclosed_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            no_fm = _write_skill(root, "engineering", "no-fm", "# Missing\n")
            _, errors = reg.load(no_fm, root=root)
            self.assertTrue(any("missing frontmatter" in e for e in errors))

            unclosed = _write_skill(root, "engineering", "unclosed", "---\nname: unclosed\n")
            _, errors = reg.load(unclosed, root=root)
            self.assertTrue(any("not closed" in e for e in errors))

    def test_rejects_mismatched_name_and_category(self) -> None:
        bad = VALID_SKILL.replace("name: sample-skill", "name: other-name").replace(
            "category: engineering", "category: security"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", bad)
            _, errors = reg.load(skill_md, root=root)
            self.assertTrue(any("does not match directory 'sample-skill'" in e for e in errors))
            self.assertTrue(any("does not match directory 'engineering'" in e for e in errors))

    def test_rejects_invalid_version_description_tags_and_empty_body(self) -> None:
        long_desc = "x" * 281
        bad = f"""---
name: sample-skill
description: {long_desc}
version: 1.0
author: GrayCodeAI
license: MIT
category: engineering
tags: [Bad_Tag, bad-tag, bad-tag]
---
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", bad)
            _, errors = reg.load(skill_md, root=root)
            self.assertTrue(any("280 characters" in e for e in errors))
            self.assertTrue(any("semantic version" in e for e in errors))
            self.assertTrue(any("lowercase kebab-case" in e for e in errors))
            self.assertTrue(any("duplicate tag" in e for e in errors))
            self.assertTrue(any("body is empty" in e for e in errors))

    def test_rejects_duplicate_skill_names_across_categories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_benchmark(root)
            _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_skill(
                root,
                "testing",
                "sample-skill",
                VALID_SKILL.replace("category: engineering", "category: testing"),
            )
            index, errors = reg.build_index(root=root)
            self.assertIsNone(index)
            self.assertTrue(any("also used by" in e for e in errors))

    def test_main_check_and_output_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            out_file = root / "out.json"

            self.assertEqual(reg.main(["--check", "--output", str(out_file)], root=root), 0)
            self.assertFalse(out_file.exists())

            self.assertEqual(reg.main(["--output", str(out_file)], root=root), 0)
            self.assertTrue(out_file.exists())
            parsed = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(parsed["version"], 1)
            self.assertEqual(len(parsed["skills"]), 1)
            skill = parsed["skills"][0]
            self.assertEqual(skill["name"], "sample-skill")
            self.assertEqual(len(skill["sha256"]), 64)
            self.assertEqual(len(skill["tree_sha256"]), 64)
            self.assertEqual(skill["ref"], "skill/sample-skill/v1.0.0")
            self.assertIn("1.0.0", skill["versions"])

    def test_preserves_previous_version_pins_and_attaches_bundle_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, "engineering", "sample-skill", VALID_SKILL.replace("1.0.0", "1.1.0"))
            _write_benchmark(root, version="1.1.0")
            prev_path = root / "prev.json"
            prev_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "skills": [
                            {
                                "name": "sample-skill",
                                "versions": {
                                    "1.0.0": {
                                        "ref": "skill/sample-skill/v1.0.0",
                                        "tree_sha256": "a" * 64,
                                        "skill_md_sha256": "b" * 64,
                                    }
                                },
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            manifest_path = root / "bundle-manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "bundles": {
                            "sample-skill@1.1.0": {
                                "bundle_sha256": "c" * 64,
                                "bundle_bytes": 512,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            out_file = root / "registry.json"
            rc = reg.main(
                [
                    "--output",
                    str(out_file),
                    "--previous-registry",
                    str(prev_path),
                    "--bundle-manifest",
                    str(manifest_path),
                ],
                root=root,
            )
            self.assertEqual(rc, 0)
            parsed = json.loads(out_file.read_text(encoding="utf-8"))
            skill = parsed["skills"][0]
            self.assertIn("1.0.0", skill["versions"])
            self.assertIn("1.1.0", skill["versions"])
            self.assertEqual(skill["bundle"]["sha256"], "c" * 64)
            self.assertEqual(skill["bundle"]["size"], 512)


if __name__ == "__main__":
    unittest.main()
