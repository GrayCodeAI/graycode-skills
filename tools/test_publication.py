"""Publication tests for immutable pins and complete release metadata."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bundle_skills as bundler
import update_registry as reg
from test_update_registry import VALID_SKILL, _write_benchmark, _write_skill


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skill = _write_skill(self.root, "engineering", "sample-skill", VALID_SKILL)
        _write_benchmark(self.root)
        self.dist = self.root / "bundles"
        self.manifest = bundler.build_all_bundles(self.root, self.dist)
        self.index, errors = reg.build_index(self.root, self.manifest)
        self.assertEqual(errors, [])

    def test_changed_contents_require_new_version(self):
        self.skill.write_text(VALID_SKILL + "New instructions.\n")
        changed = bundler.build_all_bundles(self.root, self.dist)
        result, errors = reg.build_index(self.root, changed, self.index)
        self.assertIsNone(result)
        self.assertIn("sample-skill@1.0.0", " ".join(errors))
        self.assertIn("version", " ".join(errors))

    def test_archive_mode_change_requires_new_version_even_for_matching_tree(self):
        script = self.skill.parent / "scripts" / "run.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(0o644)
        before = bundler.build_all_bundles(self.root, self.dist)
        history, errors = reg.build_index(self.root, before)
        self.assertEqual(errors, [])
        script.chmod(0o755)
        after = bundler.build_all_bundles(self.root, self.dist)
        result, errors = reg.build_index(self.root, after, history)
        self.assertIsNone(result)
        self.assertIn("bundle", " ".join(errors))

    def test_rebuild_preserves_original_provenance_with_or_without_manifest(self):
        current = self.index["skills"][0]
        current["commit"] = current["versions"]["1.0.0"]["commit"] = "a" * 40
        original = copy.deepcopy(current)
        for manifest in (self.manifest, None):
            with self.subTest(has_manifest=manifest is not None):
                index, errors = reg.build_index(self.root, manifest, self.index)
                self.assertEqual(errors, [])
                self.assertEqual(index["skills"][0], original)
                self.assertEqual(current, original)

    def test_rejects_missing_or_corrupt_inputs_without_replacing_output(self):
        output = self.root / "existing.json"
        output.write_text("keep me")
        for flag in ("--previous-registry", "--bundle-manifest"):
            for contents in (None, "{", "null", "[]", "{}", '{"version": 1, "skills": []}'):
                with self.subTest(flag=flag, contents=contents):
                    path = self.root / "input.json"
                    if contents is None:
                        path.unlink(missing_ok=True)
                    else:
                        path.write_text(contents)
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        rc = reg.main([flag, str(path), "--output", str(output)], root=self.root)
                    self.assertEqual(rc, 1)
                    self.assertTrue(err.getvalue())
                    self.assertEqual(output.read_text(), "keep me")

    def test_rejects_malformed_duplicate_or_missing_historical_pins(self):
        skill = self.index["skills"][0]
        for skills in (
            [skill, skill],
            [dict(skill, version=[])],
            [dict(skill, version={})],
            [dict(skill, versions={"1.0.0": None})],
            [dict(skill, versions={})],
            [dict(skill, name="retired")],
            [dict(skill, versions={"1.0.0": {"ref": "new"}})],
        ):
            with self.subTest(skills=skills):
                result, errors = reg.build_index(self.root, self.manifest, {"version": 1, "skills": skills})
                self.assertIsNone(result)
                self.assertTrue(errors)

    def test_duplicate_json_keys_cannot_silently_replace_a_pin(self):
        history = self.root / "previous.json"
        # Duplicate keys are possible in JSON text, even though dicts cannot hold them.
        history.write_text('{"version": 1, "skills": [], "skills": []}')
        with self.assertRaisesRegex(ValueError, "duplicate.*skills"):
            reg.read_metadata(history)

    def test_manifest_cannot_publish_extra_versions_or_wrong_file_lists(self):
        for kind in ("extra", "mismatched"):
            with self.subTest(kind=kind):
                manifest = copy.deepcopy(self.manifest)
                entry = manifest["bundles"]["sample-skill@1.0.0"]
                if kind == "extra":
                    manifest["bundles"]["extra@1.0.0"] = entry
                else:
                    entry["files"] = []
                result, errors = reg.build_index(self.root, manifest)
                self.assertIsNone(result)
                self.assertTrue(errors)

    def test_failed_output_replacement_preserves_registry_and_cleans_up(self):
        output = self.root / "registry.json"
        output.write_text("previous registry")
        before = set(self.root.iterdir())
        with patch.object(Path, "replace", side_effect=OSError("busy")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            rc = reg.main(["--output", str(output)], root=self.root)
        self.assertEqual(rc, 1)
        self.assertIn("busy", err.getvalue())
        self.assertEqual(output.read_text(), "previous registry")
        self.assertEqual(set(self.root.iterdir()), before)

    def test_manifest_must_describe_this_skill_tree(self):
        for field, value in (
            ("ref", "other"), ("tree_sha256", "a" * 64), ("skill_md_sha256", "b" * 64),
            ("bundle_sha256", "unknown"), ("bundle_bytes", 0), ("filename", "other.tar.gz"),
        ):
            with self.subTest(field=field):
                manifest = copy.deepcopy(self.manifest)
                manifest["bundles"]["sample-skill@1.0.0"][field] = value
                result, errors = reg.build_index(self.root, manifest)
                self.assertIsNone(result)
                self.assertTrue(errors)

    def test_checksum_inventory_cannot_omit_or_duplicate_entries(self):
        path = self.dist / "SHA256SUMS"
        lines = path.read_text().splitlines(keepends=True)
        for contents in ("", lines[0], lines[1], "".join(lines + lines)):
            with self.subTest(contents=contents):
                path.write_text(contents)
                self.assertTrue(bundler.verify_manifest_dir(self.dist))

    def test_verification_rejects_a_truncated_manifest_even_with_matching_checksum(self):
        manifest = self.dist / "bundle-manifest.json"
        manifest.write_text(json.dumps({"version": 1, "bundles": {}}))
        (self.dist / "SHA256SUMS").write_text(f"{bundler.sha256_file(manifest)}  {manifest.name}\n")
        self.assertTrue(bundler.verify_manifest_dir(self.dist))
