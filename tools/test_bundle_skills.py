#!/usr/bin/env python3
"""Unit tests for tools/bundle_skills.py."""

from __future__ import annotations

import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import bundle_skills as bundler


def _write_benchmark(root: Path, name: str = "sample-skill", version: str = "1.0.0") -> None:
    """Minimal valid suite; bundle builds fail closed without one."""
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


def _write_skill(root: Path, category: str, name: str, content: str) -> Path:
    path = root / "categories" / category / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class BundleSkillsTests(unittest.TestCase):
    def test_deterministic_tarball_reproducibility_and_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_md = _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            script = skill_md.parent / "scripts" / "check.sh"
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            script.chmod(0o755)

            out1 = root / "out1"
            out2 = root / "out2"
            m1 = bundler.build_all_bundles(root=root, out_dir=out1)
            m2 = bundler.build_all_bundles(root=root, out_dir=out2)

            b1 = m1["bundles"]["sample-skill@1.0.0"]
            b2 = m2["bundles"]["sample-skill@1.0.0"]
            self.assertEqual(b1["bundle_sha256"], b2["bundle_sha256"])
            self.assertEqual(b1["tree_sha256"], b2["tree_sha256"])
            self.assertEqual(b1["skill_md_sha256"], b2["skill_md_sha256"])
            self.assertEqual((out1 / b1["filename"]).read_bytes(), (out2 / b2["filename"]).read_bytes())

            self.assertEqual(bundler.verify_manifest_dir(out1), [])

    def test_verify_detects_tampered_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            out_dir = root / "dist"
            bundler.build_all_bundles(root=root, out_dir=out_dir)

            archive = out_dir / "sample-skill-1.0.0.tar.gz"
            archive.write_bytes(archive.read_bytes() + b"tamper")
            errors = bundler.verify_manifest_dir(out_dir)
            self.assertTrue(any("mismatch" in e for e in errors))

    def test_verify_rejects_path_traversal_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "evil.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                data = b"pwn"
                info = tarfile.TarInfo(name="../escape.txt")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            with self.assertRaises(ValueError):
                bundler.verify_bundle_archive(archive)

    def test_verify_rejects_traversal_archive_with_valid_skill_md(self) -> None:
        """Regression: lstrip("./") normalized '../escape.txt' to 'escape.txt'
        before the safety check, so the traversal guard never fired."""
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "evil.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                for name, data in [("../escape.txt", b"pwn"), ("SKILL.md", b"---\nname: x\n---\nbody")]:
                    info = tarfile.TarInfo(name=name)
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
            with self.assertRaises(ValueError):
                bundler.verify_bundle_archive(archive)

    def test_cli_build_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, "engineering", "sample-skill", VALID_SKILL)
            _write_benchmark(root)
            out_dir = root / "bundles"
            self.assertEqual(bundler.main(["--out-dir", str(out_dir), "--verify"], root=root), 0)
            self.assertEqual(bundler.main(["--out-dir", str(out_dir), "--verify-only"], root=root), 0)


if __name__ == "__main__":
    unittest.main()
