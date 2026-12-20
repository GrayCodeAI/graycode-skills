#!/usr/bin/env python3
"""Unit tests for tools/verify_benchmarks.py."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import verify_benchmarks as bench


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

Always run git diff HEAD and report bugs ranked by severity.
"""


def _write_skill(root: Path, name: str = "sample-skill", version: str = "1.0.0") -> None:
    path = root / "categories" / "engineering" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(VALID_SKILL.replace("1.0.0", version).replace("sample-skill", name), encoding="utf-8")


def _write_benchmark(root: Path, name: str, doc: dict) -> None:
    path = root / "benchmarks" / name / "cases.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _valid_suite(name: str = "sample-skill", version: str = "1.0.0") -> dict:
    return {
        "skill": name,
        "skill_version": version,
        "min_pass_rate": 0.9,
        "cases": [
            {
                "id": "case-one",
                "prompt": "Review staged git diff HEAD changes for bugs.",
                "required_behaviors": ["Report bugs ranked by severity"],
                "forbidden_behaviors": ["Ignore nil pointer crashes"],
                "skill_must_cover": ["git diff HEAD", "severity"],
            },
            {
                "id": "case-two",
                "prompt": "Review missing test coverage in a pull request.",
                "required_behaviors": ["Identify missing regression tests"],
                "forbidden_behaviors": ["Approve untested edge cases"],
            },
        ],
        "evaluation": {
            "evaluated_version": version,
            "passed": 2,
            "total": 2,
            "evaluator": "unit-test",
            "evaluated_at": "2026-12-15T00:00:00Z",
        },
    }


class VerifyBenchmarksTests(unittest.TestCase):
    def test_valid_suite_marks_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root)
            _write_benchmark(root, "sample-skill", _valid_suite())
            results, errors = bench.verify_all_benchmarks(root=root)
            self.assertEqual(errors, [])
            self.assertTrue(results["sample-skill"]["verified"])
            self.assertEqual(results["sample-skill"]["pass_rate"], 1.0)
            self.assertEqual(bench.main(["--check", "--report"], root=root), 0)

    def test_rejects_version_drift_and_missing_contract_term(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, version="2.0.0")
            suite = _valid_suite(version="1.0.0")
            suite["cases"][0]["skill_must_cover"].append("nonexistent-directive")
            _write_benchmark(root, "sample-skill", suite)
            _, errors = bench.verify_all_benchmarks(root=root)
            self.assertTrue(any("does not match SKILL.md version" in e for e in errors))
            self.assertTrue(any("nonexistent-directive" in e for e in errors))

    def test_stale_evaluation_version_marks_unverified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root, version="1.1.0")
            suite = _valid_suite(version="1.1.0")
            suite["evaluation"]["evaluated_version"] = "1.0.0"
            _write_benchmark(root, "sample-skill", suite)
            results, errors = bench.verify_all_benchmarks(root=root)
            self.assertEqual(errors, [])
            self.assertFalse(results["sample-skill"]["verified"])

    def test_rejects_bool_evaluation_counts(self) -> None:
        # bool is a subclass of int; True/False must not pass as pass counts.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_skill(root)
            suite = _valid_suite()
            suite["evaluation"]["passed"] = True
            _write_benchmark(root, "sample-skill", suite)
            _, errors = bench.verify_all_benchmarks(root=root)
            self.assertTrue(any("integer" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
