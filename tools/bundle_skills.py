#!/usr/bin/env python3
"""Build and verify deterministic, verifiable .tar.gz skill bundles.

Usage:
    python3 tools/bundle_skills.py --out-dir dist/bundles
    python3 tools/bundle_skills.py --out-dir dist/bundles --verify

Produces deterministic archives (<name>-<version>.tar.gz), SHA256SUMS, and
bundle-manifest.json with canonical per-file digests, SKILL.md SHA-256, and
tree SHA-256 so Reflect can verify downloaded skill bundles offline.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_skill_files(skill_dir: Path) -> list[tuple[str, Path]]:
    """Return sorted (posix_rel_path, abs_path) pairs for regular files in skill_dir."""
    entries: list[tuple[str, Path]] = []
    for path in skill_dir.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"symlink not allowed in skill bundle: {path}")
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir).as_posix()
        if rel.startswith(".") or "/." in rel:
            continue
        entries.append((rel, path))
    entries.sort(key=lambda item: item[0])
    return entries


def compute_tree_sha256(skill_dir: Path) -> tuple[str, str, list[dict]]:
    """Compute canonical (tree_sha256, skill_md_sha256, file_records) for a skill directory.

    The tree digest hashes `<posix_rel_path>\\0<file_sha256>\\n` for every sorted
    regular file inside the skill directory, ensuring reproducible verification
    across platforms and archives.
    """
    files = collect_skill_files(skill_dir)
    if not files:
        raise ValueError(f"skill directory {skill_dir} contains no regular files")
    h = hashlib.sha256()
    records: list[dict] = []
    skill_md_sha256 = ""
    for rel, path in files:
        data = path.read_bytes()
        digest = sha256_bytes(data)
        h.update(f"{rel}\0{digest}\n".encode("utf-8"))
        records.append({"path": rel, "sha256": digest, "bytes": len(data)})
        if rel == "SKILL.md":
            skill_md_sha256 = digest
    if not skill_md_sha256:
        raise ValueError(f"skill directory {skill_dir} is missing SKILL.md")
    return h.hexdigest(), skill_md_sha256, records


def build_deterministic_tarball(skill_dir: Path, out_path: Path) -> tuple[str, int]:
    """Create a reproducible gzip-compressed tar archive for skill_dir."""
    files = collect_skill_files(skill_dir)
    if not files:
        raise ValueError(f"cannot archive empty skill directory: {skill_dir}")

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for rel, path in files:
            data = path.read_bytes()
            info = tarfile.TarInfo(name=rel)
            info.size = len(data)
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            # Normalize file permissions: executable only under scripts/ if already +x.
            is_exec = rel.startswith("scripts/") and bool(path.stat().st_mode & 0o111)
            info.mode = 0o755 if is_exec else 0o644
            tf.addfile(info, io.BytesIO(data))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    gz_buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=gz_buf, mtime=0, compresslevel=9) as gz:
        gz.write(tar_buf.getvalue())
    archive_bytes = gz_buf.getvalue()
    out_path.write_bytes(archive_bytes)
    return sha256_bytes(archive_bytes), len(archive_bytes)


def verify_bundle_archive(
    archive_path: Path,
    expected_bundle_sha256: str | None = None,
    expected_tree_sha256: str | None = None,
    expected_skill_md_sha256: str | None = None,
) -> dict:
    """Verify an archive's digest, safety (no traversal/symlinks), and canonical tree hash."""
    raw = archive_path.read_bytes()
    actual_bundle_sha = sha256_bytes(raw)
    if expected_bundle_sha256 and actual_bundle_sha != expected_bundle_sha256:
        raise ValueError(
            f"{archive_path.name}: bundle sha256 mismatch: got {actual_bundle_sha}, want {expected_bundle_sha256}"
        )

    entries: list[tuple[str, str, int]] = []
    skill_md_sha = ""
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
        for member in tf.getmembers():
            # Validate the raw member name BEFORE normalizing: lstrip("./") strips
            # every leading "." and "/", so "../escape.txt" would become the
            # innocuous "escape.txt" and slip past the traversal check.
            raw_name = member.name
            if (
                not raw_name
                or raw_name.startswith("/")
                or raw_name.startswith("../")
                or "/../" in raw_name
                or raw_name.endswith("/..")
                or ".." in Path(raw_name).parts
            ):
                raise ValueError(f"{archive_path.name}: unsafe member path {raw_name!r}")
            name = raw_name.lstrip("./")
            if not name:
                raise ValueError(f"{archive_path.name}: unsafe member path {raw_name!r}")
            if member.issym() or member.islnk():
                raise ValueError(f"{archive_path.name}: symlink/hardlink not allowed ({member.name!r})")
            if member.isdir():
                continue
            if not member.isreg():
                raise ValueError(f"{archive_path.name}: unsupported non-regular entry {member.name!r}")
            extracted = tf.extractfile(member)
            if extracted is None:
                raise ValueError(f"{archive_path.name}: unable to read {member.name!r}")
            data = extracted.read()
            digest = sha256_bytes(data)
            entries.append((name, digest, len(data)))
            if name == "SKILL.md":
                skill_md_sha = digest

    if not skill_md_sha:
        raise ValueError(f"{archive_path.name}: archive missing SKILL.md")

    entries.sort(key=lambda item: item[0])
    h = hashlib.sha256()
    for rel, digest, _ in entries:
        h.update(f"{rel}\0{digest}\n".encode("utf-8"))
    actual_tree_sha = h.hexdigest()

    if expected_tree_sha256 and actual_tree_sha != expected_tree_sha256:
        raise ValueError(
            f"{archive_path.name}: tree sha256 mismatch: got {actual_tree_sha}, want {expected_tree_sha256}"
        )
    if expected_skill_md_sha256 and skill_md_sha != expected_skill_md_sha256:
        raise ValueError(
            f"{archive_path.name}: SKILL.md sha256 mismatch: got {skill_md_sha}, want {expected_skill_md_sha256}"
        )
    return {
        "bundle_sha256": actual_bundle_sha,
        "tree_sha256": actual_tree_sha,
        "skill_md_sha256": skill_md_sha,
        "file_count": len(entries),
        "bytes": len(raw),
    }


def build_all_bundles(root: Path, out_dir: Path) -> dict:
    """Build deterministic tarballs, bundle-manifest.json, and SHA256SUMS for every skill."""
    import update_registry as reg

    index, errors = reg.build_index(root=root)
    if errors or index is None:
        raise ValueError("cannot build bundles from invalid skills:\n" + "\n".join(errors))

    out_dir.mkdir(parents=True, exist_ok=True)
    bundles: dict[str, dict] = {}
    checksum_lines: list[str] = []

    for skill in index["skills"]:
        skill_dir = root / skill["path"]
        name = skill["name"]
        version = skill["version"]
        pin_key = f"{name}@{version}"
        filename = f"{name}-{version}.tar.gz"
        archive_path = out_dir / filename

        tree_sha, skill_md_sha, file_records = compute_tree_sha256(skill_dir)
        bundle_sha, bundle_bytes = build_deterministic_tarball(skill_dir, archive_path)

        bundles[pin_key] = {
            "name": name,
            "version": version,
            "ref": f"skill/{name}/v{version}",
            "path": skill["path"],
            "filename": filename,
            "bundle_sha256": bundle_sha,
            "bundle_bytes": bundle_bytes,
            "tree_sha256": tree_sha,
            "skill_md_sha256": skill_md_sha,
            "files": file_records,
        }
        checksum_lines.append(f"{bundle_sha}  {filename}")

    manifest = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundles": bundles,
    }
    manifest_path = out_dir / "bundle-manifest.json"
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    checksum_lines.append(f"{sha256_bytes(manifest_bytes)}  bundle-manifest.json")

    checksum_lines.sort()
    (out_dir / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def read_release_json(path: Path) -> dict:
    """Reject duplicate JSON keys, including nested version and manifest keys."""
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate metadata key {key!r}")
            obj[key] = value
        return obj

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def verify_manifest_dir(out_dir: Path) -> list[str]:
    """Match the archive inventory, digests and sizes to both published lists."""
    manifest_path = out_dir / "bundle-manifest.json"
    try:
        manifest = read_release_json(manifest_path)
        sums = (out_dir / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as err:
        return [f"cannot read release metadata: {err}"]
    if type(manifest.get("version")) is not int or manifest["version"] != 1:
        return ["invalid bundle manifest version"]
    bundles = manifest.get("bundles")
    if not isinstance(bundles, dict) or not bundles:
        return ["bundle manifest has no bundles"]

    errors: list[str] = []
    expected = {manifest_path.name: sha256_file(manifest_path)}
    for pin_key, entry in sorted(bundles.items()):
        if not isinstance(entry, dict):
            errors.append(f"{pin_key}: invalid bundle metadata")
            continue
        filename = entry.get("filename")
        if (not isinstance(filename, str) or not filename.endswith(".tar.gz")
                or Path(filename).name != filename or filename in expected):
            errors.append(f"{pin_key}: invalid or repeated archive filename")
            continue
        archive_path = out_dir / filename
        if not archive_path.is_file() or archive_path.is_symlink():
            errors.append(f"{pin_key}: missing archive {filename}")
            continue
        try:
            info = verify_bundle_archive(archive_path)
        except (OSError, EOFError, tarfile.TarError, ValueError) as err:
            errors.append(f"{pin_key}: {err}")
            continue
        expected[filename] = info["bundle_sha256"]
        for key in ("bundle_sha256", "tree_sha256", "skill_md_sha256"):
            if info[key] != entry.get(key):
                errors.append(f"{pin_key}: {key} mismatch")
        if info["bytes"] != entry.get("bundle_bytes"):
            errors.append(f"{pin_key}: archive size mismatch")

    for path in sorted(out_dir.glob("*.tar.gz")):
        if path.name not in expected:
            errors.append(f"unlisted archive: {path.name}")
    seen = set()
    for line in sums:
        digest, _, name = line.partition("  ")
        if name in seen or name not in expected:
            errors.append(f"SHA256SUMS: unexpected or duplicate entry {name!r}")
        elif expected[name] != digest:
            errors.append(f"SHA256SUMS: {name} mismatch")
        seen.add(name)
    for name in sorted(expected.keys() - seen):
        errors.append(f"SHA256SUMS: missing {name}")
    return errors


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build and verify deterministic skill bundles.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "dist" / "bundles",
        help="Output directory for .tar.gz bundles, bundle-manifest.json, and SHA256SUMS.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify generated archives against bundle-manifest.json and SHA256SUMS.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify an existing --out-dir without rebuilding archives.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    args = parse_args(argv)
    if not args.verify_only:
        try:
            manifest = build_all_bundles(root=root, out_dir=args.out_dir)
        except ValueError as err:
            print(str(err), file=sys.stderr)
            return 1
        print(f"built {len(manifest['bundles'])} deterministic skill bundles in {args.out_dir}")
    if args.verify or args.verify_only:
        errors = verify_manifest_dir(args.out_dir)
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        print(f"verified all bundles and SHA256SUMS in {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
